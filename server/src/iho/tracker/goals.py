"""Metas impactadas: o projeto tem uma meta primaria oficial e metas secundarias; a OL herda a
primaria do projeto ou recebe a sua.

Meta e texto livre (as metas do periodo vem do Compass, ex.: Receita, Custo/Margem, Retencao,
EBITDA). Caixa, acento e espaco repetido nao distinguem metas: 'Retenção' e 'retencao' sao a mesma.
"""
from iho.tracker.routers.common import fold


def clean_goal(value: str | None) -> str | None:
    """Espaco repetido vira um; vazio vira None."""
    text = " ".join((value or "").split())
    return text or None


def same_goal(a: str | None, b: str | None) -> bool:
    return bool(a and b) and fold(a) == fold(b)


def split_goals(primary: str | None, secondary: list[str] | None) -> tuple[str | None, list[str] | None]:
    """Primaria e secundarias limpas. Sem primaria, a primeira da lista vira a primaria (projetos de
    antes da hierarquia e clientes que ainda mandam so `goals`). As secundarias nao repetem a
    primaria nem entre si; lista vazia vira None."""
    primary = clean_goal(primary)
    rest = [g for g in (clean_goal(x) for x in secondary or []) if g]
    if primary is None and rest:
        primary = rest.pop(0)
    seen = {fold(primary)} if primary else set()
    out = []
    for g in rest:
        if fold(g) not in seen:
            seen.add(fold(g))
            out.append(g)
    return primary, out or None
