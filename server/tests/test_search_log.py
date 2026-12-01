"""Search gap privacy, aggregation and the authenticated MCP boundary; no sockets."""
from __future__ import annotations

import json
import sqlite3
import tarfile
from contextlib import closing
from datetime import date

import pytest
from mcp.server.auth.provider import AccessToken, TokenVerifier
from starlette.testclient import TestClient

from iho import search_log
from iho.backup import export_snapshot
from iho.config import Settings
from iho.sanitizer import SanitizerPolicy
from iho.server import create_application


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(search_log, "_today", lambda: date(2026, 11, 2))
    return Settings(_env_file=None, registered_agents=True, data_dir=tmp_path, dev_token="x" * 24,
                    dev_user="admin@example.com", admin_emails="admin@example.com",
                    allowed_domains="example.com")


def rows(settings):
    with closing(sqlite3.connect(search_log._path(settings))) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM gaps ORDER BY week,term")]


def test_only_zero_results_weekly_aggregation_and_safe_filters(settings):
    search_log.record(settings, "brain", "onboarding", {}, 1)
    assert not search_log._path(settings).exists()
    filters = dict(prefix="wiki/ana@example.com", author="Ana", entities=[{"id": "person"}],
                   since=1793606400, cursor="secret", regex=False, context=2,
                   max_results=30, files_only="ana@example.com", case_sensitive="true", unknown=True)
    for _ in range(2):
        search_log.record(settings, "brain", "onboarding", filters, 0)
    search_log.record(settings, "memory", "onboarding", {"author": "Other"}, 0)  # not a surface anymore
    stored = rows(settings)
    assert stored == [dict(week="2026-W45", surface="brain", term="onboarding",
                           filters='{"context":2,"max_results":30,"regex":false}', result_count=0, count=2)]
    assert search_log._path(settings).stat().st_mode & 0o777 == 0o600
    assert search_log._path(settings).parent.stat().st_mode & 0o777 == 0o700
    search_log.record(settings, "brain", "onboarding", {}, 0)
    assert search_log.search_gaps(settings)["gaps"][0] == dict(
        week="2026-W45", surface="brain", term="onboarding", count=3)


@pytest.mark.parametrize("query", [
    "CPF 529.982.247-25", "call (11) 99999-9999", "4111111111111111", "a@gmail.com",
    "a@example.com", "RH", "hr policy", "SALÁRIO", "salario", "REMUNERAÇÃO", "compensation",
    "SALARIES", "SAÚDE", "SaUde", "medical", "vida pessoal", "personal life", "1:1",
    "one-on-one", "DEMISSÃO", "desligamento", "dismissal", "layoff", "ASSÉDIO", "gravidez",
    "avaliação de desempenho", "\nprivate", "a" * 241, " ",
])
def test_flagged_and_sensitive_queries_leave_nothing(settings, query):
    search_log.record(settings, "brain", query, {}, 0)
    assert not search_log._path(settings).exists()


def test_logging_sanitizer_has_no_exemptions(settings):
    settings.sanitizer = SanitizerPolicy(enabled_kinds=frozenset(), allowlisted_domains={"gmail.com"},
                                         extra_personal_domains={"personal.test"})
    for term in ("529.982.247-25", "a@gmail.com", "a@personal.test"):
        search_log.record(settings, "brain", term, {}, 0)
    assert not search_log._path(settings).exists()


def test_week_retention_pruned_on_write_and_view(settings, monkeypatch):
    monkeypatch.setattr(search_log, "_today", lambda: date(2026, 4, 27))
    search_log.record(settings, "brain", "old gap", {}, 0)
    monkeypatch.setattr(search_log, "_today", lambda: date(2026, 5, 4))
    search_log.record(settings, "brain", "boundary gap", {}, 0)
    monkeypatch.setattr(search_log, "_today", lambda: date(2026, 5, 11))
    search_log.record(settings, "brain", "retained gap", {}, 0)
    monkeypatch.setattr(search_log, "_today", lambda: date(2026, 11, 4))
    search_log.record(settings, "brain", "current gap", {}, 0)
    assert {r["term"] for r in rows(settings)} == {"retained gap", "current gap"}
    assert len(search_log.search_gaps(settings, 26)["gaps"]) == 2
    assert len(search_log.search_gaps(settings, 1)["gaps"]) == 1
    monkeypatch.setattr(search_log, "_today", lambda: date(2027, 11, 2))
    assert search_log.search_gaps(settings)["gaps"] == []
    assert rows(settings) == []


def test_disabled_does_not_create_change_or_prune(settings, monkeypatch):
    settings.search_log_enabled = False
    search_log.record(settings, "brain", "gap", {}, 0)
    assert not search_log._path(settings).exists()
    assert search_log.search_gaps(settings) == {"enabled": False}
    settings.search_log_enabled = True
    search_log.record(settings, "brain", "gap", {}, 0)
    before = search_log._path(settings).read_bytes()
    settings.search_log_enabled = False
    monkeypatch.setattr(search_log, "_today", lambda: date(2028, 11, 2))
    search_log.record(settings, "brain", "new gap", {}, 0)
    assert search_log.search_gaps(settings) == {"enabled": False}
    assert search_log._path(settings).read_bytes() == before


def test_iso_year_boundary_and_short_retention(settings, monkeypatch):
    monkeypatch.setattr(search_log, "_today", lambda: date(2027, 1, 1))
    search_log.record(settings, "brain", "gap", {}, 0)
    assert rows(settings)[0]["week"] == "2026-W53"
    settings.search_log_retention_days = 1
    search_log.record(settings, "brain", "short retention", {}, 0)
    assert search_log.search_gaps(settings)["gaps"] == []


class People(TokenVerifier):
    async def verify_token(self, token):
        if token not in {"admin", "other", "agent"}:
            return None
        email = "helper@agents.iho" if token == "agent" else f"{token}@example.com"
        return AccessToken(token=token, subject=email, scopes=[],
                           client_id="agent:helper" if token == "agent" else "test")


def test_mcp_company_only_and_admin_boundary(settings):
    with TestClient(create_application(settings, token_verifier=People())) as client:
        def call(role, tool, **arguments):
            response = client.post("/mcp", headers={"Authorization": f"Bearer {role}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": tool, "arguments": arguments}})
            assert response.status_code == 200, response.text
            result = response.json()["result"]
            return result if result.get("isError") else json.loads(result["content"][0]["text"])

        call("admin", "brain_bootstrap")
        call("admin", "agent_register", agent_id="helper", name="Helper", owner_email="admin@example.com")
        call("agent", "brain_bootstrap")
        call("admin", "brain_bootstrap", brain="company")
        for role, brain in (("admin", None), ("agent", None), ("admin", "people/admin@example.com"),
                            ("admin", "agents/helper")):
            result = call(role, "brain_search", brain=brain, query="missing-search-term")
            assert result["total_matches"] == 0
        # The compatibility agent selector is also excluded.
        assert call("admin", "brain_search", agent="helper", query="missing-search-term")["total_matches"] == 0
        assert not search_log._path(settings).exists()
        assert call("admin", "brain_search", brain="company", query="missing-search-term")["total_matches"] == 0
        assert len(rows(settings)) == 1
        assert call("admin", "brain_search", brain="company", query="wiki", files_only=True)["total_matches"] > 0
        call("admin", "brain_search", brain="company", query="SALÁRIO")
        call("admin", "brain_search", brain="company", query="a@gmail.com")
        assert len(rows(settings)) == 1 and rows(settings)[0]["count"] == 1
        for role in ("other", "agent"):
            denied = call(role, "search_gaps")
            assert denied["isError"] and "missing-search-term" not in str(denied)
        assert call("admin", "search_gaps")["gaps"] == [dict(
            week="2026-W45", surface="brain", term="missing-search-term", count=1)]
        settings.search_log_enabled = False
        assert call("admin", "search_gaps") == {"enabled": False}
        assert call("other", "search_gaps")["isError"]
        before = search_log._path(settings).read_bytes()
        call("admin", "brain_search", brain="company", query="disabled gap")
        assert search_log._path(settings).read_bytes() == before


def test_log_excluded_from_snapshots(settings, tmp_path):
    search_log.record(settings, "brain", "gap", {}, 0)
    archive = tmp_path / "snapshot.tar.gz"
    export_snapshot(settings, archive)
    with tarfile.open(archive) as tar:
        assert not any("search-log" in member.name or "gaps.sqlite3" in member.name for member in tar)
