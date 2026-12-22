"""The server instructions fit before the client cuts them, most important first.

Claude Code keeps only the first 2048 characters of each MCP server's instructions and drops the rest without a
word (seen on 2026-12-09: the text arrived cut at character 2048). What comes first is what every client follows.
"""
import pytest

from iho.config import Settings
from iho.server import (APPROVAL_IN_CHAT, APPROVAL_ON_SCREEN, COMPANY_NAME_MAX, INSTRUCTIONS_BUDGET,
                        server_instructions)
from iho.skillbook import SkillBook

CLIENT_CUT = 2048


def worst_case(tmp_path, company_name="Companhia Brasileira de Distribuição, Logística e Armazéns Gerais S.A.",
               *, lang="pt"):
    # The Agents plan and managed sign-in serve the most rituals. Either edition can be the longer one.
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="iht", iht_issuer="https://iht.test",
                        personal_agents=True, company_name=company_name, company_domain="acme.com",
                        company_language=lang)
    return settings, SkillBook(settings)


@pytest.mark.parametrize("screens", [True, False])
@pytest.mark.parametrize("lang", ["pt", "en"])
def test_instructions_fit_before_the_client_cuts_them(tmp_path, screens, lang):
    settings, book = worst_case(tmp_path, lang=lang)
    text = server_instructions(settings, book, screens=screens)
    assert INSTRUCTIONS_BUDGET < CLIENT_CUT
    assert len(text) <= INSTRUCTIONS_BUDGET, (len(text), text)
    names = ", ".join(skill.name for skill in book.editions[lang][0].values())
    assert f"The rituals: {names}." in text
    assert "private second brain per person" in text
    assert 'Second brain: brain_read "wiki/index.md"' in text
    for removed in ("private work notes", "docs_to_fetch", "Company rituals are written",
                    "Personal agent requests", "personal_agent_list", "personal_agent set to its ref"):
        assert removed not in text


@pytest.mark.parametrize("screens", [True, False])
def test_source_links_come_before_the_rituals(tmp_path, screens):
    settings, book = worst_case(tmp_path)
    text = server_instructions(settings, book, screens=screens)
    assert text.index("permalink") < text.index("name the source") < text.index("os_get_skill")


def test_a_long_company_name_is_shortened(tmp_path):
    settings, book = worst_case(tmp_path, company_name="  Acme   " + "x" * 300)
    head = server_instructions(settings, book).split(":", 1)[0]
    assert head.startswith("InHouseOS of Acme x") and head.endswith("…")
    assert len(head) == len("InHouseOS of ") + COMPANY_NAME_MAX
    short, _ = worst_case(tmp_path / "short", company_name="Acme")
    assert server_instructions(short, SkillBook(short)).startswith("InHouseOS of Acme: ")


@pytest.mark.parametrize("screens", [True, False])
def test_the_second_brain_comes_before_the_rituals_and_approvals(tmp_path, screens):
    settings, book = worst_case(tmp_path)
    text = server_instructions(settings, book, screens=screens)
    approval = APPROVAL_ON_SCREEN if screens else APPROVAL_IN_CHAT
    order = [text.index("InHouseOS of "),          # who we are
             text.index('"wiki/index.md"'),        # read the map
             text.index("brain_session_start"),    # each conversation is a session (LAB-420)
             text.index("raw/sessoes/"),           # write the session draft
             text.index("os_get_skill"),           # rituals
             text.index(approval.strip()),          # approvals
             text.index("os_get_compass")]         # the rest
    assert order == sorted(order)
    assert text.index("os_get_skill") > text.index("brain_append")
