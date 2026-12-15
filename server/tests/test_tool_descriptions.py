"""Directory policy: tool descriptions say what a tool does, never instruct the model or name other tools."""
import asyncio
import re

from conftest import mcp_session
from iho.config import Settings
from iho.server import server_instructions
from iho.skillbook import SkillBook

INSTRUCTING = re.compile(
    r"\b(call|use) (it|this|them|first)\b|\bbefore (calling|using)\b|\bask (the person|for approval)\b"
    r"|\bthen (call|use)\b|\b(run|follow) (it|the text)\b|\bpeça\b|\bmostre\b|\bchame\b|\buse o\b|\bnunca\b|\bsempre\b",
    re.IGNORECASE)


def test_descriptions_describe_and_never_point_at_other_tools(server, tmp_path):
    base, _ = server

    async def run(session):
        return (await session.list_tools()).tools

    tools = asyncio.run(mcp_session(base, run))
    names = {t.name for t in tools}
    assert len(names) > 50
    for tool in tools:
        text = tool.description or ""
        assert text.strip(), tool.name
        others = sorted(n for n in names if n != tool.name and re.search(rf"\b{re.escape(n)}\b", text))
        assert not others, (tool.name, others)
        assert not INSTRUCTING.search(text), (tool.name, INSTRUCTING.search(text).group(0))
    # The usage rules that name other tools live in the server instructions; the detail that does not fit
    # there (the client cuts them) is described where it applies, without telling the model what to do.
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24, dev_user="a@b.co")
    instructions = server_instructions(settings, SkillBook(settings))
    for rule in ("os_get_skill", "explicit request", "os_request_approval", "wiki/index.md",
                 "raw/sessoes/YYYY-MM-DD.md", "never brain_edit", "os_get_compass"):
        assert rule in instructions
    described = {t.name: t.description for t in tools}
    assert "expect_title_contains" in described["tracker_close_action"]
    assert "guards every close" in described["tracker_close_action"]
    assert "only part" in described["tracker_close_action"]
    assert "guards every outcome" in described["tracker_decide"]
    assert "explicit request" in described["tracker_create_action"]
    assert "literal" in described["brain_search"] and "sensitive subjects" in described["brain_search"]
    assert "not to chase or rank" in described["tracker_team_stuck"]


def test_every_tool_says_whether_it_only_reads(server):
    # Clients ask before each call of a tool not marked read-only, and Codex refuses it when it cannot ask.
    base, _ = server

    async def run(session):
        return (await session.list_tools()).tools

    tools = asyncio.run(mcp_session(base, run))
    unmarked = sorted(t.name for t in tools if t.annotations is None or t.annotations.readOnlyHint is None)
    assert not unmarked, unmarked
    reads = {t.name for t in tools if t.annotations.readOnlyHint}
    assert {"iho_whoami", "brain_read", "brain_search", "brain_list", "brain_status"} <= reads
    assert not reads & {"brain_push", "brain_edit", "os_request_approval", "person_deactivate"}
