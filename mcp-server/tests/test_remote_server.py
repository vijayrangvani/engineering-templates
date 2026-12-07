"""Remote server tests: auth, health, tool listing over real HTTP JSON-RPC, write gate. No network needed."""

import importlib
import os

import pytest
from starlette.testclient import TestClient

TOKEN = "t" * 40
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def load(writes: bool):
    os.environ["MCP_TOKEN"] = TOKEN
    os.environ["ENABLE_WRITES"] = "true" if writes else "false"
    import remote_server
    return importlib.reload(remote_server)               # re-read env for each scenario


@pytest.fixture
def client():
    server = load(writes=False)
    with TestClient(server.app) as c:                    # `with` runs the app lifespan (MCP session manager)
        yield c


def rpc(client, method, params=None, token=TOKEN):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return client.post("/mcp", json=body, headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"})


def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_mcp_needs_the_right_token(client):
    assert client.post("/mcp", json={}, headers=MCP_HEADERS).status_code == 401
    assert rpc(client, "tools/list", token="wrong").status_code == 401


def test_tools_listed_with_hints(client):
    rpc(client, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "test", "version": "0"}})
    resp = rpc(client, "tools/list")
    assert resp.status_code == 200
    tools = {t["name"]: t for t in resp.json()["result"]["tools"]}
    assert set(tools) == {"list_tickets", "get_ticket", "create_ticket"}
    assert tools["list_tickets"]["annotations"]["readOnlyHint"] is True
    assert tools["create_ticket"]["annotations"]["readOnlyHint"] is False


def test_write_gate_and_validation():
    server = load(writes=False)
    assert "error" in server.create_ticket("x")
    server = load(writes=True)
    assert server.create_ticket("Crash on save", "high")["status"] == "open"
    assert "error" in server.create_ticket("x", priority="urgent")


def test_limit_is_clamped():
    server = load(writes=False)
    assert len(server.list_tickets(limit=10_000)) <= 100


def test_short_token_refused(monkeypatch):
    monkeypatch.setenv("MCP_TOKEN", "short")
    import remote_server
    with pytest.raises(SystemExit):
        importlib.reload(remote_server)
