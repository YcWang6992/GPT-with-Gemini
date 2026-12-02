// One private KV namespace per connector. The owner updates "origin" using Wrangler.
const routes = new Set([
  "/health", "/mcp", "/oauth/authorize", "/oauth/register", "/oauth/token", "/oauth/revoke",
  "/.well-known/oauth-authorization-server", "/.well-known/oauth-authorization-server/mcp",
  "/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp",
  "/.well-known/openid-configuration",
]);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!routes.has(url.pathname)) return new Response(null, { status: 404 });
    const origin = await env.WORKSPACE.get("origin");
    if (!/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(origin ?? "")) {
      return new Response("Workspace tunnel is not configured", { status: 503 });
    }
    const target = new URL(url.pathname + url.search, origin);
    const forwarded = new Request(target, request);
    const upstream = await fetch(forwarded, { redirect: "manual" });
    const headers = new Headers(upstream.headers);
    headers.set("cache-control", "no-store");
    for (const name of ["www-authenticate", "location"]) {
      const value = headers.get(name);
      if (value) headers.set(name, value.replaceAll(origin, url.origin));
    }
    let body = upstream.body;
    if (url.pathname.startsWith("/.well-known/") && headers.get("content-type")?.includes("json")) {
      body = (await upstream.text()).replaceAll(origin, url.origin);
      headers.delete("content-length");
      headers.delete("content-encoding");
    }
    return new Response(body, { status: upstream.status, headers });
  },
};
