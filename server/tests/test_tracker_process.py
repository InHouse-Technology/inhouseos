"""O processo do Playbook a que a OL pertence (process): slug ou slug#passo, conferido no Playbook."""
import pytest

from iho.actor import Actor
from iho.brains import Brains
from iho.config import Settings
from iho.errors import IhoError
from iho.gitstore import GitStore
from iho.links import LinkStore
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
PROCESSES = frozenset({"compras", "b2b/implantacao"})


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", process_slugs=lambda: PROCESSES)
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor=ANA):
    return tracker.run(tool, args, actor)


def action(tracker, title, **extra):
    return run(tracker, "tracker_create_action", {"waiting_on_email": "bia@example.com", "title": title,
                                                   "allow_duplicate": True, **extra})


def test_create_with_process_and_step(tracker):
    a = action(tracker, "Abrir RC do notebook", process="compras#1")
    assert a["process"] == "compras#1"
    # o caminho da pagina tambem vale, sem caixa
    b = action(tracker, "Kickoff do cliente", process="Wiki/Processes/b2b/implantacao.md")
    assert b["process"] == "b2b/implantacao"
    assert action(tracker, "Sem processo")["process"] is None


def test_unknown_process_is_refused_and_lists_the_ones_in_use(tracker):
    with pytest.raises(IhoError) as exc:
        action(tracker, "Pedir viagem", process="viagens")
    assert exc.value.code == "unknown_process"
    assert "b2b/implantacao, compras" in exc.value.message
    with pytest.raises(IhoError):
        action(tracker, "Passo zero", process="compras#0")
    assert run(tracker, "tracker_list_actions", {})["items"] == []  # nada gravado


def test_without_the_playbook_check_process_is_unavailable(tmp_path):
    t = Tracker(tmp_path / "tracker.db")
    with pytest.raises(IhoError) as exc:
        action(t, "Abrir RC", process="compras")
    assert exc.value.code == "processes_unavailable"
    assert action(t, "Sem processo")["process"] is None  # o resto segue igual
    t.engine.dispose()


def test_update_sets_changes_and_clears_with_history(tracker):
    a = action(tracker, "Aprovar pagamento")
    got = run(tracker, "tracker_update_action", {"action_id": a["id"], "process": "compras#6"})
    assert got["process"] == "compras#6"
    got = run(tracker, "tracker_update_action", {"action_id": a["id"], "process": None})
    assert got["process"] is None
    with pytest.raises(IhoError) as exc:
        run(tracker, "tracker_update_action", {"action_id": a["id"], "process": "nao-existe"})
    assert exc.value.code == "unknown_process"
    with tracker.engine.connect() as db:
        rows = db.exec_driver_sql("SELECT payload FROM events WHERE entity_id = ? AND kind = 'updated' ORDER BY id",
                                  (a["id"],)).all()
    assert [r[0] for r in rows] == ['{"changes": {"process": {"from": null, "to": "compras#6"}}}',
                                    '{"changes": {"process": {"from": "compras#6", "to": null}}}']


def test_list_filters_by_process_step_or_none(tracker):
    whole = {action(tracker, t, process=p)["id"] for t, p in (("RC", "compras#1"), ("PO", "compras#2"), ("Compra", "compras"))}
    other = action(tracker, "Kickoff", process="b2b/implantacao")["id"]
    loose = action(tracker, "Solta")["id"]

    def ids(**f):
        return {i["id"] for i in run(tracker, "tracker_list_actions", f)["items"]}

    assert ids(process="compras") == whole
    assert len(ids(process="compras#2")) == 1
    assert ids(process="b2b/implantacao") == {other}
    assert ids(process="none") == {loose}
    assert ids(process="compra") == set()  # o slug inteiro, nao um prefixo


def test_playbook_processes_in_use(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                        dev_user="ana@example.com", allowed_domains="example.com")
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    assert brains.process_slugs() == frozenset()  # sem Playbook
    brains.git.create("company")
    page = lambda status="ativo", extra="": f"---\ntitle: x\nstatus: {status}\n{extra}---\n\n# x\n".encode()
    brains.git.commit("company", message="processos", author_name="Ana", author_email="ana@example.com", items=[
        ("wiki/processes/compras.md", page()),
        ("wiki/processes/b2b/implantacao.md", page()),
        ("wiki/processes/sem-frontmatter.md", b"# so texto\n"),
        ("wiki/processes/_modelo.md", page()),
        ("wiki/processes/antigo.md", page("descontinuado")),
        ("wiki/processes/piloto-v1.md", page(extra="superseded_by: wiki/processes/compras.md\n")),
        ("wiki/processes/notas.txt", b"x"),
        ("wiki/policies/viagens.md", page()),
    ])
    assert brains.process_slugs() == frozenset({"compras", "b2b/implantacao", "sem-frontmatter"})
