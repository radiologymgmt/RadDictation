/**
 * Production HTTP + Authenticated WebSocket Upgrade Proxy for Cloud Run (radscribe-web).
 * - Spawns Next.js standalone server on internal loopback port 3001.
 * - Proxies HTTP requests to 127.0.0.1:3001.
 * - Intercepts WebSocket upgrades on /ws/dictation and tunnels them over TCP/TLS to private
 *   ORCHESTRATOR_INTERNAL_URL with a Google Cloud OIDC ID token (radscribe-web-sa).
 * Zero external npm dependencies; preserves Direct IAP (radmgmt.org) and private orchestrator IAM.
 */

import http from "node:http";
import net from "node:net";
import tls from "node:tls";
import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_PORT = Number(process.env.PORT || 3000);
const INTERNAL_NEXT_PORT = Number(process.env.INTERNAL_NEXT_PORT || 3001);
const UPSTREAM = (
  process.env.ORCHESTRATOR_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_ORCHESTRATOR_URL ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

// Launch Next.js standalone server internally
const nextServerPath = path.join(__dirname, "server.js");
const nextChild = spawn(process.execPath, [nextServerPath], {
  env: {
    ...process.env,
    PORT: String(INTERNAL_NEXT_PORT),
    HOSTNAME: "127.0.0.1",
  },
  stdio: "inherit",
});

nextChild.on("exit", (code) => {
  process.exit(code ?? 1);
});

async function fetchCloudRunIdToken(audience) {
  if (!audience.startsWith("https://")) return null;
  try {
    const metaUrl = `http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience=${encodeURIComponent(audience)}`;
    const res = await fetch(metaUrl, { headers: { "Metadata-Flavor": "Google" } });
    if (!res.ok) return null;
    return (await res.text()).trim();
  } catch {
    return null;
  }
}

const server = http.createServer((req, res) => {
  const proxyReq = http.request(
    {
      hostname: "127.0.0.1",
      port: INTERNAL_NEXT_PORT,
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
    if (!res.headersSent) {
      res.writeHead(502, { "Content-Type": "text/plain" });
    }
    res.end("Next.js upstream starting...");
  });
  req.pipe(proxyReq);
});

server.on("upgrade", async (req, clientSocket, head) => {
  const reqUrl = req.url || "/";
  if (!reqUrl.startsWith("/ws/dictation")) {
    clientSocket.destroy();
    return;
  }

  try {
    const target = new URL(UPSTREAM);
    const isTls = target.protocol === "https:";
    const port = Number(target.port || (isTls ? 443 : 80));
    const idToken = await fetchCloudRunIdToken(UPSTREAM);

    const connectOpts = isTls
      ? { host: target.hostname, port, servername: target.hostname }
      : { host: target.hostname, port };

    const upstreamSocket = isTls ? tls.connect(connectOpts) : net.connect(connectOpts);

    upstreamSocket.on("connect", () => {
      const headerLines = [`GET ${reqUrl} HTTP/1.1`, `Host: ${target.host}`];
      for (const [k, v] of Object.entries(req.headers)) {
        if (!v) continue;
        const low = k.toLowerCase();
        if (low === "host") continue;
        if (low === "authorization" && idToken) {
          headerLines.push(`x-forwarded-authorization: ${Array.isArray(v) ? v.join(", ") : v}`);
          continue;
        }
        headerLines.push(`${k}: ${Array.isArray(v) ? v.join(", ") : v}`);
      }
      if (idToken) {
        headerLines.push(`Authorization: Bearer ${idToken}`);
      }
      upstreamSocket.write(headerLines.join("\r\n") + "\r\n\r\n");
      if (head && head.length > 0) upstreamSocket.write(head);

      upstreamSocket.pipe(clientSocket);
      clientSocket.pipe(upstreamSocket);
    });

    const cleanup = () => {
      try {
        upstreamSocket.destroy();
      } catch {}
      try {
        clientSocket.destroy();
      } catch {}
    };
    upstreamSocket.on("error", cleanup);
    clientSocket.on("error", cleanup);
  } catch {
    clientSocket.destroy();
  }
});

server.listen(PUBLIC_PORT, "0.0.0.0", () => {
  console.log(`RadScribe Web + OIDC WS Proxy listening on http://0.0.0.0:${PUBLIC_PORT} -> ${UPSTREAM}`);
});
