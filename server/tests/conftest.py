from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from iho.config import Settings
from iho.server import create_application

# Use the checkout layout so leaked private text cannot make public tests assume the managed edition.
MANAGED = (Path(__file__).resolve().parents[2] / "scripts" / "public_export.py").is_file()

TOKEN = "dev-token-for-tests-0123456789"
USER = "Ana@Example.com"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(tmp_path):
    port = _free_port()
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        public_url=f"http://127.0.0.1:{port}",
        auth_mode="dev",
        dev_token=TOKEN,
        dev_user=USER,
        admin_emails=USER,
        registered_agents=True,
    )
    app = create_application(settings)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", settings
    srv.should_exit = True
    thread.join(timeout=5)


async def mcp_session(base: str, fn, token: str = TOKEN):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(headers=headers) as http:
        async with streamable_http_client(f"{base}/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await fn(session)


async def call(session: ClientSession, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """A tool result as a dict; a tool error as {"error": "<code>: <message>"}."""
    r = await session.call_tool(name, args or {})
    text = r.content[0].text
    if r.isError:
        # FastMCP wraps ToolError as "Error executing tool <name>: <code>: <message>"
        prefix = f"Error executing tool {name}: "
        return {"error": text.removeprefix(prefix)}
    return json.loads(text)


def skill_docs(book, name: str, **kwargs: Any) -> dict[str, str]:
    """Every support doc of a skill, filled: the ones that came whole and the ones read with doc=."""
    got = book.get(name, **kwargs)
    docs = {d["name"]: d["text"] for d in got["docs"]}
    docs.update({d["name"]: book.get(name, doc=d["name"], **kwargs)["text"] for d in got.get("docs_to_fetch", ())})
    return docs
