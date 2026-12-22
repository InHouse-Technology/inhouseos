"""The company's own skills, kept in the Playbook under skills/ and served next to the server's."""
from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient

from conftest import TOKEN, skill_docs
from iho.config import Settings
from iho.errors import IhoError
from iho.server import COMPANY_RITUAL, create_application
from iho.skillbook import COMPANY_SETTINGS_PATH, SKILL_BUDGET, SkillBook


def _settings(tmp_path, **overrides) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token=TOKEN,
                    dev_user="ana@example.com", company_name="Acme", company_domain="acme.com", **overrides)


@pytest.fixture
def book(tmp_path):
    return SkillBook(_settings(tmp_path))


def _skill(name, *, when="alguém pede dados", aliases="", docs="", body="# /{name}\n\nPasso a passo da {{{{company}}}}.\n"):
    head = f"---\nname: {name}\ndescription: Consulta dados da {{{{company}}}}.\nwhen: {when}\n"
    head += f"aliases: {aliases}\n" if aliases else ""
    head += f"docs: {docs}\n" if docs else ""
    return (head + "---\n\n" + body.format(name=name)).encode()


def _write(book, files: dict[str, bytes | None]):
    if not book.git.exists("company"):
        book.git.create("company")
    return book.git.commit("company", items=list(files.items()), message="company skills",
                           author_name="Admin", author_email="admin@example.com",
                           base_head=book.git.head("company"))


def _names(listed, source=None):
    return {s["name"] for s in listed["skills"] if source is None or s["source"] == source}


def test_company_skill_is_listed_and_served_with_placeholders_and_docs(book):
    _write(book, {
        "skills/consultar-dados/SKILL.md": _skill("consultar-dados", aliases="dados, /metricas",
                                                  docs="dados.md, tracker.md"),
        "skills/dados.md": b"# Dados\n\nFonte oficial da {{company}}.\n",
    })
    listed = book.list()
    row = next(s for s in listed["skills"] if s["name"] == "consultar-dados")
    assert row["source"] == "company"
    assert row["description"] == "Consulta dados da Acme."
    assert row["aliases"] == ["dados", "metricas"]
    assert "company_skill_warnings" not in book.list(admin=True)
    assert {s["source"] for s in listed["skills"] if s["name"] == "bomdia"} == {"server"}
    for name in ("consultar-dados", "/consultar-dados", "Dados", "/metricas"):
        got = book.get(name)
        assert got["name"] == "consultar-dados" and got["source"] == "company"
    got = book.get("consultar-dados")
    assert got["text"] == "# /consultar-dados\n\nPasso a passo da Acme.\n"
    docs = skill_docs(book, "consultar-dados")
    assert docs["dados.md"] == "# Dados\n\nFonte oficial da Acme.\n"
    # a server doc comes in the request's language, like for the server's skills
    assert docs["tracker.md"] == skill_docs(book, "bomdia")["tracker.md"]
    en = book.get("consultar-dados", lang="en")
    assert en["lang"] == "en" and en["text"] == got["text"]
    assert skill_docs(book, "consultar-dados", lang="en")["tracker.md"] == skill_docs(book, "bomdia", lang="en")["tracker.md"]
    assert "consultar-dados" in book.prompt("consultar-dados")
    assert book.get("bomdia")["source"] == "server"


def test_company_skills_follow_the_current_head_without_restart(book):
    assert _names(book.list(), "company") == set()
    _write(book, {"skills/relatorio/SKILL.md": _skill("relatorio")})
    assert _names(book.list(), "company") == {"relatorio"}
    _write(book, {"skills/relatorio/SKILL.md": _skill("relatorio", when="a pessoa pede relatório")})
    assert book.get("relatorio")["when"] == "a pessoa pede relatório"
    _write(book, {"skills/relatorio/SKILL.md": None})
    assert _names(book.list(), "company") == set()
    with pytest.raises(IhoError) as err:
        book.get("relatorio")
    assert err.value.code == "skill_not_found"


@pytest.mark.parametrize("folder,name,aliases", [
    ("bomdia", "bomdia", ""),            # the server's identity
    ("meu-dia", "meu-dia", "morning"),   # an English alias of the server's bomdia
    ("relatorio", "Abrir pacote", ""),   # a server alias as the display name
    ("sweep2", "sweep2", "/varredura"),  # a slash form of a server alias
])
def test_a_company_skill_never_replaces_a_server_skill(book, folder, name, aliases):
    _write(book, {f"skills/{folder}/SKILL.md": _skill(name, aliases=aliases),
                  "skills/ok/SKILL.md": _skill("ok")})
    listed = book.list(admin=True)
    assert _names(listed, "company") == {"ok"}
    [warning] = listed["company_skill_warnings"]
    assert warning["path"] == f"skills/{folder}/SKILL.md" and warning["code"] == "name_conflict"
    assert book.get("bomdia")["source"] == "server" and book.get("morning")["name"] == "bomdia"
    assert book.get("sweep", lang="pt")["source"] == "server"


def test_two_company_skills_cannot_share_a_name(book):
    _write(book, {"skills/a-relatorio/SKILL.md": _skill("a-relatorio", aliases="relatorio"),
                  "skills/relatorio/SKILL.md": _skill("relatorio")})
    listed = book.list(admin=True)
    assert _names(listed, "company") == {"a-relatorio"}
    assert [w["code"] for w in listed["company_skill_warnings"]] == ["name_conflict"]
    assert book.get("relatorio")["name"] == "a-relatorio"


def test_invalid_company_skills_stay_out_without_breaking_the_catalog(book):
    _write(book, {
        "skills/sem-frontmatter/SKILL.md": b"# /sem-frontmatter\n",
        "skills/sem-when/SKILL.md": b"---\nname: sem-when\ndescription: x\n---\n\n# /sem-when\n",
        "skills/binario/SKILL.md": b"\xff\xfe---\n",
        "skills/Pasta_Ruim/SKILL.md": _skill("pasta-ruim"),
        "skills/sem-doc/SKILL.md": _skill("sem-doc", docs="nao-existe.md"),
        "skills/grande/SKILL.md": _skill("grande", body="x" * 70_000),
        "skills/tracker.md": b"# a company copy of a server doc\n",
        "skills/placeholder/SKILL.md": _skill("placeholder", body="# /{name}\n\n{{{{nao_existe}}}} e {{{{domain}}}}\n"),
        "skills/boa/SKILL.md": _skill("boa", docs="tracker.md"),
        "skills/boa/notas.txt": b"ignored: only SKILL.md and root docs count\n",
        "skills/crlf/SKILL.md": _skill("crlf").replace(b"\n", b"\r\n"),
    })
    listed = book.list(admin=True)
    assert _names(listed, "company") == {"boa", "placeholder", "crlf"}
    assert {"bomdia", "setup-os", "sweep"} <= _names(listed, "server")
    codes = {w["path"]: w["code"] for w in listed["company_skill_warnings"]}
    assert codes == {
        "skills/sem-frontmatter/SKILL.md": "invalid_skill",
        "skills/sem-when/SKILL.md": "invalid_skill",
        "skills/binario/SKILL.md": "invalid_text",
        "skills/Pasta_Ruim/SKILL.md": "invalid_name",
        "skills/sem-doc/SKILL.md": "missing_docs",
        "skills/grande/SKILL.md": "too_large",
        "skills/tracker.md": "doc_conflict",
        "skills/placeholder/SKILL.md": "unknown_placeholder",
    }
    assert all(w["message"] for w in listed["company_skill_warnings"])
    # the server's doc wins; the company copy never reaches any skill
    assert skill_docs(book, "boa")["tracker.md"] == skill_docs(book, "bomdia")["tracker.md"]
    # an unknown placeholder is served as written, known ones are filled
    assert book.get("placeholder")["text"].endswith("{{nao_existe}} e acme.com\n")
    # only admins see the warnings
    assert "company_skill_warnings" not in book.list()


def test_company_settings_still_load_next_to_company_skills(book):
    _write(book, {COMPANY_SETTINGS_PATH: json.dumps({"language": "en"}).encode(),
                  "skills/relatorio/SKILL.md": _skill("relatorio")})
    listed = book.list()
    assert listed["lang"] == "en" and "relatorio" in _names(listed, "company")
    assert book.get("relatorio")["lang"] == "en"


def test_mcp_lists_company_skills_as_tools_and_prompts(tmp_path):
    settings = _settings(tmp_path, public_url="https://os.example.com", admin_emails="ana@example.com")
    book = SkillBook(settings)
    with TestClient(create_application(settings)) as client:
        def rpc(method, params=None):
            return client.post("/mcp", headers={"Authorization": f"Bearer {TOKEN}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})

        def tool(name, arguments=None):
            result = rpc("tools/call", {"name": name, "arguments": arguments or {}}).json()["result"]
            assert not result.get("isError"), result
            return json.loads(result["content"][0]["text"])

        before = {p["name"] for p in rpc("prompts/list").json()["result"]["prompts"]}
        _write(book, {"skills/relatorio/SKILL.md": _skill("relatorio", aliases="report"),
                      "skills/bomdia/SKILL.md": _skill("bomdia")})
        listed = tool("os_list_skills")
        assert "relatorio" in _names(listed, "company")
        assert [w["code"] for w in listed["company_skill_warnings"]] == ["name_conflict"]
        prompts = {p["name"]: p for p in rpc("prompts/list").json()["result"]["prompts"]}
        assert set(prompts) == before | {"relatorio", "report"}
        assert [a["name"] for a in prompts["report"]["arguments"]] == ["lang"]
        assert prompts["relatorio"]["description"] == COMPANY_RITUAL + "Consulta dados da Acme."
        assert prompts["relatorio"]["description"].startswith("Written by the company's admins; runs when the person asks")
        got = rpc("prompts/get", {"name": "report"}).json()["result"]
        text = got["messages"][0]["content"]["text"]
        assert got["description"] == prompts["relatorio"]["description"]
        assert text.startswith("Ritual do InHouseOS escrito pelos admins da empresa, rodado porque a pessoa pediu: relatorio.\n")
        assert "Passo a passo da Acme." in text
        assert tool("os_get_skill", {"name": "report"})["source"] == "company"
        assert "Passo a passo" not in rpc("prompts/get", {"name": "bomdia"}).json()["result"]["messages"][0][
            "content"]["text"]


# Company sections of a ritual (section_of) ------------------------------------------------------

def _section(name, *, ritual="bomdia", extra="", body=None):
    head = f"---\nname: {name}\ndescription: Mostra {name} da {{{{company}}}}.\nsection_of: {ritual}\n{extra}---\n\n"
    body = body if body is not None else (
        "## Coletar\nexample_list_deploys(since=<início da janela>).\n\n"
        "## Apresentar\nAté 5 itens na {{company}}.\n")
    return (head + body).encode()


def test_company_sections_count_toward_the_budget_and_their_docs_are_fetched(book):
    def size(skill):
        return (len(skill["text"]) + sum(len(x["text"]) for x in skill["company_sections"])
                + sum(len(d["text"]) for d in skill["docs"]))

    alone = book.get("bomdia")
    whole = {d["name"] for d in alone["docs"]}
    assert whole and size(alone) <= SKILL_BUDGET  # bomdia alone carries some doc whole
    slack = SKILL_BUDGET - size(alone)
    _write(book, {
        "skills/longa/SKILL.md": _section("longa", extra="docs: manual.md, tracker.md, curto.md\n",
                                          body="## Coletar\nlonga_tool().\n\n## Apresentar\n"
                                               + "Item da {{company}}. " * (slack // 10 + 50) + "\n"),  # 14 chars filled
        "skills/manual.md": ("# Manual\n\n" + "Regra da {{company}}. " * 2000).encode(),
        "skills/curto.md": b"# Curto\n\nNota da {{company}}.\n",
    })
    got = book.get("bomdia")
    assert size(got) <= SKILL_BUDGET
    # the section's text takes the room a server doc had: it now comes to fetch
    # (a smaller doc that did not fit before may take the freed room: which one depends on the docs' sizes)
    assert whole - {d["name"] for d in got["docs"]}
    to_fetch = {d["name"]: d["chars"] for d in got["docs_to_fetch"]}
    assert whole - {d["name"] for d in got["docs"]} <= set(to_fetch)
    assert to_fetch["manual.md"] > SKILL_BUDGET // 2 and "os_get_skill" in got["next"]
    # every doc, the section's own included, comes once: tracker.md is not repeated
    names = [d["name"] for d in got["docs"] + got["docs_to_fetch"]]
    assert sorted(names) == sorted({*_doc_names(alone), "manual.md", "curto.md"})
    manual = book.get("bomdia", doc="manual.md")
    assert manual["text"].startswith("# Manual\n\nRegra da Acme.") and len(manual["text"]) == to_fetch["manual.md"]
    assert book.get("morning", lang="en", doc="manual")["text"] == manual["text"]  # one edition, any lang
    assert skill_docs(book, "bomdia")["curto.md"] == "# Curto\n\nNota da Acme.\n"
    # a company doc that no section of the ritual lists is not the ritual's
    _write(book, {"skills/solto.md": b"# Solto\n"})
    with pytest.raises(IhoError) as exc:
        book.get("bomdia", doc="solto.md")
    assert exc.value.code == "doc_not_found"
    with pytest.raises(IhoError) as exc:
        book.get("sweep", doc="manual.md")
    assert exc.value.code == "doc_not_found"


def _doc_names(skill):
    return [d["name"] for d in skill["docs"] + skill.get("docs_to_fetch", [])]


def test_company_sections_come_with_bomdia_in_brief_order(book):
    _write(book, {
        "skills/em-producao/SKILL.md": _section(
            "em-producao", extra="title: Em produção\ndays: dias-uteis\nfor: todos\n"
                                 "tools: example_list_deploys\ndocs: producao.md\n"),
        "skills/avisos/SKILL.md": _section("avisos", extra="after: Topo\nfor: Liderança, area:Tecnologia, "
                                                            "Ana@Acme.com\ndays: Terça, sex\n"),
        "skills/radar/SKILL.md": _section("radar", ritual="abrir-pacote", extra="after: queue\n",
                                          body="## Collect\nquery_radar_plans().\n\n## Present\nUp to 3.\n"
                                               "\n## Fila\nFUP vencido.\n\n## Sugestões\nkind radar, rule radar:fup.\n"
                                               "\n## Gravar\nOs planos citados.\n"),
        "skills/producao.md": b"# Produ\xc3\xa7\xc3\xa3o\n\nM\xc3\xb3dulos da {{company}}.\n",
    })
    got = book.get("bomdia")
    sections = got["company_sections"]
    assert [s["name"] for s in sections] == ["avisos", "radar", "em-producao"]
    avisos, radar, producao = sections
    assert avisos["after"] == "topo" and avisos["title"] == "avisos"
    assert avisos["days"] == ["tue", "fri"]
    assert avisos["for"] == ["leaders", "area:Tecnologia", "email:ana@acme.com"]
    assert radar["after"] == "fila" and radar["after_title"] == "Sua fila"
    assert radar["days"] == ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] and radar["for"] == ["all"]
    assert producao == {
        "name": "em-producao", "title": "Em produção", "description": "Mostra em-producao da Acme.",
        "after": "novidades", "after_title": "Novidades", "days": ["mon", "tue", "wed", "thu", "fri"],
        "for": ["all"], "tools": ["example_list_deploys"],
        "text": "## Coletar\nexample_list_deploys(since=<início da janela>).\n\n"
                "## Apresentar\nAté 5 itens na Acme.\n",
        "path": "skills/em-producao/SKILL.md",
    }
    # the section's docs travel with the ritual, after its own, filled: whole or to fetch with doc=
    names = [d["name"] for d in got["docs"] + got.get("docs_to_fetch", [])]
    assert "producao.md" in names and len(names) == len(set(names))
    assert skill_docs(book, "bomdia")["producao.md"] == "# Produção\n\nMódulos da Acme.\n"
    assert book.get("bomdia", doc="producao")["text"] == "# Produção\n\nMódulos da Acme.\n"
    # one edition, served for any lang; the anchor title follows the request
    en = book.get("morning", lang="en")
    assert [s["after_title"] for s in en["company_sections"]] == ["top of the brief", "Your queue", "Project news"]
    # a section is not a skill of its own
    listed = book.list(admin=True)
    assert _names(listed, "company") == set() and "company_skill_warnings" not in listed
    assert next(s for s in listed["skills"] if s["name"] == "bomdia")["company_sections"] == [
        "avisos", "radar", "Em produção"]
    with pytest.raises(IhoError):
        book.get("em-producao")
    # other rituals do not get sections
    assert "company_sections" not in book.get("sweep")
    assert book.get("fechar-pacote")["company_sections"] == []
    # the prompt carries them, in order, between the steps and the docs
    prompt = book.prompt("bomdia")
    # (which docs come whole depends on their sizes: the first whole one marks where the docs start)
    first_doc = "# " + book.get("bomdia")["docs"][0]["name"]
    assert prompt.index("# company_sections") < prompt.index("## avisos (avisos)") < prompt.index(
        "## Em produção (em-producao)") < prompt.index(first_doc)
    assert "depois de: Novidades · dias: mon, tue, wed, thu, fri · para: all · tools: " \
           "example_list_deploys" in prompt


def test_order_places_sections_after_the_same_anchor(book):
    _write(book, {"skills/avisos/SKILL.md": _section("avisos", extra="after: posso\norder: 30\n"),
                  "skills/radar/SKILL.md": _section("radar", extra="after: posso\norder: 20\n"),
                  "skills/uso-do-time/SKILL.md": _section("uso-do-time", extra="after: posso\norder: 10\n"),
                  "skills/b-sem-ordem/SKILL.md": _section("b-sem-ordem", extra="after: posso\n"),
                  "skills/a-sem-ordem/SKILL.md": _section("a-sem-ordem", extra="after: posso\n"),
                  "skills/ordem-ruim/SKILL.md": _section("ordem-ruim", extra="order: primeiro\n")})
    got = book.get("bomdia", admin=True)
    assert [s["name"] for s in got["company_sections"]] == [
        "uso-do-time", "radar", "avisos", "a-sem-ordem", "b-sem-ordem"]
    assert [(w["path"], w["code"]) for w in got["company_skill_warnings"]] == [
        ("skills/ordem-ruim/SKILL.md", "invalid_section")]


def test_bomdia_without_sections_says_so(book):
    assert book.get("bomdia")["company_sections"] == []
    assert "# company_sections" not in book.prompt("bomdia")


def test_company_sections_follow_the_head(book):
    _write(book, {"skills/em-producao/SKILL.md": _section("em-producao")})
    assert [s["name"] for s in book.get("bomdia")["company_sections"]] == ["em-producao"]
    _write(book, {"skills/em-producao/SKILL.md": None})
    assert book.get("bomdia")["company_sections"] == []


def test_invalid_sections_stay_out_with_a_warning_and_the_rest_runs(book):
    files = {
        "skills/ok/SKILL.md": _section("ok"),
        "skills/sweep-extra/SKILL.md": _section("sweep-extra", ritual="sweep"),
        "skills/sem-ritual/SKILL.md": _section("sem-ritual", ritual="nao-existe"),
        "skills/dia-ruim/SKILL.md": _section("dia-ruim", extra="days: feriado\n"),
        "skills/lugar-ruim/SKILL.md": _section("lugar-ruim", extra="after: rodape\n"),
        "skills/quem-ruim/SKILL.md": _section("quem-ruim", extra="for: diretoria\n"),
        "skills/tool-ruim/SKILL.md": _section("tool-ruim", extra="tools: rm -rf\n"),
        "skills/sem-coletar/SKILL.md": _section("sem-coletar", body="## Apresentar\nnada.\n"),
        "skills/relatorio/SKILL.md": _skill("relatorio"),
        "skills/repete/SKILL.md": _section("relatorio"),
        "skills/bomdia2/SKILL.md": _section("bomdia2", extra="aliases: abrir-pacote\n"),
    }
    _write(book, files)
    got = book.get("bomdia", admin=True)
    assert [s["name"] for s in got["company_sections"]] == ["ok"]
    codes = {w["path"]: w["code"] for w in got["company_skill_warnings"]}
    assert codes == {
        "skills/sweep-extra/SKILL.md": "unsupported_ritual",
        "skills/sem-ritual/SKILL.md": "unsupported_ritual",
        "skills/dia-ruim/SKILL.md": "invalid_section",
        "skills/lugar-ruim/SKILL.md": "invalid_section",
        "skills/quem-ruim/SKILL.md": "invalid_section",
        "skills/tool-ruim/SKILL.md": "invalid_section",
        "skills/sem-coletar/SKILL.md": "invalid_section",
        "skills/repete/SKILL.md": "name_conflict",
        "skills/bomdia2/SKILL.md": "name_conflict",
    }
    assert "Coletar" in next(w["message"] for w in got["company_skill_warnings"]
                             if w["path"] == "skills/sem-coletar/SKILL.md")
    assert codes == {w["path"]: w["code"] for w in book.list(admin=True)["company_skill_warnings"]}
    # only admins see warnings, in os_get_skill as in os_list_skills
    assert "company_skill_warnings" not in book.get("bomdia")
    assert book.get("relatorio")["source"] == "company"


def test_a_ritual_takes_at_most_eight_sections(book):
    from iho.skillbook import MAX_SECTIONS
    _write(book, {f"skills/s{i:02d}/SKILL.md": _section(f"s{i:02d}") for i in range(MAX_SECTIONS + 2)})
    got = book.get("bomdia", admin=True)
    assert len(got["company_sections"]) == MAX_SECTIONS
    assert [w["code"] for w in got["company_skill_warnings"]] == ["too_many_sections"] * 2


def test_mcp_get_skill_serves_sections_and_warns_only_admins(tmp_path):
    settings = _settings(tmp_path, admin_emails="ana@example.com")
    book = SkillBook(settings)
    _write(book, {"skills/em-producao/SKILL.md": _section("em-producao"),
                  "skills/quebrada/SKILL.md": _section("quebrada", extra="days: nunca\n")})
    with TestClient(create_application(settings)) as client:
        def get(token=TOKEN):
            result = client.post("/mcp", headers={"Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "os_get_skill", "arguments": {"name": "abrir-pacote"}}}).json()["result"]
            assert not result.get("isError"), result
            return json.loads(result["content"][0]["text"])

        got = get()
        assert [s["name"] for s in got["company_sections"]] == ["em-producao"]
        assert [w["code"] for w in got["company_skill_warnings"]] == ["invalid_section"]
        text = client.post("/mcp", headers={"Authorization": f"Bearer {TOKEN}",
            "Accept": "application/json, text/event-stream"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "prompts/get", "params": {"name": "bomdia"}}).json()[
            "result"]["messages"][0]["content"]["text"]
        assert "## em-producao (em-producao)" in text


def test_mcp_get_skill_hides_section_warnings_from_members(tmp_path):
    settings = _settings(tmp_path, admin_emails="someone-else@example.com")
    book = SkillBook(settings)
    _write(book, {"skills/quebrada/SKILL.md": _section("quebrada", extra="days: nunca\n")})
    with TestClient(create_application(settings)) as client:
        result = client.post("/mcp", headers={"Authorization": f"Bearer {TOKEN}",
            "Accept": "application/json, text/event-stream"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "os_get_skill", "arguments": {"name": "bomdia"}}}).json()["result"]
        got = json.loads(result["content"][0]["text"])
        assert got["company_sections"] == [] and "company_skill_warnings" not in got


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_bomdia_shows_company_brain_news_from_the_seen_marker(book, lang):
    text = book.get("bomdia", lang=lang)["text"]
    assert 'brain_changes(brain="company", since=<sha7>)' in text
    assert "visto: company <sha7>" in text
    assert text.count("visto: company <sha7>") == 2  # read in Collect, written in the log line


# Sections of an InHouseCloud app (app) and the cap checked before writing ------------------------
# App sections are served only where the connector serves app tools (IHO_APPS_IN_CONNECTOR).

@pytest.fixture
def apps_book(tmp_path):
    return SkillBook(_settings(tmp_path, apps_in_connector=True))


def _app_section(name, app="compras", tools=None, extra=""):
    tools = tools if tools is not None else f"{app}__list_my_pending_approvals"
    return _section(name, extra=f"app: {app}\nfor: todos\nafter: fila\ntools: {tools}\n{extra}",
                    body=f"## Collect\n{tools}(approver=<the person's email>).\n\n## Present\nUp to 5.\n")


def test_an_app_section_names_its_app_and_calls_only_its_tools(apps_book):
    book = apps_book
    _write(book, {
        "skills/compras/SKILL.md": _app_section("compras", tools="compras__list_my_pending_approvals, "
                                                                 "compras__get_request"),
        "skills/sem-tool/SKILL.md": _app_section("sem-tool", app="juridico", tools=""),
        "skills/tool-alheia/SKILL.md": _app_section("tool-alheia", app="juridico", tools="compras__get_request"),
        "skills/slug-ruim/SKILL.md": _app_section("slug-ruim", app="Compras!", tools="Compras!__x"),
        "skills/em-producao/SKILL.md": _section("em-producao"),
    })
    got = book.get("bomdia", admin=True)
    compras, producao = got["company_sections"]
    assert compras["app"] == "compras" and compras["after"] == "fila"
    assert compras["tools"] == ["compras__list_my_pending_approvals", "compras__get_request"]
    assert "app" not in producao
    assert {w["path"]: w["code"] for w in got["company_skill_warnings"]} == {
        "skills/sem-tool/SKILL.md": "invalid_section", "skills/tool-alheia/SKILL.md": "invalid_section",
        "skills/slug-ruim/SKILL.md": "invalid_section"}
    assert "app: compras" in book.prompt("bomdia")


def test_a_change_is_checked_against_the_cap_before_it_is_written(apps_book):
    book = apps_book
    from iho.skillbook import MAX_SECTIONS
    full = {f"skills/s{i:02d}/SKILL.md": _section(f"s{i:02d}") for i in range(MAX_SECTIONS)}
    _write(book, full)
    ninth = book.check_company_change({"skills/z-compras/SKILL.md": _app_section("compras")})
    assert [w["path"] for w in ninth["refused"]] == ["skills/z-compras/SKILL.md"]
    assert [x["path"] for x in ninth["sections"]] == sorted(full)
    # a new folder that sorts first would push an existing section out: refused as well
    first = book.check_company_change({"skills/a-compras/SKILL.md": _app_section("compras")})
    assert [w["path"] for w in first["refused"]] == ["skills/s07/SKILL.md"]
    # replacing one, editing one, or writing something else is fine
    swap = book.check_company_change({"skills/s00/SKILL.md": None,
                                      "skills/compras/SKILL.md": _app_section("compras")})
    assert swap["refused"] == [] and swap["warnings"] == []
    assert book.check_company_change({"skills/s03/SKILL.md": _section("s03", extra="order: 10\n")})["refused"] == []
    assert book.check_company_change({"wiki/x.md": b"x"}) == {"refused": [], "warnings": [], "sections": []}
    # the warnings of what the change writes come back, the others' do not
    bad = book.check_company_change({"skills/s00/SKILL.md": _section("s00", extra="days: nunca\n")})
    assert [(w["path"], w["code"]) for w in bad["warnings"]] == [("skills/s00/SKILL.md", "invalid_section")]
    # an already capped company (sections written before the check) can still edit what is there
    _write(book, {"skills/s99/SKILL.md": _section("s99")})
    assert book.check_company_change({"skills/s01/SKILL.md": _section("s01", extra="order: 5\n")})["refused"] == []


def test_mcp_brain_push_refuses_a_ninth_section_and_names_the_others(tmp_path):
    from iho.skillbook import MAX_SECTIONS
    settings = _settings(tmp_path, admin_emails="ana@example.com", apps_in_connector=True)
    book = SkillBook(settings)
    _write(book, {f"skills/s{i:02d}/SKILL.md": _section(f"s{i:02d}", extra=f"title: Seção {i}\n")
                  for i in range(MAX_SECTIONS)})
    with TestClient(create_application(settings)) as client:
        def call(tool, **args):
            result = client.post("/mcp", headers={"Authorization": f"Bearer {TOKEN}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": tool, "arguments": args}}).json()["result"]
            text = result["content"][0]["text"]
            return {"error": text} if result.get("isError") else json.loads(text)

        head = call("brain_status", brain="company")["head"]
        refused = call("brain_push", brain="company", message="secao: compras", base_head=head, files=[
            {"path": "skills/compras/SKILL.md", "content": _app_section("compras").decode()}])
        assert "too_many_sections" in refused["error"] and "Seção 0 (skills/s00/SKILL.md)" in refused["error"]
        assert "skills/compras/SKILL.md" in refused["error"]
        assert call("brain_status", brain="company")["head"] == head  # nothing was written
        saved = call("brain_push", brain="company", message="secao: compras", base_head=head, files=[
            {"path": "skills/s00/SKILL.md", "delete": True},
            {"path": "skills/compras/SKILL.md", "content": _app_section("compras").decode()}])
        assert "error" not in saved and "company_skill_warnings" not in saved
        sections = call("os_get_skill", name="bomdia")["company_sections"]
        assert [s["name"] for s in sections][0] == "compras" and sections[0]["app"] == "compras"
        # saved but left out for another reason: the result says so
        warned = call("brain_push", brain="company", message="secao: compras", files=[
            {"path": "skills/compras/SKILL.md", "content": _app_section("compras", tools="outro__x").decode()}])
        assert [w["code"] for w in warned["company_skill_warnings"]] == ["invalid_section"]
        # whoever is not an admin knows whom to ask
        assert call("iho_whoami")["admins"] == ["ana@example.com"]


def test_the_app_section_skill_is_served_only_with_iht_sign_in_and_apps_on_the_connector(tmp_path):
    # InHouseCloud apps reach an instance only through InHouse's managed sign-in (plan: iht), and only
    # where the connector serves their tools (IHO_APPS_IN_CONNECTOR)
    alone = SkillBook(_settings(tmp_path / "alone", apps_in_connector=True))
    assert "secao-de-app" not in [s["name"] for s in alone.list()["skills"]]
    with pytest.raises(IhoError):
        alone.get("secao-de-app")
    managed = Settings(_env_file=None, data_dir=tmp_path / "iht", auth_mode="iht",
                       iht_issuer="https://iht.test", company_name="Acme", company_domain="acme.com")
    assert "secao-de-app" not in SkillBook(managed).skills
    managed = SkillBook(managed.model_copy(update={"apps_in_connector": True}))
    assert "secao-de-app" in [s["name"] for s in managed.list()["skills"]]
    _app_section_in_both_editions(managed)


def _app_section_in_both_editions(book):
    pt, en = book.get("secao-de-app"), book.get("app-section", lang="en")
    assert pt["source"] == en["source"] == "server" and en["name"] == "app-section"
    assert book.get("app-no-pacote")["name"] == "secao-de-app"
    for skill in (pt, en):
        assert "brief_section" in skill["when"] + skill["text"]
        assert "too_many_sections" in skill["text"] and "tracker_create_action" in skill["text"]
        assert {d["name"] for d in skill["docs"] + skill.get("docs_to_fetch", [])} == {
            "company.md", "tracker.md", "brain.md", "armadilhas.md"}


# The other rituals' output and hidden default sections (LAB-241) ---------------------------------

def test_wrap_up_and_week_take_sections_with_their_own_anchors(book):
    _write(book, {
        "skills/revisao-radar/SKILL.md": _section("revisao-radar", ritual="sextou", extra="after: revisao\n"),
        "skills/fim-de-semana/SKILL.md": _section("fim-de-semana", ritual="fechar-a-semana"),
        "skills/plantao/SKILL.md": _section("plantao", ritual="boanoite", extra="after: Para fechar\n"),
        "skills/sem-lugar/SKILL.md": _section("sem-lugar", ritual="sextou", extra="after: hoje\n"),
    })
    week = book.get("sextou", admin=True)
    assert [(s["name"], s["after"]) for s in week["company_sections"]] == [
        ("revisao-radar", "revisao"), ("fim-de-semana", "proxima")]  # default: after Next week
    assert book.get("sextou", lang="en")["company_sections"][0]["after_title"] == "Review of old items"
    wrap = book.get("fechar-pacote")
    assert [(s["name"], s["after"], s["after_title"]) for s in wrap["company_sections"]] == [
        ("plantao", "fechar", "Para fechar")]
    # bomdia's anchors are not the week's
    assert [(w["path"], w["code"]) for w in week["company_skill_warnings"]] == [
        ("skills/sem-lugar/SKILL.md", "invalid_section")]
    assert "company_sections" not in book.get("sweep") and "hidden_sections" not in book.get("sweep")
    assert book.list()["skills"][[s["name"] for s in book.list()["skills"]].index("sextou")]["company_sections"] == [
        "revisao-radar", "fim-de-semana"]


def test_a_company_hides_default_sections_but_never_the_core(book):
    config = {
        "sextou": {"hide": ["agentes", {"section": "Saúde do brain", "for": "area:Operações", "days": "sex"},
                            "log", "rodape", {"section": "sinais", "days": "feriado"}]},
        "boanoite": {"hide": ["sugestoes"]},
        "sweep": {"hide": ["chegou"]},
        "bomdia": {"hide": ["privacidade", "topo"]},
    }
    _write(book, {"skills/rituals.json": json.dumps(config).encode()})
    week = book.get("sextou", admin=True)
    assert week["hidden_sections"] == [
        {"section": "agentes", "title": "Agentes pessoais", "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
         "for": ["all"]},
        {"section": "saude", "title": "Saúde do brain", "days": ["fri"], "for": ["area:Operações"]},
    ]
    assert book.get("fechar-pacote")["hidden_sections"][0]["section"] == "sugestoes"
    assert book.get("bomdia")["hidden_sections"] == []
    codes = sorted((w["code"], w["message"].split(":")[0]) for w in week["company_skill_warnings"])
    assert codes == [("core_section", "bomdia"), ("core_section", "sextou"), ("invalid_hide", "sextou"),
                     ("unknown_section", "bomdia"), ("unknown_section", "sextou"), ("unsupported_ritual", "'sweep'")]
    assert all(w["path"] == "skills/rituals.json" for w in week["company_skill_warnings"])
    assert "company_skill_warnings" not in book.get("sextou")
    # the prompt says what is hidden, after the company's sections
    prompt = book.prompt("sextou", lang="en")
    assert "# hidden_sections" in prompt and "- saude (Brain health) · days: fri · for: area:Operações" in prompt
    # a broken file warns and hides nothing
    _write(book, {"skills/rituals.json": b"{not json"})
    week = book.get("sextou", admin=True)
    assert week["hidden_sections"] == [] and week["company_skill_warnings"][0]["code"] == "invalid_rituals"


def test_check_company_change_reports_hide_warnings(book):
    result = book.check_company_change({"skills/rituals.json": json.dumps({"sextou": {"hide": ["digest"]}}).encode()})
    assert result["refused"] == [] and [w["code"] for w in result["warnings"]] == ["core_section"]


def test_a_company_can_hide_the_first_week_feedback_of_the_brief(book):
    # "Ajustar o pacote" is a default section of the bomdia: it can be hidden by id or by title
    _write(book, {"skills/rituals.json": json.dumps({"bomdia": {"hide": ["Adjust the brief"]}}).encode()})
    hidden = book.get("bomdia", admin=True)["hidden_sections"]
    assert [(h["section"], h["title"]) for h in hidden] == [("ajustar", "Ajustar o pacote")]
