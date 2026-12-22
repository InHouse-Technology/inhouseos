"""LAB-433: what the person set lives in one place, wiki/me/, and the model reads it on one page.

wiki/me/settings.json (validated JSON: settings, permissions per kind of action, style, ritual preferences) changes
only through brain_set_me, one commit per change with its reason; wiki/me/about.md holds the person's own words.
A brain from before keeps working: reads fall back to the old places (wiki/settings.json, the ritual preferences
section of BRAIN.md or CLAUDE.md), and the first change moves them, losing nothing, in a commit of its own.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from conftest import call, mcp_session
from iho import me
from iho.actor import Actor
from iho.brains import Brains, template_files
from iho.config import Settings
from iho.errors import IhoError
from iho.gitstore import GitStore
from iho.links import LinkStore

ANA = Actor("ana@example.com", "test")
DAY = "2026-12-22"

OLD_SCHEMA = """# Second brain

Rules of this repo.

## Preferências para os rituais

- Não mostra o canal #random no pacote.
- Para o time, escreve informal e direto,
  sem rodeio.
- Prefere reunião depois das 10h.
Texto solto que ela escreveu sobre como trabalha.

## Privacy

Private.
"""


def _brains(tmp_path) -> Brains:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="iht", iht_issuer="https://iht.test")
    settings.repos_dir.mkdir(parents=True, exist_ok=True)
    return Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))


def _old_brain(brains: Brains, schema: str = "CLAUDE.md", settings: bytes | None = None) -> None:
    """A brain from before LAB-433: preferences in the schema, settings in wiki/settings.json, no wiki/me/."""
    brains.bootstrap(ANA)
    head, files = brains._snapshot("people/ana@example.com")
    items = [(p, None) for p in files if p.startswith("wiki/me/") or p == "BRAIN.md"]
    items.append((schema, OLD_SCHEMA.encode()))
    if settings is not None:
        items.append(("wiki/settings.json", settings))
    brains.commit(ANA, message="old brain", base_head=head, items=items)


def _files(brains: Brains) -> dict[str, bytes]:
    return brains._snapshot("people/ana@example.com")[1]


def _log(brains: Brains) -> list[str]:
    """Commit subjects, newest first."""
    out = brains.git._git("people/ana@example.com", "log", "--format=%s", "-n", "5")
    text = out.stdout.decode() if hasattr(out, "stdout") else (out.decode() if isinstance(out, bytes) else out)
    return text.splitlines()


# ------------------------------------------------------------------ the old places, read and moved losing nothing
def test_an_old_brain_is_read_in_its_old_places_without_writing(tmp_path):
    brains = _brains(tmp_path)
    _old_brain(brains, settings=b'{"autosave": false, "autosave_answered": "2026-12-01", "pacote": "curto"}')
    head = brains.git.head("people/ana@example.com")
    loaded = me.load(_files(brains))
    assert not loaded["migrated"] and set(loaded["sources"]) == {"wiki/settings.json", "CLAUDE.md"}
    doc = loaded["doc"]
    assert doc["settings"] == {"autosave": False, "autosave_answered": "2026-12-01"}
    assert doc["legacy"] == {"pacote": "curto"}  # a key the server does not know is kept, not dropped
    prefs = list(doc["preferences"].values())
    assert prefs == ["Não mostra o canal #random no pacote.", "Para o time, escreve informal e direto, sem rodeio.",
                     "Prefere reunião depois das 10h."]
    assert brains.autosave(ANA.email) is False
    briefing = brains.me(ANA, "pt")["briefing"]
    assert "#random" in briefing and "Texto solto que ela escreveu" in briefing and "pacote" in briefing
    assert brains.git.head("people/ana@example.com") == head  # reading never writes


@pytest.mark.parametrize("schema", ["CLAUDE.md", "BRAIN.md"])
def test_the_first_change_moves_the_old_places_in_a_commit_of_its_own(tmp_path, schema):
    brains = _brains(tmp_path)
    _old_brain(brains, schema=schema, settings=b'{"autosave": true, "pacote": "curto"}')
    out = brains.set_me(ANA, "permissions", "follow_up_colleague", "do_and_tell", reason="ela pediu", day=DAY,
                        note="só para o time de operações")
    assert out["migrated"] is True and out["changed"] is True
    files = _files(brains)
    assert "wiki/settings.json" not in files
    stored = json.loads(files["wiki/me/settings.json"])
    assert stored["version"] == me.VERSION and stored["legacy"] == {"pacote": "curto"}
    assert stored["settings"]["autosave"] is True
    assert len(stored["preferences"]) == 3
    assert stored["permissions"]["follow_up_colleague"] == {"level": "do_and_tell", "since": DAY,
                                                           "note": "só para o time de operações"}
    # the schema keeps everything else and points to the new place; the loose text goes to about.md
    text = files[schema].decode()
    assert "## Preferências para os rituais" in text and "`wiki/me/`" in text and "## Privacy" in text
    assert "#random" not in text and "Rules of this repo." in text
    about = files["wiki/me/about.md"].decode()
    assert "Texto solto que ela escreveu sobre como trabalha." in about and "visibility: private" in about
    log = _log(brains)
    assert log[0] == 'me: permissions follow_up_colleague = "do_and_tell": ela pediu'
    assert log[1] == "me: settings and ritual preferences move to wiki/me/"


def test_a_new_brain_starts_in_the_new_place_and_its_template_points_there(tmp_path):
    files = template_files()
    assert "wiki/me/about.md" in files and "wiki/me/settings.json" not in files
    schema = " ".join(files["BRAIN.md"].decode().split())
    assert "`wiki/me/settings.json`" in schema and "`brain_set_me`" in schema and "`brain_me`" in schema
    assert "wiki/settings.json" not in schema.replace("wiki/me/settings.json", "")
    brains = _brains(tmp_path)
    brains.bootstrap(ANA)
    assert me.migrate(_files(brains))["schema_text"] is None  # the template's pointer is not moved again
    out = brains.set_me(ANA, "style", "tone.team", "informal e direto", reason="ela disse", day=DAY)
    files = _files(brains)
    assert files["BRAIN.md"] == template_files()["BRAIN.md"]
    assert files["wiki/me/about.md"] == template_files()["wiki/me/about.md"]
    assert json.loads(files["wiki/me/settings.json"])["style"] == {"tone": {"team": "informal e direto"}}
    assert out["migrated"] is True and _log(brains)[0] == 'me: style tone.team = "informal e direto": ela disse'


def test_loose_text_joins_an_about_page_that_already_exists(tmp_path):
    brains = _brains(tmp_path)
    _old_brain(brains)
    head = brains.git.head("people/ana@example.com")
    brains.commit(ANA, message="about", base_head=head, items=[("wiki/me/about.md", b"# Sobre mim\n\nJa escrevi.\n")])
    brains.set_me(ANA, "settings", "autosave", True, reason="resposta dela", day=DAY)
    about = _files(brains)["wiki/me/about.md"].decode()
    assert about.startswith("# Sobre mim\n\nJa escrevi.\n") and "Texto solto que ela escreveu" in about


# ------------------------------------------------------------------ validated: never a free edit
@pytest.mark.parametrize("section,key,value,note,code", [
    ("mood", "x", "y", None, "invalid_section"),
    ("settings", "language", "en", None, "invalid_key"),
    ("settings", "autosave", "yes", None, "invalid_value"),
    ("permissions", "pay_invoice", "do_and_tell", None, "invalid_key"),
    ("permissions", "update_action", "always", None, "invalid_value"),
    ("style", "tone", "formal", None, "invalid_key"),
    ("style", "mood.team", "formal", None, "invalid_key"),
    ("style", "tone.team", "x" * (me.TEXT_MAX + 1), None, "invalid_value"),
    ("preferences", "Not A Slug", "x", None, "invalid_key"),
    ("preferences", "no-such", None, None, "not_found"),
    ("style", "tone.team", "formal", "a note", "invalid_note"),
])
def test_each_change_is_validated_and_a_refused_one_writes_nothing(tmp_path, section, key, value, note, code):
    brains = _brains(tmp_path)
    _old_brain(brains, settings=b'{"autosave": false}')
    head = brains.git.head("people/ana@example.com")
    with pytest.raises(IhoError) as err:
        brains.set_me(ANA, section, key, value, reason="motivo", day=DAY, note=note)
    assert err.value.code == code, err.value.message
    assert brains.git.head("people/ana@example.com") == head  # not even the move


@pytest.mark.parametrize("reason", ["", "ok", "x" * 201])
def test_every_change_says_why(tmp_path, reason):
    brains = _brains(tmp_path)
    brains.bootstrap(ANA)
    with pytest.raises(IhoError) as err:
        brains.set_me(ANA, "settings", "autosave", False, reason=reason, day=DAY)
    assert err.value.code == "invalid_reason"


def test_a_change_to_the_same_value_writes_nothing_and_none_removes(tmp_path):
    brains = _brains(tmp_path)
    brains.bootstrap(ANA)
    brains.set_me(ANA, "preferences", "sem-random", "Não mostra o #random.", reason="ela pediu", day=DAY)
    head = brains.git.head("people/ana@example.com")
    again = brains.set_me(ANA, "preferences", "sem-random", "Não mostra o #random.", reason="de novo", day=DAY)
    assert again["changed"] is False and brains.git.head("people/ana@example.com") == head
    brains.set_me(ANA, "permissions", "update_action", "never", reason="ela pediu", day=DAY)
    brains.set_me(ANA, "permissions", "update_action", None, reason="volta ao padrão", day=DAY)
    brains.set_me(ANA, "preferences", "sem-random", None, reason="não vale mais", day=DAY)
    stored = json.loads(_files(brains)["wiki/me/settings.json"])
    assert stored["permissions"] == {} and stored["preferences"] == {}
    view = me.view(_files(brains), ANA.email, "pt", {})
    assert view["permissions"]["update_action"]["level"] == me.DEFAULT_LEVEL


def test_the_settings_file_is_not_edited_through_the_free_write_tools(tmp_path):
    brains = _brains(tmp_path)
    brains.bootstrap(ANA)
    brains.set_me(ANA, "settings", "autosave", False, reason="resposta dela", day=DAY)
    head = brains.git.head("people/ana@example.com")
    with pytest.raises(IhoError) as err:
        brains.append(ANA, "wiki/me/settings.json", "{}", "x")
    assert err.value.code == "me_settings_by_tool"
    with pytest.raises(IhoError) as err:
        brains.edit(ANA, "wiki/me/settings.json", "false", "true", "x", replace_all=False, base_head=head)
    assert err.value.code == "me_settings_by_tool"
    with pytest.raises(IhoError) as err:
        brains.push(ANA, "x", [{"path": "wiki/me/settings.json", "delete": True}], head)
    assert err.value.code == "me_settings_by_tool"
    # the free text and the connectors stay free
    brains.append(ANA, "wiki/me/about.md", "Gosto de começar cedo.", "about")
    assert brains.autosave(ANA.email) is False


@pytest.mark.parametrize("stored, on", [(b"{not json", True), (b"[]", True), (b'{"settings": {"autosave": "no"}}', True),
                                        (b'{"settings": {"autosave": false}}', False)])
def test_only_an_explicit_false_in_the_new_place_turns_notes_off(tmp_path, stored, on):
    brains = _brains(tmp_path)
    brains.bootstrap(ANA)
    brains.commit(ANA, message="settings", base_head=None, items=[("wiki/me/settings.json", stored)])
    assert brains.autosave(ANA.email) is on
    if stored == b"{not json":  # an unreadable file is kept and shown, not dropped
        assert me.load(_files(brains))["problems"]


def test_set_autosave_keeps_its_answer_through_the_new_place(tmp_path):
    brains = _brains(tmp_path)
    _old_brain(brains, settings=b'{"autosave": true}')
    out = brains.set_autosave(ANA, False, DAY)
    assert out == {"autosave": False, "path": "wiki/me/settings.json", "head": out["head"]} and out["head"]
    stored = json.loads(_files(brains)["wiki/me/settings.json"])
    assert stored["settings"] == {"autosave": False, "autosave_answered": DAY}
    assert brains.autosave(ANA.email) is False
    brains.set_autosave(ANA, False, DAY)  # the same answer again still says when it was given
    assert _log(brains)[0].startswith("me: settings autosave = false: ")


# ------------------------------------------------------------------ one page for the model, through MCP
def test_brain_me_gives_one_page_and_brain_set_me_changes_it(server):
    base, _ = server

    async def flow(s):
        steps = [await call(s, "brain_me")]  # before the brain
        await call(s, "brain_bootstrap")
        steps.append(await call(s, "brain_set_me", {"section": "permissions", "key": "draft_email_reply",
                                                     "value": "do_and_tell", "reason": "ela autorizou"}))
        steps.append(await call(s, "brain_set_me", {"section": "style", "key": "tone.clients",
                                                     "value": "formal, sem emoji", "reason": "ela disse"}))
        steps.append(await call(s, "brain_set_me", {"section": "settings", "key": "autosave",
                                                     "value": "maybe", "reason": "teste"}))
        steps.append(await call(s, "brain_edit", {"path": "wiki/me/settings.json", "old": "formal",
                                                  "new": "informal", "message": "tom"}))
        steps.append(await call(s, "brain_me"))
        steps.append(await call(s, "iho_whoami"))
        return steps

    missing, perm, style, bad, edit, page, who = asyncio.run(mcp_session(base, flow))
    assert missing["error"].startswith("brain_missing")
    assert perm["changed"] is True and perm["path"] == "wiki/me/settings.json"
    assert style["changed"] is True
    assert bad["error"].startswith("invalid_value")
    assert edit["error"].startswith("me_settings_by_tool")
    text = page["briefing"]
    assert "draft_email_reply" in text and "formal, sem emoji" in text and "wiki/me/" in text
    assert "brain_set_me" in text and who["autosave"] is True


def test_the_page_says_what_is_missing_and_what_the_person_wrote(tmp_path):
    brains = _brains(tmp_path)
    brains.bootstrap(ANA)
    head = brains.git.head("people/ana@example.com")
    connectors = ("---\ntitle: Conectores\nvisibility: private\n---\n\n| connector | status | checked |\n|---|---|---|\n"
                  "| Slack | connected | 2026-12-20 |\n| Google Drive | missing | 2026-12-20 |\n"
                  "| Granola | excepted | 2026-12-20 |\n")
    brains.commit(ANA, message="pages", base_head=head, items=[
        ("wiki/me/connectors.md", connectors.encode()),
        ("wiki/me/about.md", me.about_page("pt", "Começo cedo e prefiro mensagens curtas.")),
        ("wiki/people/ana@example.com.md", b"---\ntitle: Ana\n---\n\nGerente de logistica.\n"),
    ])
    view = me.view(_files(brains), ANA.email, "pt", {})
    assert view["missing_connectors"] == ["Google Drive"]
    assert "Começo cedo" in view["about"] and "Sobre mim" not in view["about"]
    text = me.markdown(view, "pt")
    for part in ("Google Drive", "Começo cedo", "Gerente de logistica", "prepare_and_ask"):
        assert part in text, part
    for action in me.ACTIONS:  # every kind of action, with its level, even never set
        assert f"`{action}`" in text
    english = me.markdown(me.view(_files(brains), ANA.email, "en", {}), "en")
    assert "brain_set_me" in english and "Google Drive" in english
