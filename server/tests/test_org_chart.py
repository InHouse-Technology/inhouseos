"""wiki/org.md: each person writes their own row; a manager counts only once confirmed."""
from __future__ import annotations

import pytest

from iho import org_chart

ADMIN_FILE = b"""---
title: Organograma
status: confirmado
---

# Organograma

Texto do admin que fica.

| email | name | area | manager_email | team_code |
|---|---|---|---|---|
| bia@example.com | Bia | Vendas |  | V1 |
| caio@example.com | Caio | Vendas | bia@example.com | V2 |

Fonte: RH.
"""


def by_email(data):
    return {p.email: p for p in org_chart.people(data)}


def test_rows_an_admin_wrote_before_the_status_column_count_as_confirmed():
    people = by_email(ADMIN_FILE)
    assert people["caio@example.com"].manager_email == "bia@example.com"
    assert people["caio@example.com"].manager_confirmed is True
    assert people["bia@example.com"].manager_email is None and not people["bia@example.com"].c_level


def test_set_me_writes_only_the_callers_row_and_keeps_the_rest_of_the_file():
    data, row = org_chart.set_me(ADMIN_FILE, "Dani@Example.com", name="Dani", title="Analista", area="Vendas",
                                 manager_email="bia@example.com")
    text = data.decode()
    assert "Texto do admin que fica." in text and "Fonte: RH." in text and "status: confirmado" in text
    assert row["manager_status"] == org_chart.PENDING
    people = by_email(data)
    assert people["dani@example.com"].manager_confirmed is False
    assert people["caio@example.com"].manager_confirmed is True  # untouched
    assert "| caio@example.com | Caio |  | Vendas | bia@example.com |  |  | V2 |" in text  # extra column kept


def test_unchanged_manager_keeps_its_status_and_a_new_one_starts_pending():
    data, row = org_chart.set_me(ADMIN_FILE, "caio@example.com", name=None, title="SDR", area="Vendas",
                                 manager_email="bia@example.com")
    assert row["manager_status"] == "" and by_email(data)["caio@example.com"].manager_confirmed
    assert row["name"] == "Caio" and row["title"] == "SDR"
    data, row = org_chart.set_me(data, "caio@example.com", name=None, title="SDR", area="Vendas",
                                 manager_email="eva@example.com")
    assert row["manager_status"] == org_chart.PENDING and not by_email(data)["caio@example.com"].manager_confirmed
    data, row = org_chart.set_me(data, "caio@example.com", name=None, title="SDR", area="Vendas", manager_email="")
    assert row["manager_email"] == "" and by_email(data)["caio@example.com"].manager_email is None


def test_set_me_never_touches_c_level():
    admin = ADMIN_FILE.replace(b"| team_code |", b"| team_code | c_level |").replace(b"|---|---|---|---|---|",
                                                                                     b"|---|---|---|---|---|---|")
    admin = admin.replace(b"| V1 |", b"| V1 | sim |").replace(b"| V2 |", b"| V2 |  |")
    assert by_email(admin)["bia@example.com"].c_level
    data, _ = org_chart.set_me(admin, "bia@example.com", name=None, title="Diretora", area="Vendas", manager_email=None)
    assert by_email(data)["bia@example.com"].c_level
    data, _ = org_chart.set_me(data, "caio@example.com", name=None, title="SDR", area="Vendas",
                               manager_email="bia@example.com")
    assert not by_email(data)["caio@example.com"].c_level


def test_confirm_and_refuse_by_the_named_manager_only():
    data, _ = org_chart.set_me(ADMIN_FILE, "dani@example.com", name="Dani", title="Analista", area="Vendas",
                               manager_email="bia@example.com")
    assert [p.email for p in org_chart.pending_for(data, "bia@example.com")] == ["dani@example.com"]
    with pytest.raises(LookupError):
        org_chart.confirm(data, "caio@example.com", "dani@example.com", True)
    confirmed, _ = org_chart.confirm(data, "bia@example.com", "dani@example.com", True)
    assert by_email(confirmed)["dani@example.com"].manager_confirmed
    assert org_chart.pending_for(confirmed, "bia@example.com") == []
    refused, row = org_chart.confirm(data, "bia@example.com", "dani@example.com", False)
    assert row["manager_email"] == "" and by_email(refused)["dani@example.com"].manager_email is None


def test_invalid_input_and_a_missing_file():
    for manager in ("me@example.com", "not-an-email"):
        with pytest.raises(ValueError):
            org_chart.set_me(None, "me@example.com", name=None, title="X", area="Y", manager_email=manager)
    with pytest.raises(ValueError):
        org_chart.set_me(None, "me@example.com", name=None, title="X" * 200, area="Y", manager_email=None)
    data, row = org_chart.set_me(None, "me@example.com", name="Me | Myself", title="CEO", area="Diretoria",
                                 manager_email=None)
    assert data.decode().startswith("---\ntitle: Organograma") and row["name"] == "Me / Myself"
    assert by_email(data)["me@example.com"].title == "CEO"
    assert org_chart.people(None) == [] and org_chart.people(b"# no table") == []
