"""A OL lida por uma LLM (LAB-432): tracker_get_action, a linha do tempo unica e a frase de estado."""
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.auth import Identity, current_identity, get_or_create_person
from iho.tracker.config import settings as tracker_settings
from iho.tracker.db import get_db
from iho.tracker import db as tracker_db
from iho.tracker.models import Action
from iho.tracker.routers import actions
from iho.tracker.service import Tracker
from iho.tracker.timeline import state_line

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
DAVI = Actor("davi@example.com", "test")
ZE = Actor("ze@example.com", "test")  # nao pediu, nao deve, nao e do projeto nem lideranca
UI = Path(__file__).resolve().parents[1] / "src" / "iho" / "tracker" / "ui"
TODAY = date.today()


@pytest.fixture
def tracker(tmp_path):
    t = Tracker(tmp_path / "tracker.db")
    yield t
    t.engine.dispose()


def create(t, actor=ANA, **extra):
    return t.run("tracker_create_action", {"waiting_on_email": BIA.email, "title": "Mandar a proposta revisada",
                                           **extra}, actor)


def note(t, aid, text, actor=BIA, **extra):
    return t.run("tracker_record_event", {"entity_type": "action", "entity_id": aid, "kind": "note",
                                          "payload": {"text": text, **extra}}, actor)


def md(t, aid, actor=ANA, **extra):
    """O que a LLM recebe: o briefing em Markdown."""
    return t.run("tracker_get_action", {"action_id": aid, **extra}, actor)["briefing"]


def get(t, aid, actor=ANA):
    """O mesmo briefing em JSON, o que a tela /ol/N le."""
    r = _api(t, actor).get(f"/api/actions/{aid}/briefing")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_briefing_has_everything_and_the_whole_timeline(tracker):
    a = create(tracker, context="A Vértice pediu o frete por região.", done_definition="Proposta enviada à Vértice",
               due_at=(TODAY + timedelta(days=10)).isoformat(),
               context_links=[{"url": f"https://example.com/{i}", "label": str(i)} for i in range(3)],
               suggested_plan={"steps": [{"text": "Buscar a proposta", "who": "agente"}]})
    for i in range(6):  # mais que as 3 notas da lista
        note(tracker, a["id"], f"parte {i} entregue", evidence=f"https://example.com/parte-{i}")
    tracker.run("tracker_bump_action", {"action_id": a["id"]}, ANA)
    tracker.run("tracker_update_action", {"action_id": a["id"], "waiting_on_email": DAVI.email}, ANA)
    tracker.run("tracker_record_event", {"entity_type": "action", "entity_id": a["id"], "kind": "follow_up_sent"}, ANA)
    tracker.run("tracker_close_action", {"action_id": a["id"], "evidence": "https://example.com/feito",
                                         "expect_title_contains": "proposta"}, DAVI)
    tracker.run("tracker_reopen_action", {"action_id": a["id"], "reason": "faltou o anexo"}, ANA)

    b = get(tracker, a["id"])
    assert b["ref"] == f"OL-{a['id']:04d}" and b["title"] == "Mandar a proposta revisada"
    assert b["requester"]["email"] == ANA.email and b["waiting_on"]["email"] == DAVI.email
    assert b["done_definition"] == "Proposta enviada à Vértice" and b["context"] == "A Vértice pediu o frete por região."
    assert len(b["context_links"]) == 3 and b["suggested_plan"]["steps"][0]["text"] == "Buscar a proposta"
    assert b["state"] and b["next_step"].startswith(DAVI.email)
    types = [e["type"] for e in b["timeline"]]
    assert types == ["created", *["note"] * 6, "bumped", "updated", "follow_up_sent", "closed", "reopened"]
    texts = [e["text"] for e in b["timeline"]]
    assert all(f"parte {i} entregue" in " ".join(texts) for i in range(6))  # a linha do tempo inteira
    assert f"cobrou {BIA.email}" in texts[7]  # a cobranca de antes da reatribuicao cita quem devia entao
    assert f"{BIA.email} → {DAVI.email}" in texts[8] and f"a {DAVI.email}" in texts[9]
    assert "https://example.com/feito" in texts[10] and "faltou o anexo" in texts[11]
    assert [e["by"]["email"] for e in b["timeline"][:2]] == [ANA.email, BIA.email]
    assert all(e["by"]["agent"] is None for e in b["timeline"])
    assert all(e["at"].endswith("-03:00") for e in b["timeline"])  # no fuso da empresa
    # a LLM recebe o mesmo briefing em Markdown: estado, proximo passo, tudo e a linha do tempo inteira
    text = md(tracker, a["id"])
    assert text.startswith(f"# {b['ref']} · Mandar a proposta revisada")
    assert f"**Estado:** {b['state']}" in text and f"**Próximo passo:** {b['next_step']}" in text
    assert f"- Quem deve: {DAVI.email}\n" in text and "- Pronto: Proposta enviada à Vértice" in text
    assert "## Contexto\n\nA Vértice pediu o frete por região." in text
    assert all(f"https://example.com/{i}" in text for i in range(3)) and "1. Buscar a proposta" in text
    timeline = text.split("## Linha do tempo\n\n")[1].splitlines()
    assert len(timeline) == 12 and all(e["text"] in line for e, line in zip(b["timeline"], timeline))
    assert " · bumped · " in timeline[7] and " · reopened · " in timeline[11]
    # a lista continua leve: as 3 ultimas notas
    listed = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    assert len(listed["notes"]) == 3 and listed["state"] == b["state"]


def test_an_action_the_caller_cannot_see_is_not_found(tracker):
    a = create(tracker)
    note(tracker, a["id"], "detalhe que so os envolvidos veem")
    assert "detalhe que so os envolvidos veem" in md(tracker, a["id"], BIA)
    with pytest.raises(IhoError) as err:
        md(tracker, a["id"], ZE)
    assert err.value.status == 404 and "detalhe" not in err.value.message
    with pytest.raises(IhoError):
        md(tracker, 9999, ANA)
    assert _api(tracker, ZE).get(f"/api/actions/{a['id']}/briefing").status_code == 404


def test_get_action_only_reads(tracker):
    tool = next(t for t in tracker.catalog() if t["name"] == "tracker_get_action")
    assert tool["annotations"]["readOnlyHint"] is True
    assert tool["inputSchema"]["required"] == ["action_id"]
    a = create(tracker)
    before = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    out = tracker.run("tracker_get_action", {"action_id": a["id"]}, ANA)
    assert set(out) == {"id", "ref", "url", "status", "briefing"} and out["status"] == "open"
    assert tracker.run("tracker_list_actions", {}, ANA)["items"][0] == before


# ---------------------------------------------------------------- frase de estado
def _state(tracker, aid, as_of):
    db = tracker_db.SessionLocal()
    try:
        return state_line(db.get(Action, aid), as_of)
    finally:
        db.close()


def test_state_sentence_for_the_main_cases(tracker):
    late = create(tracker, title="Enviar o briefing", due_at=(TODAY - timedelta(days=3)).isoformat())
    s = get(tracker, late["id"])["state"]
    assert s.startswith("atrasada 3 dias (desde ") and f"espera {BIA.email} desde" in s and "prazo era" in s

    due = create(tracker, title="Fechar a cotação", due_at=(TODAY + timedelta(days=1)).isoformat())
    assert get(tracker, due["id"])["state"].endswith("prazo amanhã (" + (TODAY + timedelta(days=1)).strftime("%d/%m") + ")")

    sla = create(tracker, title="Revisar o contrato", sev=3)
    assert "SLA da sev3 vence" in get(tracker, sla["id"])["state"]

    ext = create(tracker, title="Cotação da transportadora", waiting_external="Transportadora Rápida",
                 review_at=(TODAY - timedelta(days=2)).isoformat())
    s = get(tracker, ext["id"])["state"]
    assert s.startswith("espera Transportadora Rápida desde") and f"acompanha {BIA.email}" in s
    assert "reavaliação vencida desde" in s and "atrasada" not in s

    own = create(tracker, BIA, title="Anotar a reunião de sexta")
    assert f"{BIA.email} anotou para si" in get(tracker, own["id"], BIA)["state"]

    done = create(tracker, title="Pagar a nota da Movix")
    tracker.run("tracker_close_action", {"action_id": done["id"], "evidence": "TED feito", "expect_title_contains": "Movix"}, ANA)
    assert get(tracker, done["id"])["state"] == f"feita em {TODAY.strftime('%d/%m')}"
    assert get(tracker, done["id"])["next_step"].startswith("Nenhum: a OL está fechada")

    gave_up = create(tracker, title="Trocar o fornecedor de caixas")
    tracker.run("tracker_close_action", {"action_id": gave_up["id"], "status": "wontfix", "reason": "desistencia",
                                         "expect_title_contains": "caixas"}, ANA)
    assert get(tracker, gave_up["id"])["state"].endswith("(desistência)")


def test_state_counts_from_the_reassignment_and_shows_the_reopen(tracker):
    a = create(tracker, asked_at=(TODAY - timedelta(days=10)).isoformat())
    tracker.run("tracker_update_action", {"action_id": a["id"], "waiting_on_email": DAVI.email}, ANA)
    assert f"espera {DAVI.email} desde {TODAY.strftime('%d/%m')}" in get(tracker, a["id"])["state"]
    tracker.run("tracker_close_action", {"action_id": a["id"], "evidence": "feito", "expect_title_contains": "proposta"}, DAVI)
    tracker.run("tracker_reopen_action", {"action_id": a["id"], "reason": "faltou"}, ANA)
    assert get(tracker, a["id"])["state"].endswith(f"reaberta em {TODAY.strftime('%d/%m')}")


def test_state_is_in_english_for_an_english_company(tmp_path):
    t = Tracker(tmp_path / "en.db", language="en")
    try:
        a = t.run("tracker_create_action", {"waiting_on_email": BIA.email, "title": "Send the proposal",
                                            "due_at": (TODAY - timedelta(days=2)).isoformat()}, ANA)
        b = get(t, a["id"])
        assert b["state"].startswith("overdue 2 days (since ") and f"waiting on {BIA.email}" in b["state"]
        assert b["timeline"][0]["text"].startswith("Opened the action:")
        assert b["next_step"].startswith(f"{BIA.email} delivers: Send the proposal.")
        text = md(t, a["id"])
        assert "**State:**" in text and "## Timeline" in text and "Estado" not in text
    finally:
        t.engine.dispose()
        tracker_settings.language = "pt"


def test_an_unknown_event_type_still_has_a_text(tracker):
    """Tipos novos (as mensagens entre agentes da LAB-429) entram na mesma linha do tempo, com o texto do payload."""
    a = create(tracker)
    db = tracker_db.SessionLocal()
    try:
        from iho.tracker.events import record
        record(db, actor_id=None, entity_type="action", entity_id=a["id"], kind="agent_question",
               payload={"text": "O frete entra no total?"})
        db.commit()
    finally:
        db.close()
    last = get(tracker, a["id"])["timeline"][-1]
    assert last["type"] == "agent_question" and last["text"] == "O frete entra no total?" and last["by"] is None


# ---------------------------------------------------------------- a tela /ol/N
def _api(tracker, who: Actor) -> TestClient:
    app = FastAPI()
    app.include_router(actions.router)

    def db():
        s = tracker_db.SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def ident():
        s = tracker_db.SessionLocal()
        i = Identity(email=who.email, via="web")
        i.person = get_or_create_person(s, who.email)
        s.commit()
        return i

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[current_identity] = ident
    return TestClient(app)


def test_the_screen_reads_the_same_briefing_and_timeline(tracker):
    a = create(tracker)
    note(tracker, a["id"], "parte 1 entregue")
    tracker.run("tracker_bump_action", {"action_id": a["id"]}, ANA)
    text = md(tracker, a["id"])
    web = get(tracker, a["id"])
    assert all(f" · {e['type']} · " in text and e["text"] in text for e in web["timeline"])
    assert web["state"] in text and web["next_step"] in text
    assert web["timeline"][1]["data"] == {"text": "parte 1 entregue"}  # a tela recebe o payload (proposta, mudancas)
    timeline = _api(tracker, ANA).get(f"/api/actions/{a['id']}/timeline").json()
    assert [e["id"] for e in timeline] == [e["id"] for e in web["timeline"]]
    assert _api(tracker, ZE).get(f"/api/actions/{a['id']}/briefing").status_code == 404
    assert _api(tracker, ZE).get(f"/api/actions/{a['id']}/timeline").status_code == 404
    page = (UI / "item.js").read_text()
    assert "`${base}/briefing`" in page and "brief.timeline.map((e) => timelineItem(e, ctx))" in page
    assert "Linha do tempo" in page and "Próximo passo: " in page
