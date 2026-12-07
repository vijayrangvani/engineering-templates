# MCP server template

```bash
uv sync
uv run pytest -q
uv run mcp dev notes_server.py          # MCP Inspector: call tools by hand in a browser
```

Connect it to Claude Desktop: add this to `claude_desktop_config.json` and restart.
```json
{
  "mcpServers": {
    "notes": { "command": "uv", "args": ["run", "--directory", "/absolute/path/to/mcp-server", "notes_server.py"] }
  }
}
```
Claude Code: `claude mcp add notes -- uv run --directory /absolute/path/to/mcp-server notes_server.py`

## Remote server (`remote_server.py`)
Same idea, served over HTTP so chat apps and agents anywhere can connect with a URL and token.
```bash
export MCP_TOKEN=$(python -c "import secrets;print(secrets.token_hex(32))")
uv run python remote_server.py          # http://localhost:8000/mcp  (health: /health)
ENABLE_WRITES=true uv run python remote_server.py   # allow create_ticket
```
- Every request to `/mcp` needs `Authorization: Bearer $MCP_TOKEN`; `/health` is open for monitors.
- Tools carry `readOnlyHint` / `destructiveHint` so hosts can ask before risky calls; writes are off unless `ENABLE_WRITES=true`.
- For a demo, `ngrok http 8000`. For real use, run behind HTTPS (Caddy or a load balancer), bind to 127.0.0.1, keep the token in a secret manager, and give the server least-privilege database access.

