"""EXPERIMENT: tracker_wait holds the call until a tracker event reaches the caller or time runs out."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import date

import pytest
import uvicorn

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from conftest import TOKEN, USER, _free_port, call, mcp_session
from iho.config import Settings
from iho.server import create_application
from iho.tracker import db as tracker_db
from iho.tracker.models import Action, Event, Person
from iho.tracker.service import Tracker


def _serve(tmp_path, **flags):
    port = _free_port()
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url=f"http://127.0.0.1:{port}",
        auth_mode="dev", dev_token=TOKEN, dev_user=USER, admin_emails=USER,
        experimental_wait=True, experimental_wait_poll_seconds=0.05, **flags,
    )
    srv = uvicorn.Server(uvicorn.Config(create_application(settings), host="127.0.0.1", port=port,
                                        log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}", srv, thread


@pytest.fixture
def wait_server(tmp_path):
    base, srv, thread = _serve(tmp_path)
    yield base
    srv.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def stream_server(tmp_path):
    base, srv, thread = _serve(tmp_path, experimental_wait_stream=True, experimental_wait_keepalive_seconds=0.2)
    yield base
    srv.should_exit = True
    thread.join(timeout=5)


def test_off_by_default(server):
    base, _ = server

    async def go(s):
        return {t.name for t in (await s.list_tools()).tools}

    assert "tracker_wait" not in asyncio.run(mcp_session(base, go))


def test_waits_at_most_90_seconds(wait_server):
    async def go(s):
        listed = {t.name: t for t in (await s.list_tools()).tools}["tracker_wait"]
        return listed.inputSchema["properties"]["max_seconds"]["maximum"], await s.call_tool(
            "tracker_wait", {"max_seconds": 91})

    maximum, refused = asyncio.run(mcp_session(wait_server, go))
    assert maximum == 90 and refused.isError


def test_times_out_with_a_cursor(wait_server):
    async def go(s):
        return await call(s, "tracker_wait", {"max_seconds": 1})

    r = asyncio.run(mcp_session(wait_server, go))
    assert r["outcome"] == "timeout" and r["events"] == []
    assert 0.9 <= r["waited_seconds"] < 3
    assert isinstance(r["last_event_id"], int)


def test_wakes_up_on_an_event_and_the_cursor_skips_it_next_time(wait_server):
    async def waiter(s):
        return await call(s, "tracker_wait", {"max_seconds": 20})

    async def writer(s):
        await asyncio.sleep(0.5)
        return await call(s, "tracker_create_action", {"waiting_on_email": "bia@example.com",
                                                       "title": "Mandar a proposta revisada"})

    async def both():
        return await asyncio.gather(mcp_session(wait_server, waiter), mcp_session(wait_server, writer))

    woke, created = asyncio.run(both())
    assert woke["outcome"] == "events" and woke["waited_seconds"] < 10
    ev = woke["events"][0]
    assert ev["entity_type"] == "action" and ev["entity_id"] == created["id"]
    assert ev["kind"] == "created" and ev["label"] == "Mandar a proposta revisada" and ev["by_me"] is True

    async def again(s):
        return await call(s, "tracker_wait", {"max_seconds": 1, "after_event_id": woke["last_event_id"]})

    assert asyncio.run(mcp_session(wait_server, again))["events"] == []


def test_only_items_the_person_is_a_party_to(tmp_path):
    tracker = Tracker(tmp_path / "t.db")
    db = tracker_db.SessionLocal()
    ana, bia, caio = (Person(email=e) for e in ("ana@example.com", "bia@example.com", "caio@example.com"))
    db.add_all([ana, bia, caio])
    db.flush()
    today = date.today()
    theirs = Action(requester_id=bia.id, waiting_on_id=caio.id, title="Entre Bia e Caio", asked_at=today,
                    last_bump_at=today, created_by_id=bia.id)
    mine = Action(requester_id=bia.id, waiting_on_id=ana.id, title="Para a Ana", asked_at=today,
                  last_bump_at=today, created_by_id=bia.id)
    db.add_all([theirs, mine])
    db.flush()
    start = tracker.events_for("ana@example.com", None)["last_event_id"]
    db.add_all([Event(actor_id=bia.id, entity_type="action", entity_id=theirs.id, kind="created"),
                Event(actor_id=bia.id, entity_type="action", entity_id=mine.id, kind="created")])
    db.commit()
    db.close()

    r = tracker.events_for("Ana@Example.com", start)
    assert [e["label"] for e in r["events"]] == ["Para a Ana"]
    assert r["events"][0]["by"] == "bia@example.com" and r["events"][0]["by_me"] is False
    assert tracker.events_for("ana@example.com", r["last_event_id"])["events"] == []
    assert tracker.events_for("nobody@example.com", start)["events"] == []


def test_streaming_wait_sends_keepalives_on_its_own_stream(stream_server):
    progress, logs = [], []

    async def on_log(params):
        logs.append(params.data)

    async def go():
        headers = {"Authorization": f"Bearer {TOKEN}"}
        async with httpx.AsyncClient(headers=headers) as http:
            async with streamable_http_client(f"{stream_server}/mcp", http_client=http) as (read, write, _):
                async with ClientSession(read, write, logging_callback=on_log) as s:
                    await s.initialize()
                    schema = {t.name: t for t in (await s.list_tools()).tools}["tracker_wait"].inputSchema
                    async def on_progress(done, total, message):
                        progress.append((done, total, message))
                    r = await s.call_tool("tracker_wait", {"max_seconds": 1}, progress_callback=on_progress)
                    return schema, r

    schema, r = asyncio.run(go())
    assert schema["properties"]["max_seconds"]["maximum"] == 220
    assert "ctx" not in schema["properties"]
    assert not r.isError and json.loads(r.content[0].text)["outcome"] == "timeout"
    assert len(progress) >= 3 and all(total == 1 for _, total, _ in progress)
    assert len(logs) == len(progress) and logs[0].startswith("tracker_wait: ")
