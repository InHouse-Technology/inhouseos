"""Database session for the tracker. iho.tracker.service binds the engine to the server's SQLite file;
the routers only take a Session."""
import json
from collections.abc import Iterator

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

# eventos que contam como movimento da acao e zeram a contagem da expiracao (LAB-239)
MOVEMENT_KINDS = ("created", "bumped", "updated", "reopened", "note", "agent_approval")

SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def migrate(engine: Engine) -> None:
    """Colunas opcionais para bases criadas antes dos agentes pessoais, das metas com hierarquia, do motivo
    do wontfix, da expiracao, de quem fez o done, do processo da acao, do kickoff e fechamento completos do projeto, do contexto de acoes e decisoes, do plano sugerido e das dicas do catalogo (a tabela feature_tips nasce no
    create_all; aqui so as colunas novas de people)."""
    from iho.tracker.goals import split_goals  # aqui dentro: goals importa routers, que importam este modulo

    with engine.begin() as conn:
        action_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(actions)")}
        if "personal_agent" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN personal_agent TEXT")
        if "goal" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN goal TEXT")
        # contexto em Markdown (LAB-270): texto novo, as acoes e decisoes que ja existem ficam sem
        if "context" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN context TEXT")
        if "done_definition" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN done_definition TEXT")
        if "context_links" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN context_links JSON")
        if "suggested_plan" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN suggested_plan JSON")
        if "context" not in {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(decisions)")}:
            conn.exec_driver_sql("ALTER TABLE decisions ADD COLUMN context TEXT")
        if "closed_reason" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN closed_reason VARCHAR(20)")
        if "process" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN process TEXT")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_actions_process ON actions (process)")
        if "executor" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN executor VARCHAR(20)")
            # so o que da para deduzir: done com nota applied de agente pessoal depois da ultima reabertura.
            # O resto fica null (nao informado): chutar human esconderia o trabalho do assistente.
            conn.exec_driver_sql(
                "UPDATE actions SET executor = 'agent' WHERE status = 'done' AND EXISTS (SELECT 1 FROM events n "
                "WHERE n.entity_type = 'action' AND n.entity_id = actions.id AND n.kind = 'note' "
                "AND json_extract(n.payload, '$.agent') IS NOT NULL "
                "AND json_extract(n.payload, '$.result.status') = 'applied' "
                "AND n.id > COALESCE((SELECT MAX(r.id) FROM events r WHERE r.entity_type = 'action' "
                "AND r.entity_id = actions.id AND r.kind = 'reopened'), 0))")
        if "moved_at" not in action_cols:
            conn.exec_driver_sql("ALTER TABLE actions ADD COLUMN moved_at DATE")
            # o ultimo movimento das acoes que ja existiam sai do historico; sem nenhum, o ultimo bump
            kinds = ", ".join(f"'{k}'" for k in MOVEMENT_KINDS)
            conn.exec_driver_sql(
                "UPDATE actions SET moved_at = COALESCE((SELECT MAX(date(e.at)) FROM events e WHERE e.entity_type = 'action' "
                f"AND e.entity_id = actions.id AND e.kind IN ({kinds})), last_bump_at)")
        # dicas do catalogo (LAB-428): quem ja existia comeca sem primeira dica e com dicas ligadas
        person_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(people)")}
        if "tips_since" not in person_cols:
            conn.exec_driver_sql("ALTER TABLE people ADD COLUMN tips_since DATE")
        if "tips_off_at" not in person_cols:
            conn.exec_driver_sql("ALTER TABLE people ADD COLUMN tips_off_at DATETIME")
        project_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(projects)")}
        # kickoff e fechamento completos (LAB-266): texto novo, os projetos que ja existem ficam sem
        for col in ("kickoff", "closing"):
            if col not in project_cols:
                conn.exec_driver_sql(f"ALTER TABLE projects ADD COLUMN {col} TEXT")
        if "primary_goal" not in project_cols:
            conn.exec_driver_sql("ALTER TABLE projects ADD COLUMN primary_goal TEXT")
            # a lista sem hierarquia de antes: a primeira meta vira a primaria, o resto as secundarias
            rows = conn.exec_driver_sql("SELECT id, goals FROM projects WHERE goals IS NOT NULL").fetchall()
            for project_id, raw in rows:
                primary, rest = split_goals(None, json.loads(raw) if isinstance(raw, str) else raw)
                conn.exec_driver_sql("UPDATE projects SET primary_goal = ?, goals = ? WHERE id = ?",
                                     (primary, json.dumps(rest) if rest is not None else None, project_id))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
