import { NextRequest, NextResponse } from "next/server";

const UPSTREAM = (
  process.env.ORCHESTRATOR_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_ORCHESTRATOR_URL ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

async function fetchCloudRunIdToken(audience: string): Promise<string | null> {
  if (!audience.startsWith("https://")) return null;
  try {
    const metaUrl = `http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience=${encodeURIComponent(audience)}`;
    const res = await fetch(metaUrl, {
      headers: { "Metadata-Flavor": "Google" },
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.text()).trim();
  } catch {
    return null;
  }
}

async function proxy(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const search = req.nextUrl.search || "";
  const targetUrl = `${UPSTREAM}/api/v1/${path.join("/")}${search}`;

  const forwardHeaders = new Headers();
  for (const key of [
    "content-type",
    "x-device-token",
    "x-dev-user",
    "x-dev-roles",
    "x-goog-authenticated-user-email",
    "x-goog-authenticated-user-id",
    "x-goog-iap-jwt-assertion",
  ]) {
    const val = req.headers.get(key);
    if (val) forwardHeaders.set(key, val);
  }

  const userAuth = req.headers.get("authorization");
  const cloudRunToken = await fetchCloudRunIdToken(UPSTREAM);
  if (cloudRunToken) {
    forwardHeaders.set("authorization", `Bearer ${cloudRunToken}`);
    if (userAuth) forwardHeaders.set("x-forwarded-authorization", userAuth);
  } else if (userAuth) {
    forwardHeaders.set("authorization", userAuth);
  }

  const init: RequestInit = {
    method: req.method,
    headers: forwardHeaders,
    cache: "no-store",
  };
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = await req.arrayBuffer();
  }

  const upstreamRes = await fetch(targetUrl, init);
  const body = await upstreamRes.arrayBuffer();
  const responseHeaders: Record<string, string> = {
    "content-type": upstreamRes.headers.get("content-type") || "application/json",
  };
  const contentDisposition = upstreamRes.headers.get("content-disposition");
  if (contentDisposition) {
    responseHeaders["content-disposition"] = contentDisposition;
  }
  return new NextResponse(body, {
    status: upstreamRes.status,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
