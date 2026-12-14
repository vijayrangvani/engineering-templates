"""TEMPLATE: REMOTE MCP server — HTTP at /mcp, bearer-token auth, open /health, read/write tool hints, writes behind a flag.

notes_server.py runs over stdio (the client launches it on the same machine).
This one runs as a web service, so chat apps and agents anywhere can connect with a URL + token.

Shape:
  tools (thin, typed, docstrings) -> MCPServer -> streamable HTTP app -> TokenAuth middleware -> uvicorn
  chat app --HTTPS + "Authorization: Bearer <MCP_TOKEN>"--> /mcp

Run:   MCP_TOKEN=$(python -c "import secrets;print(secrets.token_hex(32))") uv run python remote_server.py
Check: curl localhost:8000/health
Demo:  ngrok http 8000  (laptop must stay on)  ->  real use: deploy behind HTTPS (Caddy/ALB) with Terraform.
"""

import hmac
import json
import os

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

# ---------- settings from env (never hard-code the token) ----------
TOKEN = os.environ.get("MCP_TOKEN", "")
ENABLE_WRITES = os.environ.get("ENABLE_WRITES", "false").lower() == "true"   # read-only unless you opt in
PORT = int(os.environ.get("PORT", "8000"))
if len(TOKEN) < 32:
    raise SystemExit("Set MCP_TOKEN to at least 32 characters: python -c \"import secrets;print(secrets.token_hex(32))\"")

# ---------- data (swap for a DB; keep business rules in one place) ----------
TICKETS: dict[int, dict] = {
    1: {"id": 1, "title": "Login fails on mobile", "status": "open", "priority": "high"},
    2: {"id": 2, "title": "Invoice PDF missing logo", "status": "closed", "priority": "low"},
}

# Hints tell the HOST what a tool does, so it can ask the user before risky calls.
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

mcp = MCPServer(
    "tickets",
    instructions="Support-ticket tools. Use tools for every fact; never invent tickets. Confirm before creating.",
)


@mcp.tool(annotations=READ)
def list_tickets(status: str = "", limit: int = 20) -> list[dict]:
    """List tickets, optionally filtered by status ('open' or 'closed')."""
    rows = [t for t in TICKETS.values() if not status or t["status"] == status]
    return rows[: max(1, min(limit, 100))]          # clamp: a model may ask for 1,000,000 rows


@mcp.tool(annotations=READ)
def get_ticket(ticket_id: int) -> dict:
    """Get one ticket by id. Returns {} if it doesn't exist."""
    return TICKETS.get(ticket_id, {})


@mcp.tool(annotations=WRITE)
def create_ticket(title: str, priority: str = "medium") -> dict:
    """Create a ticket. Only works when the server allows writes."""
    if not ENABLE_WRITES:
        # refuse with a sentence the model can relay, instead of a stack trace
        return {"error": "Writes are disabled on this server."}
    if priority not in {"low", "medium", "high"}:
        return {"error": "priority must be low, medium or high"}
    new_id = max(TICKETS, default=0) + 1
    TICKETS[new_id] = {"id": new_id, "title": title.strip()[:200], "status": "open", "priority": priority}
    return TICKETS[new_id]


# ---------- auth: everything except /health needs the token ----------
class TokenAuth:
    """ASGI middleware. Constant-time compare so timing doesn't leak how much of the token matched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":                     # lifespan events pass straight through
            return await self.app(scope, receive, send)
        if scope.get("path") == "/health":              # monitors / load balancers check without the secret
            return await _json(send, 200, {"status": "ok"})
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        if not hmac.compare_digest(headers.get("authorization", "").encode(), f"Bearer {TOKEN}".encode()):
            return await _json(send, 401, {"error": "unauthorized"}, [(b"www-authenticate", b"Bearer")])
        return await self.app(scope, receive, send)


async def _json(send, status: int, body: dict, extra: list | None = None):
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), *(extra or [])]})
    await send({"type": "http.response.body", "body": json.dumps(body).encode()})


# stateless + JSON responses: each request stands alone, easy to scale behind a load balancer.
# host="0.0.0.0" disables the SDK's localhost-only Host check so tunnels/domains work — the token is the guard.
app = TokenAuth(mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0"))  # noqa: S104  see comment above

if __name__ == "__main__":
    print(f"MCP at http://localhost:{PORT}/mcp (Bearer token required) · health at /health · writes={ENABLE_WRITES}")
    uvicorn.run(app, host="0.0.0.0", port=PORT)  # noqa: S104  containers need it; behind a reverse proxy in production
