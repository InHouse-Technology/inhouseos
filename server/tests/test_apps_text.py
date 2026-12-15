"""Without IHO_APPS_IN_CONNECTOR the model reads no word about InHouseCloud apps on the connector; with it,
the same text as before (iho.agent_text, the <!-- apps --> markers)."""
from __future__ import annotations

import asyncio
import json
import re

import pytest

from conftest import MANAGED
from iho.agent_text import apps_text, model_text
from iho.config import Settings
from iho.server import create_application
from iho.skillbook import SkillBook

# What only a connector that serves app tools may say.
APP_TEXT = re.compile(r"InHouseCloud|ihapp|__<tool>|<app>__|secao-de-app|app-section|apps -->", re.I)


def _settings(tmp_path, **extra) -> Settings:
    # InHouse's managed sign-in, as every instance behind inhouse.technology: the case that served app text
    return Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="iht", iht_issuer="https://iht.test",
                    oidc_client_id="c", oidc_client_secret="s", public_url="https://os.example.com",
                    personal_agents=True, registered_agents=True, **extra)


def _served(book: SkillBook) -> dict[str, str]:
    """Every server skill, support doc, prompt and listing, both editions, as an MCP client reads them."""
    out = {}
    for lang, (skills, docs) in book.editions.items():
        out[f"{lang}/list"] = json.dumps(book.list(lang=lang), ensure_ascii=False)
        for identity in skills:
            got = book.get(identity, lang=lang)
            out[f"{lang}/{identity}"] = json.dumps(got, ensure_ascii=False)
            out[f"{lang}/{identity}/prompt"] = book.prompt(identity, lang=lang)
            for d in skills[identity].docs:
                out[f"{lang}/{identity}/{d}"] = book.get(identity, lang=lang, doc=d)["text"]
        out.update({f"{lang}/{d}": text for d, text in docs.items()})
    return out


def test_the_apps_markers_hide_or_keep_their_text():
    A, Z = "<!-- apps -->", "<!-- /apps -->"
    text = f"Antes.\n\n{A}\n## Apps\n\nfaz algo.\n{Z}\n\nDepois{A}, com app{Z}.\n"
    assert apps_text(text, True) == "Antes.\n\n## Apps\n\nfaz algo.\n\nDepois, com app.\n"
    assert apps_text(text, False) == "Antes.\n\nDepois.\n"
    # an apps passage may hold agents text, and the other way round
    both = f"a{A} app <!-- agents -->agente<!-- /agents -->{Z} <!-- agents -->b{A} c{Z}<!-- /agents --> d"
    assert model_text(both, agents=False, apps=False) == "a  d"
    assert model_text(both, agents=True, apps=False) == "a b d"
    assert model_text(both, agents=False, apps=True) == "a app   d"
    assert model_text(both, agents=True, apps=True) == "a app agente b c d"
    for broken in (f"{A} sem fim", f"fim {Z} sem começo", f"{A}{A}{Z}{Z}"):
        with pytest.raises(ValueError, match="apps"):
            apps_text(broken, True)


def test_off_no_skill_doc_prompt_or_listing_mentions_apps(tmp_path):
    book = SkillBook(_settings(tmp_path))
    assert "secao-de-app" not in book.skills
    for name, text in _served(book).items():
        assert not APP_TEXT.search(text), (name, APP_TEXT.search(text).group(0))
    # the rest of the rule stays
    bomdia = book.get("bomdia")["text"]
    assert "Ferramenta ausente ou erro: a seção sai em uma linha" in bomdia


def test_on_the_app_text_comes_back_without_markers(tmp_path):
    book = SkillBook(_settings(tmp_path, apps_in_connector=True))
    assert "secao-de-app" in book.skills
    served = _served(book)
    assert not [n for n, t in served.items() if "apps -->" in t]
    assert "Seção com `app` é de um app do InHouseCloud" in served["pt/bomdia"]
    assert "belongs to an InHouseCloud app" in served["en/bomdia"]
    # The export must omit the hosted-only setup instructions, even with apps enabled.
    assert ("skill `secao-de-app`" in served["pt/company.md"]) == MANAGED
    assert ("skill `app-section`" in served["en/company.md"]) == MANAGED
    assert "| app | no | the slug of an InHouseCloud app" in served["en/company.md"]


def test_the_app_skill_also_needs_the_managed_sign_in(tmp_path):
    alone = Settings(_env_file=None, data_dir=tmp_path / "alone", auth_mode="dev", dev_token="x" * 24,
                     dev_user="ana@example.com", apps_in_connector=True)
    assert "secao-de-app" not in SkillBook(alone).skills


def _surface(tmp_path, **extra) -> tuple[str, list, list]:
    app = create_application(_settings(tmp_path, **extra))
    mcp = app.state.mcp
    return mcp.instructions, asyncio.run(mcp.list_tools()), asyncio.run(mcp.list_prompts())


def test_off_instructions_tools_and_prompts_say_nothing_about_apps(tmp_path):
    instructions, tools, prompts = _surface(tmp_path)
    assert not APP_TEXT.search(instructions), APP_TEXT.search(instructions).group(0)
    for tool in tools:
        text = json.dumps({"description": tool.description, "schema": tool.inputSchema}, ensure_ascii=False)
        assert not APP_TEXT.search(text), (tool.name, APP_TEXT.search(text).group(0))
    for prompt in prompts:
        text = json.dumps({"name": prompt.name, "description": prompt.description}, ensure_ascii=False)
        assert not APP_TEXT.search(text), (prompt.name, APP_TEXT.search(text).group(0))
    usage = {t.name: t for t in tools}["personal_agent_usage"].description
    assert "Admins see every agent; anyone else" in " ".join(usage.split())


def test_on_the_tools_keep_their_app_text(tmp_path):
    _, tools, prompts = _surface(tmp_path, apps_in_connector=True)
    usage = {t.name: t for t in tools}["personal_agent_usage"].description
    assert "(the InHouseCloud portal shows it to them)" in usage and "apps -->" not in usage
    assert "secao-de-app" in {p.name for p in prompts}


def test_off_a_company_section_of_an_app_is_left_out_with_a_warning(tmp_path):
    book = SkillBook(_settings(tmp_path))
    section = ("---\nname: compras\ndescription: pedidos\nsection_of: bomdia\napp: compras\n"
               "tools: compras__list_requests\n---\n\n## Coletar\n\nx\n\n## Apresentar\n\ny\n")
    company = book._validate_company_skills("head", {"skills/compras/SKILL.md": section.encode()})
    assert not company.sections.get("bomdia")
    assert [w["code"] for w in company.warnings] == ["invalid_section"]
    assert not APP_TEXT.search(company.warnings[0]["message"])
    on = SkillBook(_settings(tmp_path / "on", apps_in_connector=True))
    assert [s.app for s in on._validate_company_skills("head", {"skills/compras/SKILL.md": section.encode()})
            .sections["bomdia"]] == ["compras"]
