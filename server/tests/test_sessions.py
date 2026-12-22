"""Private conversation sessions, including the MCP boundary."""
import asyncio
import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from conftest import call, mcp_session
from iho import sessions
from iho.actor import Actor
from iho.brains import Brains, brain_repo
from iho.config import Settings
from iho.errors import IhoError
from iho.gitstore import GitStore
from iho.links import LinkStore
from iho.sessions import THREADS, Session, Sessions, Update, client_name, parse, related_sessions, serialize

ANA = Actor("ana@example.com", "dev")
AGENT = Actor("bot@agents.iho", "agent:bot")
NOW = datetime(2026, 12, 21, 14, 5)


@pytest.fixture
def threads(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24, dev_user=ANA.email)
    settings.repos_dir.mkdir()
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    brains.bootstrap(ANA)
    return Sessions(brains, lambda: NOW)


def test_round_trip():
    path = THREADS + "2026-12/2026-12-21-sessoes.md"
    updates = [Update(NOW, "active", "começou", "revisar", ("https://a", "https://b")),
               Update(NOW, "waiting", "PR aberto", links=("https://c",)),
               Update(NOW, tags=("ol/OL-0123", "tema/mcp"))]
    s = Session(id="0012", path=path, title="Sessões: #1", goal="No", started=NOW, client="Claude Code",
                tags=["projeto/inhouseos", "issue/LAB-420"], related=["0001", "b1c2"], updates=updates)
    text = serialize(s)
    assert "tags: [projeto/inhouseos, issue/LAB-420]" in text
    assert "- 2026-12-21 14:05 | active | começou | next: revisar | links: https://a, https://b" in text
    assert text.endswith("- 2026-12-21 14:05 | tags: ol/OL-0123, tema/mcp\n")
    assert parse(path, text.encode()) == s
    assert parse(path, text.replace("'0012'", "0012").encode()) == s


def test_appends_preserve_every_byte_and_never_write_stalled(threads):
    start = threads.start(ANA, "Sessões | no\nbrain", goal="a: b\n---", note="A | B\nC", client="claude-code")
    path = start["path"]
    assert path == THREADS + "2026-12/2026-12-21-sessoes-no-brain.md"
    assert re.fullmatch("[a-f0-9]{4}", start["id"])

    def raw():
        return threads.brains._snapshot(brain_repo(ANA.email))[1][path]

    initial = raw()
    assert initial.endswith(b" | active | A B C\n")
    threads.clock = lambda: NOW + timedelta(days=7)
    assert threads.list(ANA)["items"][0]["state"] == "stalled"
    threads.update(ANA, start["id"], note="voltei", next_step="ver | PR\namanhã", links=["https://a"])
    second = raw()
    assert second == initial + "- 2026-12-28 14:05 | active | voltei | next: ver PR amanhã | links: https://a\n".encode()
    threads.update(ANA, start["id"], tags=["ol/ol-0123"])
    assert raw() == second + b"- 2026-12-28 14:05 | tags: ol/OL-0123\n"
    item = threads.list(ANA)["items"][0]
    assert item["state"] == "active" and item["client"] == "Claude Code"
    assert item["last_note"] == "voltei" and item["next_step"] == "ver PR amanhã"
    assert item["tags"] == ["ol/OL-0123"] and item["goal"] == "a: b ---"
    with pytest.raises(IhoError):
        threads.update(ANA, start["id"], state="stalled")


def test_default_window_filters_and_paging(threads):
    for state in ("active", "done", "waiting", "abandoned"):
        threads.start(ANA, state, state=state, note="decisão " + state)
    threads.clock = lambda: NOW + timedelta(days=7) - timedelta(seconds=1)
    assert threads.list(ANA, state="active")["items"][0]["title"] == "active"
    threads.clock = lambda: NOW + timedelta(days=7)
    assert {s["state"] for s in threads.list(ANA)["items"]} == {"stalled", "waiting", "done", "abandoned"}
    later = NOW + timedelta(days=31)
    threads.clock = lambda: later
    threads.start(ANA, "Atual", state="done", goal="meta nova")
    first = threads.list(ANA, limit=1)
    assert first["items"][0]["title"] == "Atual"
    rest = threads.list(ANA, cursor=first["next_cursor"])
    assert {s["state"] for s in rest["items"]} == {"waiting", "stalled"} and rest["next_cursor"] is None
    assert len(threads.list(ANA, until=NOW.date())["items"]) == 4
    assert threads.list(ANA, since=later.date())["items"] == first["items"]
    assert threads.list(ANA, text="META")["items"] == first["items"]
    assert threads.list(ANA, text="decisao done")["items"][0]["state"] == "done"


def test_parents_and_explicit_links_must_exist_here(threads):
    root = threads.start(ANA, "Mãe", parent="rotina:bomdia")
    child = threads.start(ANA, "Filha", parent=root["id"], related=[root["id"]], tags=["Tópico"])
    assert child["related"][0]["id"] == root["id"]
    for args in ({}, {"tag": "topic/topico"}, {"text": "filha"}):
        items = threads.list(ANA, **args)["items"]
        assert len(items) == 1 and items[0]["parent"] == "rotina:bomdia"
        assert items[0]["children"][0]["id"] == child["id"]
    bia = Actor("bia@example.com", "dev")
    threads.brains.bootstrap(bia)
    for args in ({"parent": root["id"]}, {"related": [root["id"]]}, {"parent": "rotina:"}):
        with pytest.raises(IhoError) as err:
            threads.start(bia, "Inexistente", **args)
        assert err.value.status == 400
    with pytest.raises(IhoError) as err:
        threads.update(bia, root["id"], note="x")
    assert err.value.status == 404


def test_rarity_threshold_common_tags_repo_work_items_and_explicit_priority():
    index = {}
    for i in range(10):
        tags = ["tema/comum", "issue/LAB-420"] if i < 9 else []
        if i == 0:
            tags += ["tema/rara", "repo/x"]
        if i < 7:
            tags += ["ol/OL-1234"]
        s = Session(id=f"{i:04}", title=str(i), path=str(i), started=NOW, tags=tags,
                    updates=[Update(NOW, "active")])
        index[s.id] = s
    assert related_sessions(index, ["tema/rara"], []) == [(index["0000"], round(math.log(10), 4))]
    assert related_sessions(index, ["tema/comum"], []) == []
    assert related_sessions(index, ["repo/x"], []) == []
    for tag in ("ol/OL-1234", "issue/LAB-420"):
        ranked = related_sessions(index, [tag, "tema/rara"], ["0009", "0009"])
        assert len(ranked) == 5 and [s.id for s, _ in ranked[:2]] == ["0009", "0000"]
        assert all(tag in s.tags and score > 0 for s, score in ranked[1:])


def test_tags_normalization_wiki_and_independent_limits(threads):
    pages = ["people/ana@example.com", "projects/novo-projeto", "topics/acme", "topics/sessoes"]
    threads.brains.push(ANA, "wiki pages", [{"path": f"wiki/{p}.md", "content": "ok"} for p in pages], None)
    tags = ["Person/ANA@example.com", "Project/Nôvo Projeto", "Client/Acme", "Sessões", "topic/sessoes",
            "tema/Ação nova", "repo/Org/X", "ol/ol-0000"]
    start = threads.start(ANA, "Assuntos", tags=tags)
    assert start["tags"] == ["pessoa/ana@example.com", "projeto/novo-projeto", "cliente/acme",
                             "tema/sessoes", "tema/acao-nova", "ol/OL-0000"]
    assert start["dropped_tags"] == ["repo/org/x"]
    assert start["unknown_tags"] == ["tema/acao-nova"]
    update = threads.update(ANA, start["id"], tags=["mais", *[f"ol/ol-{i:04}" for i in range(11)]])
    assert update["dropped_tags"] == ["tema/mais", "ol/OL-0010"]
    assert len(update["tags"]) == 15 and threads.list(ANA)["items"][0]["tags"] == update["tags"]
    new = threads.start(ANA, "Outro", tags=["issue/lab-420", "repo/X", "ol/ol-0009"])
    assert new["tags"] == ["issue/LAB-420", "repo/x", "ol/OL-0009"] and not new["unknown_tags"]
    assert new["related"][0]["id"] == start["id"]


def test_duplicate_slug_and_similar_today(threads):
    first = threads.start(ANA, "Revisão", tags=["código"])
    again = threads.start(ANA, "REVisao!", tags=["diferente"])
    assert not again["resumed"] and again["existing"]["id"] == first["id"] and "new=true" in again["hint"]
    for n in range(2, 6):
        other = threads.start(ANA, "Revisão", new=True, tags=["codigo"])
        assert other["path"].endswith(f"-revisao-{n}.md")
        assert len(other["similar_today"]) == min(3, n - 1)
    threads.clock = lambda: NOW + timedelta(days=1)
    tomorrow = threads.start(ANA, "Revisão", tags=["codigo"])
    assert tomorrow["written"] and not tomorrow["similar_today"]


def test_sanitized_headers_remain_readable_and_slugs_stay_short(threads):
    start = threads.start(ANA, "ana@gmail.com " + "ç" * 60, tags=["pessoa/ana@gmail.com"])
    assert "ana" not in start["path"]
    assert len(start["path"].split("2026-12-21-")[1].removesuffix(".md")) == 40
    assert start["tags"] == ["pessoa/[email-pessoal]"]
    assert threads.list(ANA)["items"][0]["tags"] == start["tags"]


def test_concurrent_start_only_writes_one_header(threads):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: threads.start(ANA, "Paralelo"), range(2)))
    assert sum(r["written"] for r in results) == 1
    assert len(threads.list(ANA)["items"]) == 1


def test_collisions_retry_and_widen(monkeypatch):
    draw = Mock(side_effect=["abcd"] * 5 + ["123456"])
    monkeypatch.setattr(sessions.secrets, "token_hex", draw)
    assert sessions._new_id({"abcd": None}) == "123456"
    assert [c.args[0] for c in draw.call_args_list] == [2] * 5 + [3]


def test_index_once_per_head_ignores_broken_files(threads, monkeypatch):
    start = threads.start(ANA, "Índice")
    threads.brains.append(ANA, THREADS + "bad.md", "---\nid: [\n---\ninvalid", "bad import")
    threads.brains.append(ANA, THREADS + "type.md", "---\nstarted: !!timestamp bad\n---\ninvalid", "bad type")
    spy = Mock(wraps=parse)
    monkeypatch.setattr(sessions, "parse", spy)
    assert len(threads.list(ANA)["items"]) == 1
    threads.list(ANA)
    assert spy.call_count == 3
    threads.update(ANA, start["id"], note="novo")
    assert threads.list(ANA)["items"][0]["last_note"] == "novo"
    assert spy.call_count == 6


def test_autosave_off_and_asked(threads):
    threads.brains.set_autosave(ANA, False, "2026-12-21")
    off = {"written": False, "reason": "autosave_off"}
    assert threads.start(ANA, "Desligado") == off and not threads.list(ANA)["items"]
    started = threads.start(ANA, "Pedido", asked=True)
    assert threads.update(ANA, started["id"], state="done") == off
    assert threads.list(ANA)["items"][0]["state"] == "active"
    assert threads.update(ANA, started["id"], state="done", asked=True)["written"]
    assert threads.list(ANA)["items"][0]["state"] == "done"


def test_people_only(threads):
    for invoke in (threads.list, lambda a: threads.start(a, "x"), lambda a: threads.update(a, "0000")):
        with pytest.raises(IhoError) as err:
            invoke(AGENT)
        assert err.value.status == 400 and err.value.code == "sessions_people_only"


@pytest.mark.parametrize("raw,expected", [("chatgpt.com", "ChatGPT"), ("claude.ai", "Claude"),
                                          ("claude-code", "Claude Code"), ("codex_cli_rs", "Codex"),
                                          ("Outro", "Outro"), (None, None)])
def test_client_name(raw, expected):
    assert client_name(raw) == expected


def test_all_tools_over_mcp(server):
    base, _ = server

    async def run(s):
        tools = {tool.name: tool for tool in (await s.list_tools()).tools}
        assert tools["brain_sessions"].annotations.readOnlyHint
        for name in ("brain_session_start", "brain_session_update"):
            assert not tools[name].annotations.readOnlyHint
            assert "client" not in tools[name].inputSchema["properties"]
        boot = await call(s, "brain_bootstrap")
        short = await call(s, "brain_session_start", {"title": "Breve", "state": "done", "note": "entregue"})
        assert short["written"] and short["url"] == f"{base}/b/me/{short['path']}"
        changes = await call(s, "brain_changes", {"since": boot["head"]})
        assert len(changes["commits"]) == 1
        assert changes["commits"][0]["message"] == f"sessao: {short['id']} Breve"
        body = (await call(s, "brain_read", {"path": short["path"]}))["content"]
        assert body.count(" | done | entregue") == 1 and " | active |" not in body
        update = await call(s, "brain_session_update", {"id": short["id"], "state": "waiting", "note": "revisar",
                                                       "tags": ["ol/ol-0123"]})
        assert update["written"]
        changes = await call(s, "brain_changes", {"since": changes["head"]})
        assert [c["message"] for c in changes["commits"]] == [f"sessao: {short['id']} waiting"]
        found = await call(s, "brain_sessions", {"text": "entregue", "since": "2000-01-01"})
        item, = found["items"]
        assert item["id"] == short["id"] and item["last_note"] == "revisar"
        assert item["tags"] == ["ol/OL-0123"] and item["state"] == "waiting"
        error = await call(s, "brain_session_update", {"id": "missing"})
        assert error["error"].startswith("session_not_found")

    asyncio.run(mcp_session(base, run))
