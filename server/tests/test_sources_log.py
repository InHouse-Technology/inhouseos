"""A source a ritual could not read is named in one line; every brain write a ritual makes cites the one consent
rule; adoption through MCP is counts, not a rate (the ninth directory review, N1, N2 and N4)."""
from __future__ import annotations

import re

import pytest

from iho.config import Settings
from iho.server import server_instructions
from iho.skillbook import SkillBook
from iho.tracker.tools import catalog, mcp_view

SOURCE_RITUALS = ("bomdia", "sextou", "fechar-pacote", "sweep", "reuniao", "atualizar-projeto", "fechar-projeto",
                  "novo-projeto")
LOGGING_RITUALS = ("atualizar-projeto", "novo-projeto", "fechar-projeto", "promover", "compass", "reuniao")


def _settings(tmp_path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="dev", dev_token="x" * 24,
                    dev_user="ana@example.com", public_url="https://os.example.com")


def _flat(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_a_source_not_read_is_named_in_one_line(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    pt = lang == "pt"
    line = "Não lido hoje: Gmail" if pt else "Not read today: Gmail"
    for name in SOURCE_RITUALS:
        assert line in _flat(book.get(name, lang=lang)["text"]), name
    bomdia = _flat(book.get("bomdia", lang=lang)["text"])
    for gone in (("sem aviso no pacote", "não é anunciado no pacote") if pt
                 else ("with no notice in the brief", "is not announced in the brief")):
        assert gone not in bomdia, gone
    company = _flat(book.editions[lang][1]["company.md"])
    assert line in company
    assert ("o pacote não repete" if pt else "the brief does not repeat it") not in company


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_every_ritual_log_line_cites_the_rule(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    pt = lang == "pt"
    rule = "Anotações automáticas" if pt else "Automatic notes"
    for name in LOGGING_RITUALS:
        text = _flat(book.get(name, lang=lang)["text"])
        assert rule in text, name
        # no bare "note it in the log"
        assert not re.search(r"anote no `wiki/log.md`|anote no log|note it in `wiki/log.md`|note in the log", text), name
    # the core that never hides keeps the log line, under the rule
    for name in ("bomdia", "fechar-pacote", "sextou"):
        text = _flat(book.get(name, lang=lang)["text"])
        assert ("`wiki/log.md` (gravada por `brain.md` → Anotações automáticas)" if pt
                else "`wiki/log.md` line (written under `brain.md` → Automatic notes)") in text, name
    setup = _flat(book.get("setup-brain", lang=lang)["text"])
    assert ("como toda página fora do `autosave`" if pt else "like every page outside `autosave`") in setup
    brain = _flat(book.editions[lang][1]["brain.md"])
    assert ("não oferece a cada conversa" if pt else "it does not offer in each conversation") in brain
    assert ("senão, oferece anotar" if pt else "otherwise it offers to note it") not in brain


def test_the_instructions_do_not_keep_offering_after_a_no(tmp_path):
    settings = _settings(tmp_path)
    assert "autosave false (then on request)" in server_instructions(settings, SkillBook(settings))


def test_adoption_through_mcp_is_counts():
    tool = {t["name"]: t for t in catalog(False)}["tracker_adoption"]
    assert not re.search(r"\brate\b", tool["description"] + str(tool["inputSchema"]))
    view = mcp_view({"items": [{"opened_days": 3, "expected_days": 4, "rate": 0.75, "week": {"opened_days": 3}}]})
    assert "rate" not in view["items"][0] and view["items"][0]["opened_days"] == 3


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_the_project_brain_page_is_shown_before_its_ok(tmp_path, lang):
    # The private project page is outside autosave, so the step that asks for the ok shows it (tenth review).
    book = SkillBook(_settings(tmp_path))
    pt = lang == "pt"
    new = _flat(book.get("novo-projeto", lang=lang)["text"])
    update = _flat(book.get("atualizar-projeto", lang=lang)["text"])
    if pt:
        assert "a página privada `wiki/projects/<slug>.md` do passo 6 como vai ser gravada" in new
        assert "Mostre, junto com o rascunho do update, a linha que vai em `wiki/projects/<slug>.md`" in update
        assert "com o mesmo ok do update" not in update
    else:
        assert "private page `wiki/projects/<slug>.md` of step 6 as it will be written" in new
        assert "Show, together with the update draft, the line that goes in `wiki/projects/<slug>.md`" in update
        assert "with the same ok as the update" not in update
