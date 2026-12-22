"""One definition of the automatic-notes consent, used by the tools, the instructions and every ritual in both
editions; tool annotations and arguments that match what the tools do; no product the connector does not offer (the
eighth directory review, E1, E3, E4 and E6)."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

from conftest import MANAGED
from iho.config import Settings
from iho.server import create_application, server_instructions
from iho.skillbook import SkillBook
from iho.tracker.tools import catalog

REPO = Path(__file__).resolve().parents[2]
# what autosave covers, in the words of the tools, the instructions and brain.md
COVERED = ("raw/sessoes/", "wiki/memory.md", "raw/meet/", "wiki/daily/", "wiki/weekly/", "wiki/me/connectors.md",
           "wiki/log.md")
RITUALS = ("bomdia", "fechar-pacote", "sextou", "reuniao", "setup-brain", "sweep")


def _settings(tmp_path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="dev", dev_token="x" * 24,
                    dev_user="ana@example.com", public_url="https://os.example.com")


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_tools_describe_the_whole_consent(tmp_path):
    mcp = create_application(_settings(tmp_path)).state.mcp
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    for name in ("iho_whoami", "brain_set_autosave"):
        text = _flat(tools[name].description)
        for path in COVERED:
            assert path in text, (name, path)
    agree = tools["brain_set_autosave"].inputSchema["properties"]["agree"]["description"]
    assert "the pages the rituals write" in agree


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_brain_md_defines_it_once_and_the_notice_is_given_once(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    pt = lang == "pt"
    brain = _flat(book.editions[lang][1]["brain.md"])
    for path in COVERED:
        assert path in brain, path
    assert ("O aviso, uma vez" if pt else "The notice, once") in brain
    # only false turns it off; never answered counts as on (LAB-420)
    assert ("conta como não" if pt else "counts as no") not in brain
    assert ("o padrão, que vale também para quem nunca respondeu" if pt
            else "the default, which also holds for someone who never answered") in brain
    assert ("pode perguntar uma vez" if pt else "may ask once") not in brain
    assert ("derivado, a skill escreve direto" if pt else "written directly by the skill") not in brain
    assert ("Depois, sempre, a linha do log" if pt else "Then, always, the log line") not in brain
    bomdia = _flat(book.get("bomdia", lang=lang)["text"])
    assert "brain_set_autosave" not in bomdia
    assert ("O pacote não pergunta sobre isso" if pt else "The brief does not ask about it") in bomdia
    setup = _flat(book.get("setup-brain", lang=lang)["text"])
    assert ("estão ligadas e ofereça desligar" if pt else "the automatic notes are on and offer to turn them off") in setup
    assert ("não se repete nesta conversa" if pt else "is not repeated in this conversation") not in bomdia
    compass = _flat(book.editions[lang][1]["compass.md"])
    assert ("escrever o `wiki/daily/` e o log |" if pt else "write `wiki/daily/` and the log |") not in compass


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_no_ritual_writes_these_outside_the_rule(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    pt = lang == "pt"
    text = {name: _flat(book.get(name, lang=lang)["text"]) for name in RITUALS}
    bomdia = text["bomdia"]
    # the Portuguese brief carries the same Write section as the English one
    assert "Escreva direto, é derivado" not in bomdia
    assert ("já foram gravadas antes da coleta;" if pt else "were written before collecting;") not in bomdia
    assert ("(`brain_append`), sempre" if pt else "(`brain_append`), always") not in bomdia
    assert ("junto da página do dia e pela mesma regra" if pt else "with the daily page and under the same rule") in bomdia
    # connectors.md and the meetings' source without consent
    assert ("Anotações automáticas (com `autosave` diferente de `true`" if pt
            else "Automatic notes (with `autosave` not `true`") in bomdia
    assert ("com a página da reunião como fonte" if pt else "with the meeting page as the source") not in bomdia
    assert ("as próprias notas" if pt else "the notes themselves") in bomdia
    # no leftover of the removed connector warning
    for gone in (("avisos de conector", "cobrança de conectores", "Fonte sem conector sai numa linha") if pt
                 else ("connector warnings", "connector notices", "connector reminders", "no email in this session")):
        assert gone not in bomdia, gone
    # the weekly sweep line is no longer written "always"
    assert ("Sempre grave a linha" if pt else "Always save the line") not in text["sextou"]
    # one rule for the short memory: no ritual asks for it regardless of autosave
    for name in ("fechar-pacote", "sextou", "setup-brain"):
        assert "autosave" in text[name], name
    assert ("a reescrita inteira aprovada" if pt else "the approved whole rewrite") not in text["fechar-pacote"]
    assert ("Mostre o arquivo inteiro e grave com o ok" if pt
            else "Show the whole file and write it with approval") not in text["setup-brain"]
    assert ("as regras pessoais dele valem" if pt else "its personal rules apply") not in text["setup-brain"]
    assert ("CLAUDE.md num brain de antes" if pt else "CLAUDE.md in a brain from before") in text["setup-brain"]
    assert ("além de `wiki/log.md`" if pt else "besides `wiki/log.md`") not in text["reuniao"]


def test_the_instructions_describe_and_name_only_slash_commands(tmp_path):
    settings = _settings(tmp_path)
    text = server_instructions(settings, SkillBook(settings))
    assert "Rank work by" not in text and "read notes before acting" not in text
    assert re.search(r"Company priorities[^.]*os_get_compass[^.]*outrank[^.]*brain", text)
    for phrase in ('"abre o pacote"', '"qual a direção"', '"end the day"', '"week summary"'):
        assert phrase not in text
    assert "explicitly asks for that ritual" in text


def test_the_digest_is_annotated_as_a_write_and_no_radar_reaches_mcp():
    tools = {t["name"]: t for t in catalog(False)}
    assert tools["tracker_digest"]["annotations"] == {"readOnlyHint": False, "destructiveHint": False}
    for name in ("tracker_create_project", "tracker_update_project"):
        assert "radar_plan_ids" not in tools[name]["inputSchema"]["properties"], name
    served = json.dumps([{k: t[k] for k in ("description", "inputSchema")} for t in tools.values()], ensure_ascii=False)
    assert not re.search(r"radar|\bFUP\b|notion", served, re.I)
    assert "taxa" not in served
    person = tools["tracker_adoption"]["inputSchema"]["properties"]["person"]["description"]
    assert "reportes" not in person and "another person's numbers are refused" in person


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_served_texts_name_no_radar_rates_or_customer_tools(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    docs = book.editions[lang][1]
    texts = [book.get(name, lang=lang)["text"] for name in book.skills] + list(docs.values())
    joined = "\n".join(texts)
    assert not re.search(r"radar|\bFUP\b", joined, re.I)
    assert "summarize_recent_production_changes" not in joined
    assert "cycles_missed" not in docs["projetos.md"]
    tracker = _flat(docs["tracker.md"])
    assert ("taxa" if lang == "pt" else " rate:") not in tracker.replace("`rate`", "")
    assert ("Os totais por pessoa ficam na tela" if lang == "pt" else "Per-person totals stay on the screen") not in tracker
    promover = _flat(book.get("promover", lang=lang)["text"])
    assert "`CLAUDE.md` do Playbook declara" in promover if lang == "pt" else "Playbook’s `CLAUDE.md` declares" in promover
    setup_os = _flat(book.get("setup-os", lang=lang)["text"])
    assert ("convidar o time" if lang == "pt" else "invite the team") not in setup_os


def test_customer_docs_name_only_tools_the_door_serves():
    served = {"iht_status", "iht_invite_people"}
    for page in (REPO / "docs" / "customer").glob("*.md"):
        named = set(re.findall(r"\biht_[a-z_]+", page.read_text()))
        assert named <= served, (page.name, named - served)
    leaving = REPO / "docs" / "customer" / "leaving.md"
    if MANAGED:
        assert "Export data, in Hosting" in leaving.read_text()
    else:
        assert not leaving.exists()
