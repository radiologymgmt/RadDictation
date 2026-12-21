import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { spawn, type ChildProcess } from "node:child_process";

const BACKEND_PORT = 8099;
const NEXT_PORT = 3098;
const PROXY_PORT = 3099;

const ALLOWED_WS_HEADERS = new Set([
  "upgrade",
  "connection",
  "sec-websocket-key",
  "sec-websocket-version",
  "sec-websocket-protocol",
  "sec-websocket-extensions",
]);

export interface DemoStackHandle {
  baseUrl: string;
  stop: () => Promise<void>;
}

async function waitForHttp(url: string, label: string, timeoutMs = 45_000): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.status < 500) return;
    } catch {
      // keep waiting
    }
    await new Promise((r) => setTimeout(r, 400));
  }
  throw new Error(`Timed out waiting for ${label} at ${url}`);
}

export async function startIsolatedDemoStack(repoRoot: string): Promise<DemoStackHandle> {
  const pythonExe = path.join(repoRoot, ".venv", "Scripts", "python.exe");
  const orchestratorSrc = path.join(repoRoot, "apps", "cloud-orchestrator", "src");
  const schemasSrc = path.join(repoRoot, "packages", "event-schemas", "python");
  const webDir = path.join(repoRoot, "apps", "web");

  console.log("[demo-stack] Starting isolated in-memory FastAPI orchestrator on 127.0.0.1:8099...");
  const pyChild: ChildProcess = spawn(
    pythonExe,
    ["-m", "uvicorn", "radscribe_orchestrator.main:app", "--host", "127.0.0.1", "--port", String(BACKEND_PORT)],
    {
      cwd: repoRoot,
      env: {
        ...process.env,
        PYTHONPATH: `${orchestratorSrc}${path.delimiter}${schemasSrc}`,
        USE_IN_MEMORY_STORE: "true",
        AUTH_DEV_BYPASS: "true",
        USE_MOCK_AI_ADAPTERS: "true",
        ENABLE_CLOUD_DLP: "false",
        CORS_ORIGINS: `http://127.0.0.1:${PROXY_PORT},http://localhost:${PROXY_PORT}`,
      },
      stdio: ["ignore", "pipe", "pipe"],
    }
  );
  pyChild.stderr?.on("data", (chunk) => {
    const s = chunk.toString();
    if (s.includes("ERROR") || s.includes("Traceback")) console.error("[orchestrator]", s.trim());
  });

  await waitForHttp(`http://127.0.0.1:${BACKEND_PORT}/healthz`, "in-memory orchestrator");
  console.log("[demo-stack] In-memory orchestrator ready.");

  const buildIdPath = path.join(webDir, ".next", "BUILD_ID");
  const webNextCli = path.join(webDir, "node_modules", "next", "dist", "bin", "next");
  const rootNextCli = path.join(repoRoot, "node_modules", "next", "dist", "bin", "next");
  const nextCli = fs.existsSync(webNextCli) ? webNextCli : rootNextCli;

  if (!fs.existsSync(buildIdPath)) {
    throw new Error(`apps/web/.next production build not found. Run 'npm.cmd run build' inside apps/web first.`);
  }
  console.log("[demo-stack] Starting production Next.js web server on 127.0.0.1:3098...");
  const nextChild: ChildProcess = spawn(
    process.execPath,
    [nextCli, "start", "-H", "127.0.0.1", "-p", String(NEXT_PORT)],
    {
      cwd: webDir,
      env: {
        ...process.env,
        NODE_ENV: "production",
        ORCHESTRATOR_INTERNAL_URL: `http://127.0.0.1:${BACKEND_PORT}`,
        NEXT_PUBLIC_ORCHESTRATOR_URL: `http://127.0.0.1:${BACKEND_PORT}`,
      },
      stdio: ["ignore", "pipe", "pipe"],
    }
  );
  nextChild.stderr?.on("data", (chunk) => {
    const s = chunk.toString();
    if (s.includes("Error")) console.error("[next]", s.trim());
  });

  await waitForHttp(`http://127.0.0.1:${NEXT_PORT}/`, "Next.js web server");
  console.log("[demo-stack] Next.js web server ready.");

  // Unified local HTTP + /ws/dictation proxy on 127.0.0.1:3099
  const server = http.createServer((req, res) => {
    const proxyReq = http.request(
      {
        hostname: "127.0.0.1",
        port: NEXT_PORT,
        path: req.url,
        method: req.method,
        headers: req.headers,
      },
      (proxyRes) => {
        res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
        proxyRes.pipe(res);
      }
    );
    proxyReq.on("error", () => {
      if (!res.headersSent) res.writeHead(502);
      res.end("Proxy error");
    });
    req.pipe(proxyReq);
  });

  server.on("upgrade", (req, clientSocket, head) => {
    const reqUrl = req.url || "/";
    if (!reqUrl.startsWith("/ws/dictation")) {
      clientSocket.destroy();
      return;
    }
    const upstream = net.connect({ host: "127.0.0.1", port: BACKEND_PORT }, () => {
      const lines = [`GET ${reqUrl} HTTP/1.1`, `Host: 127.0.0.1:${BACKEND_PORT}`];
      for (const [k, v] of Object.entries(req.headers)) {
        if (!v) continue;
        if (!ALLOWED_WS_HEADERS.has(k.toLowerCase())) continue;
        lines.push(`${k}: ${Array.isArray(v) ? v.join(", ") : v}`);
      }
      lines.push("", "");
      upstream.write(lines.join("\r\n"));
      if (head && head.length > 0) upstream.write(head);
      clientSocket.pipe(upstream);
      upstream.pipe(clientSocket);
    });
    upstream.on("error", () => clientSocket.destroy());
    clientSocket.on("error", () => upstream.destroy());
  });

  await new Promise<void>((resolve) => server.listen(PROXY_PORT, "127.0.0.1", () => resolve()));
  const baseUrl = `http://127.0.0.1:${PROXY_PORT}`;
  console.log(`[demo-stack] Unified isolated demo proxy live at ${baseUrl}`);

  const stop = async () => {
    await new Promise<void>((resolve) => server.close(() => resolve()));
    try {
      nextChild.kill("SIGTERM");
    } catch {
      // ignore
    }
    try {
      pyChild.kill("SIGTERM");
    } catch {
      // ignore
    }
  };

  return { baseUrl, stop };
}
