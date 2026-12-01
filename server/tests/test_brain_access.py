"""Brain authorization through the real MCP/HTTP app, entirely in process (no sockets)."""
from __future__ import annotations

import io
import json
import logging
import sqlite3
import tarfile

import pytest
from mcp.server.auth.provider import AccessToken, TokenVerifier
from starlette.testclient import TestClient

from iho.actor import Actor
from iho.brains import Brains
from iho.config import Settings
from iho.errors import IhoError
from iho.gitstore import GitStore
from iho.links import LinkStore
from iho.server import create_application

ADMIN = "admin@example.com"
OWNER = "owner@example.com"
OTHER = "other@example.com"
REMOVED = "removed@example.com"
SHARED = "shared/finance"  # a brain from before LAB-265: kept on disk, readable by no one
PRIVATE = f"people/{OWNER}"
ROLES = {"owner": OWNER, "other": OTHER, "admin": ADMIN, "removed": REMOVED}
HEADERS = {"Accept": "application/json, text/event-stream"}


class People(TokenVerifier):
    async def verify_token(self, token):
        email = ROLES.get(token)
        return AccessToken(token=token, subject=email, client_id="test", scopes=[]) if email else None


class API:
    def __init__(self, client):
        self.client = client

    def raw(self, role, tool, **args):
        return self.client.post("/mcp", headers={**HEADERS, "Authorization": f"Bearer {role}"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})

    def call(self, role, tool, **args):
        r = self.raw(role, tool, **args)
        assert r.status_code == 200, r.text
        result = r.json()["result"]
        if result.get("isError"):
            return {"error": result["content"][0]["text"].split(f"Error executing tool {tool}: ")[-1]}
        return json.loads(result["content"][0]["text"])


@pytest.fixture
def access_app(tmp_path):
    settings = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                        dev_user=ADMIN, admin_emails=ADMIN, allowed_domains="example.com")
    app = create_application(settings, token_verifier=People())
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    with TestClient(app) as client:
        api = API(client)
        for role in ROLES:
            assert "error" not in api.call(role, "brain_bootstrap")
        api.call("owner", "brain_push", message="private page", files=[
            {"path": "wiki/secret-title.md", "content": "PRIVATE-COMPENSATION"}])
        assert "error" not in api.call("admin", "brain_bootstrap", brain="company")
        assert "error" not in api.call("admin", "brain_push", brain="company", message="shared page", files=[
            {"path": "wiki/shared-title.md", "content": "SHARED-COMPENSATION"}])
        legacy(brains.git, settings.db_path)
        api.call("admin", "person_deactivate", email=REMOVED)
        yield api, brains, settings


def legacy(git: GitStore, db_path) -> None:
    """What LAB-72 left on a machine: a shared brain, a group and grants that grant nothing now."""
    git.create(SHARED)
    git.commit(SHARED, items=[("wiki/shared-title.md", b"SHARED-COMPENSATION")], message="shared page",
               author_name="admin", author_email=ADMIN)
    with sqlite3.connect(db_path) as db:
        db.executescript(f"""
            CREATE TABLE IF NOT EXISTS brain_grants (repo TEXT NOT NULL, kind TEXT NOT NULL, subject TEXT NOT NULL,
                access TEXT NOT NULL DEFAULT 'read', PRIMARY KEY (repo, kind, subject));
            CREATE TABLE IF NOT EXISTS brain_group_members (name TEXT NOT NULL, email TEXT NOT NULL,
                PRIMARY KEY (name, email));
            INSERT INTO brain_grants VALUES ('{SHARED}', 'person', '{OWNER}', 'read'),
                ('{SHARED}', 'person', '{OTHER}', 'write'), ('{SHARED}', 'company', '*', 'read'),
                ('{SHARED}', 'group', 'finance', 'read'), ('company', 'group', 'writers', 'write');
            INSERT INTO brain_group_members VALUES ('finance', '{OTHER}'), ('writers', '{OTHER}');
        """)


READS = [
    ("brain_status", {}),
    ("brain_list", {}),
    ("brain_list", {"depth": 1}),
    ("brain_read", {"path": "wiki/secret-title.md"}),
    ("brain_search", {"query": "COMPENSATION"}),
    ("brain_search", {"query": "COMPENSATION", "files_only": True}),
    ("brain_search", {"query": "COMPENSATION", "include_superseded": True}),
    ("brain_pull", {}),
    ("brain_download_link", {}),
]


@pytest.mark.parametrize("role", ROLES)
def test_personal_brain_owner_only_on_every_read(access_app, role):
    api, _, _ = access_app
    for tool, args in READS:
        if role == "removed":
            assert api.raw(role, tool, brain=PRIVATE, **args).status_code == 401
            continue
        result = api.call(role, tool, brain=PRIVATE, **args)
        if role == "owner":
            assert "error" not in result
            if tool == "brain_download_link":
                assert api.client.get(result["url"]).status_code == 200
        else:
            assert result == {"error": "brain_unavailable: Brain unavailable."}


@pytest.mark.parametrize("role", ROLES)
def test_company_read_by_every_member_and_legacy_shared_by_no_one(access_app, role):
    api, brains, settings = access_app
    for tool, args in READS:
        args = {**args, **({"path": "wiki/shared-title.md"} if tool == "brain_read" else {})}
        for brain in ("company", SHARED):
            if role == "removed":
                assert api.raw(role, tool, brain=brain, **args).status_code == 401
                continue
            result = api.call(role, tool, brain=brain, **args)
            if brain == SHARED:
                # old read, write, company and group grants on it grant nothing, admins included
                assert result == {"error": "brain_unavailable: Brain unavailable."}
            elif brain == "company" and tool in ("brain_download_link", "brain_pull") and role != "admin":
                assert result["error"].startswith("admin_only")  # the company brain whole: admins only
            else:
                assert "error" not in result
                if tool == "brain_download_link":
                    response = api.client.get(result["url"])
                    assert response.status_code == 200
                    assert response.headers["cache-control"] == "no-store"
                    with tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz") as archive:
                        assert b"SHARED-COMPENSATION" in archive.extractfile("second-brain/wiki/shared-title.md").read()
    if role != "removed":
        assert SHARED not in api.call(role, "brain_catalog")["brains"]
        assert _push(api, role, SHARED, "wiki/x.md")["error"].startswith(
            "brain_unavailable" if role == "admin" else "admin_only")
    # a fresh access store reading the same rows does not either
    fresh = Brains(settings, brains.git, brains.links)
    assert not fresh.access.can_read(Actor(ROLES[role], "t"), SHARED, f"people/{ROLES[role]}")
    assert not fresh.access.can_write(Actor(ROLES[role], "t"), SHARED)


def test_search_and_catalog_never_reveal_unreadable_content(access_app):
    api, _, _ = access_app
    for files_only in (False, True):
        for query in ("COMPENSATION", "no match", ".*"):
            results = [api.call("other", "brain_search", brain=brain, query=query,
                                regex=True, files_only=files_only, context=5)
                       for brain in (PRIVATE, SHARED, "shared/does-not-exist", "../people/owner@example.com")]
            assert all(r == {"error": "brain_unavailable: Brain unavailable."} for r in results)
    assert api.call("other", "brain_catalog")["brains"] == ["company", f"people/{OTHER}"]
    assert api.call("admin", "brain_catalog")["brains"] == ["company", f"people/{ADMIN}"]
    assert api.call("other", "brain_search", query="PRIVATE-COMPENSATION")["files_matched"] == 0


@pytest.mark.parametrize("files_only", [False, True])
def test_search_supersession_through_mcp_and_snapshot_refresh(access_app, files_only):
    api, _, _ = access_app
    old, new = "wiki/topics/v1.md", "wiki/processes/v2.md"
    assert "error" not in api.call("owner", "brain_push", message="old version", files=[
        {"path": old, "content": "ReleaseNeedle\n"}])
    options = dict(query="ReleaseNeedle", prefix="wiki/topics/", files_only=files_only)
    assert api.call("owner", "brain_search", **options)["files_matched"] == 1
    # Successor is outside the prefix and does not match the query. Refresh the warm snapshot.
    assert "error" not in api.call("owner", "brain_push", message="replacement", files=[
        {"path": new, "content": f'---\nsupersedes: "[[{old}]]"\n---\nCurrent process\n'}])
    current = api.call("owner", "brain_search", **options)
    assert current["files_matched"] == current["total_matches"] == 0
    assert current["truncated"] is False
    history = api.call("owner", "brain_search", include_superseded=True, **options)
    hits = history["files" if files_only else "matches"]
    assert history["files_matched"] == history["total_matches"] == 1
    assert hits[0]["path"] == old and hits[0]["superseded"] is True
    # Supersession affects search, not reading or listing history.
    assert api.call("owner", "brain_read", path=old)["content"] == "ReleaseNeedle\n"
    assert old in {e["path"] for e in api.call("owner", "brain_list")["entries"]}
    # Metadata in another repo cannot hide an unrelated local page with the same path.
    api.call("admin", "brain_push", brain="company", message="independent page", files=[
        {"path": old, "content": "ReleaseNeedle\n"}])
    assert api.call("owner", "brain_search", brain="company", **options)["files_matched"] == 1


def test_company_write_grants_are_additive_and_audited(access_app, caplog):
    api, _, settings = access_app
    caplog.set_level(logging.INFO, logger="iho.audit")
    assert _push(api, "other", "company", "wiki/a.md")["error"].startswith("admin_only")  # a group grant: nothing
    assert api.call("admin", "brain_grant", kind="person", subject=OTHER)["changed"]
    assert api.call("admin", "brain_grant", kind="company", subject="*")["changed"]
    assert api.call("admin", "brain_grants")["writers"] == [{"kind": "company", "subject": "*"},
                                                            {"kind": "person", "subject": OTHER}]
    link = api.call("other", "brain_upload_link", brain="company", message="later")
    assert api.call("admin", "brain_revoke", kind="person", subject=OTHER)["changed"]
    assert _push(api, "other", "company", "wiki/a.md")["committed"]  # company/* still applies
    # Grants are durable, shared by fresh store instances.
    fresh = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    assert fresh.access.can_write(Actor(OWNER, "t"), "company")
    assert api.call("admin", "brain_revoke", brain="company", kind="company", subject="*")["changed"]
    assert api.client.post(link["url"], files={"file": ("wiki/late.md", b"late")}).status_code == 403
    assert _push(api, "other", "company", "wiki/b.md")["error"].startswith("admin_only")
    assert sum("tool=brain_grant_change " in r.message for r in caplog.records) == 4
    assert api.call("admin", "brain_grants")["writers"] == []
    for tool, args in [
        ("brain_grant", {"kind": "person", "subject": OTHER}),
        ("brain_revoke", {"kind": "person", "subject": OWNER}),
        ("brain_grants", {}),
        ("brain_bootstrap", {"brain": "shared/new"}),
        ("brain_push", {"brain": "company", "message": "try write", "files": [{"path": "x", "content": "x"}]}),
    ]:
        assert api.call("other", tool, **args)["error"].startswith("admin_only")
    # groups are gone, and grants never reach anything but writing the company brain
    assert "brain_group_member" not in {t["name"] for t in api.client.post("/mcp", headers={
        **HEADERS, "Authorization": "Bearer admin"}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    ).json()["result"]["tools"]}
    for brain in (PRIVATE, SHARED):
        assert "error" in api.call("admin", "brain_grant", brain=brain, kind="person", subject=ADMIN)
    assert "error" in api.call("admin", "brain_bootstrap", brain="shared/new")
    assert not GitStore(settings.repos_dir).exists("shared/new")


def test_only_admins_download_the_whole_company_brain(access_app):
    api, _, _ = access_app
    api.call("admin", "brain_bootstrap", brain="company")
    api.call("owner", "brain_bootstrap")
    # everyone reads the company brain's pages, but only an admin gets it whole
    assert "error" not in api.call("owner", "brain_list", brain="company")
    assert api.call("owner", "brain_download_link", brain="company")["error"].startswith("admin_only")
    link = api.call("admin", "brain_download_link", brain="company")
    assert api.client.get(link["url"]).status_code == 200
    # and anyone downloads their own
    own = api.call("owner", "brain_download_link")
    assert api.client.get(own["url"]).status_code == 200
    # brain_pull follows: one file by its exact path, never a folder or the whole brain
    for prefix in (None, "", "wiki/", "wiki/ind", "wiki/nope.md"):
        assert api.call("owner", "brain_pull", brain="company", prefix=prefix)["error"].startswith("admin_only")
    one = api.call("owner", "brain_pull", brain="company", prefix="wiki/index.md")
    assert [f["path"] for f in one["files"]] == ["wiki/index.md"] and one["next_cursor"] is None
    assert len(api.call("admin", "brain_pull", brain="company")["files"]) > 1
    assert len(api.call("owner", "brain_pull")["files"]) > 1


def test_offboarding_checked_on_links_and_direct_calls_even_without_link_cleanup(access_app):
    api, brains, _ = access_app
    links = [api.call("owner", "brain_download_link", brain=PRIVATE)]
    upload = api.call("owner", "brain_upload_link", message="late upload")
    # Simulate the durable first step of offboarding, before link/token cleanup.
    brains.access.deactivations.add(OWNER, ADMIN, "left")
    for link in links:
        assert api.client.get(link["url"]).status_code == 403
    assert api.client.post(upload["url"], files={"file": ("wiki/late.md", b"late")}).status_code == 403
    owner = Actor(OWNER, "t")
    for fn in (lambda: brains.catalog(owner), lambda: brains.status(owner),
               lambda: brains.list(owner, None, None), lambda: brains.pull(owner, None, None)):
        with pytest.raises(IhoError):
            fn()
    assert api.raw("owner", "brain_catalog").status_code == 401


def test_agent_gets_collaborator_grants_never_owners_or_admins(access_app):
    api, _, _ = access_app
    reg = api.call("admin", "agent_register", agent_id="helper", name="Helper", owner_email=OWNER)
    token = api.client.get(reg["token_link"]).text.strip()
    assert "error" not in api.call(token, "brain_bootstrap")
    assert "error" not in api.call(token, "brain_list", brain="company")
    for brain in (PRIVATE, SHARED):
        assert "error" in api.call(token, "brain_list", brain=brain)
    for kind, subject in (("person", "helper@agents.iho"), ("company", "*")):
        assert "error" not in api.call("admin", "brain_grant", kind=kind, subject=subject)
        assert _push(api, token, "company", "wiki/x.md")["error"].startswith("admin_only")  # agents never write
    assert "error" in api.call(token, "brain_grant", kind="person", subject="helper@agents.iho")
    # Retain agent oversight without substituting the caller's identity.
    assert "error" not in api.call("owner", "brain_list", agent="helper")
    assert "error" not in api.call("admin", "brain_list", brain="agents/helper")
    assert "error" in api.call("other", "brain_list", brain="agents/helper")
    own_link = api.call(token, "brain_download_link")
    api.call("admin", "agent_pause", agent_id="helper")
    assert api.client.get(own_link["url"]).status_code == 403


def test_grants_are_only_company_writes_and_respect_member_admission(access_app):
    api, brains, _ = access_app
    admin, outsider = Actor(ADMIN, "t"), Actor("outside@elsewhere.org", "t")
    brains.access.change_grant(admin, "company", "person", outsider.email, revoke=False)
    assert not brains.access.can_write(outsider, "company")
    assert not brains.access.can_read(outsider, "company", "people/outside@elsewhere.org")
    assert api.call("owner", "brain_bootstrap", brain="company")["error"].startswith("admin_only")
    for brain in (PRIVATE, SHARED, "agents/helper", "shared/../company", "/tmp/brain"):
        with pytest.raises(IhoError) as refused:
            brains.access.change_grant(admin, brain, "person", OWNER, revoke=False, access="write")
        assert refused.value.code == "invalid_brain"
    for kind, subject in (("role", "admin"), ("company", OWNER), ("group", "finance"), ("person", "bad\nemail")):
        with pytest.raises(IhoError) as refused:
            brains.access.change_grant(admin, "company", kind, subject, revoke=False)
        assert refused.value.code == "invalid_grant"
    with pytest.raises(IhoError) as refused:
        brains.access.change_grant(admin, "company", "person", OWNER, revoke=False, access="read")
    assert refused.value.code == "invalid_access"


def test_git_transport_is_not_exposed(access_app):
    api, _, _ = access_app
    # git pull is brain_pull; there is no unauthenticated smart/dumb Git route.
    for path in (f"/repos/{PRIVATE}.git/HEAD", f"/{PRIVATE}.git/info/refs?service=git-upload-pack"):
        assert api.client.get(path).status_code == 404


# ---------------------------------------------------------------- write grants (LAB-151)
def _push(api, role, brain, path, content="promoted", **extra):
    return api.call(role, "brain_push", brain=brain, message="promote page",
                    files=[{"path": path, "content": content}], **extra)


def test_leftover_grants_are_listed_inactive_and_revocable(access_app):
    api, _, _ = access_app
    listed = api.call("admin", "brain_grants")
    assert listed["brain"] == "company" and listed["writers"] == []
    assert {(g["brain"], g["kind"], g["subject"], g["access"]) for g in listed["inactive"]} == {
        (SHARED, "person", OWNER, "read"), (SHARED, "person", OTHER, "write"), (SHARED, "company", "*", "read"),
        (SHARED, "group", "finance", "read"), ("company", "group", "writers", "write")}
    for role in ("owner", "other"):
        for brain in ("company", SHARED):
            assert _push(api, role, brain, "wiki/x.md")["error"].startswith("admin_only")
            assert "error" in api.call(role, "brain_upload_link", brain=brain, message="try it")
    # an admin removes leftovers with brain_revoke; nothing else changes
    for g in listed["inactive"]:
        gone = api.call("admin", "brain_revoke", brain=g["brain"], kind=g["kind"], subject=g["subject"])
        assert gone["changed"] and gone["access"] is None
    assert "inactive" not in api.call("admin", "brain_grants")
    assert "error" in api.call("admin", "brain_grant", kind="person", subject=OWNER, access="admin")
    assert "error" in api.call("admin", "brain_revoke", kind="person", subject=OWNER, access="all")


@pytest.mark.parametrize("kind,subject", [("person", OTHER), ("company", "*")])
def test_write_grant_promotes_into_company_without_admin(access_app, kind, subject):
    api, _, _ = access_app
    granted = api.call("admin", "brain_grant", brain="company", kind=kind, subject=subject, access="write")
    assert granted["changed"] and granted["access"] == "write"
    head = api.call("other", "brain_status", brain="company")["head"]
    pushed = _push(api, "other", "company", "wiki/processes/promoted.md", base_head=head)
    assert pushed["committed"] and pushed["repo"] == "company"
    # base_head conflict behaviour is unchanged for writers
    stale = _push(api, "other", "company", "wiki/processes/promoted.md", "again", base_head=head)
    assert not stale.get("committed") and "wiki/processes/promoted.md" in json.dumps(stale)
    # upload link with brain: the file lands in company, authored by the writer
    link = api.call("other", "brain_upload_link", brain="company", message="promote by link")
    assert link["repo"] == "company"
    up = api.client.post(link["url"], files={"file": ("wiki/processes/by-link.md", b"from disk")})
    assert up.status_code == 200 and up.json()["repo"] == "company"
    read = api.call("owner", "brain_read", brain="company", path="wiki/processes/by-link.md")
    assert "from disk" in json.dumps(read)
    changes = api.call("other", "brain_changes", brain="company", since=head)
    assert [c["author"] for c in changes["commits"]] == [OTHER, OTHER]
    assert {f["path"] for f in changes["files"]} == {"wiki/processes/promoted.md", "wiki/processes/by-link.md"}
    # A company write grant never authorizes Compass writes, by push, link or os_set_compass.
    assert _push(api, "other", "company", "wiki/compass.md")["error"].startswith("admin_only")
    link = api.call("other", "brain_upload_link", brain="company", message="compass by link")
    up = api.client.post(link["url"], files={"file": ("wiki/compass.md", b"mine now")})
    assert up.status_code == 403 and up.json()["error"]["code"] == "admin_only"
    head = api.call("other", "brain_status", brain="company")["head"]
    assert api.call("other", "os_set_compass", text="mine", base_head=head)["error"].startswith("admin_only")
    # nor the org chart: confirmed managers and c_level in it decide who sees whom in the tracker
    assert _push(api, "other", "company", "wiki/org.md")["error"].startswith("admin_only")
    up = api.client.post(api.call("other", "brain_upload_link", brain="company", message="org")["url"],
                         files={"file": ("wiki/org.md", b"| email | manager_email | c_level |")})
    assert up.status_code == 403 and up.json()["error"]["code"] == "admin_only"
    # so do the company's skills: everyone's agent runs them, so only an admin writes skills/
    skill = "---\nname: relatorio\ndescription: d\nwhen: w\n---\n\n# /relatorio\n"
    for path in ("skills/relatorio/SKILL.md", "skills/dados.md"):
        assert _push(api, "other", "company", path, skill)["error"].startswith("admin_only")
    link = api.call("other", "brain_upload_link", brain="company", message="skill by link")
    up = api.client.post(link["url"], files={"file": ("skills/relatorio/SKILL.md", skill.encode())})
    assert up.status_code == 403 and up.json()["error"]["code"] == "admin_only"
    assert _push(api, "admin", "company", "skills/relatorio/SKILL.md", skill)["committed"]
    assert _push(api, "admin", "company", "skills/bomdia/SKILL.md", skill.replace("relatorio", "bomdia"))["committed"]
    seen = api.call("other", "os_list_skills")
    assert "relatorio" in {s["name"] for s in seen["skills"] if s["source"] == "company"}
    assert "company_skill_warnings" not in seen
    warned = api.call("admin", "os_list_skills")["company_skill_warnings"]
    assert [(w["path"], w["code"]) for w in warned] == [("skills/bomdia/SKILL.md", "name_conflict")]
    # still not an admin: no creating brains, no grants, no personal brains
    assert api.call("other", "brain_bootstrap", brain="shared/new-one")["error"].startswith("admin_only")
    assert api.call("other", "brain_grant", brain="company", kind="person",
                    subject=OWNER, access="write")["error"].startswith("admin_only")
    assert _push(api, "other", PRIVATE, "wiki/x.md")["error"].startswith("admin_only")


def test_compass_permission_requires_an_active_human_admin_or_member(access_app):
    api, brains, _ = access_app
    head = api.call("admin", "os_get_compass")["head"]
    text = ("---\neditors: [other@example.com, removed@example.com, "
            "outsider@outside.test, helper@agents.iho]\n---\n# Compass")
    assert api.call("admin", "os_set_compass", text=text, base_head=head)["committed"]
    # A token's c_level claim grants nothing: C-level comes from wiki/org.md, which only an admin writes.
    for actor in (Actor(OWNER, "test"), Actor(OWNER, "gateway", roles=frozenset({"c_level"}))):
        assert not brains.can_write_compass(actor)
    org = ("| email | name | title | area | manager_email | manager_status | c_level |\n|---|---|---|---|---|---|---|\n"
           + "".join(f"| {e} |  |  |  |  |  | sim |\n"
                     for e in (OWNER, REMOVED, "outsider@outside.test", "helper@agents.iho")))
    assert api.call("admin", "brain_push", brain="company", message="org", files=[
        {"path": "wiki/org.md", "content": org}])["committed"]
    for actor in (Actor(ADMIN, "test"), Actor(OWNER, "test"), Actor(OTHER, "test")):
        assert brains.can_write_compass(actor)
    for actor in (Actor(REMOVED, "gateway", roles=frozenset({"c_level"})),
                  Actor("outsider@outside.test", "gateway", roles=frozenset({"c_level"})),
                  Actor("helper@agents.iho", "agent:helper", roles=frozenset({"c_level"}))):
        assert not brains.can_write_compass(actor)
        with pytest.raises(IhoError) as refused:
            brains.set_compass(actor, "replacement", brains.git.head("company"))
        assert refused.value.status == 403 and refused.value.code == "admin_only"
    brains.access.deactivations.add(ADMIN, by=OWNER, reason=None)
    assert not brains.can_write_compass(Actor(ADMIN, "test"))


def test_company_write_grant_is_idempotent_and_revoke_stops_outstanding_links(access_app):
    api, _, _ = access_app
    assert api.call("admin", "brain_grant", kind="person", subject=OTHER)["changed"]
    again = api.call("admin", "brain_grant", brain="company", kind="person", subject=OTHER, access="write")
    assert again == {"repo": "company", "kind": "person", "subject": OTHER, "revoked": False, "changed": False,
                     "access": "write"}
    link = api.call("other", "brain_upload_link", brain="company", message="late upload")
    gone = api.call("admin", "brain_revoke", kind="person", subject=OTHER, access="write")
    assert gone["changed"] and gone["access"] is None
    assert api.client.post(link["url"], files={"file": ("wiki/late.md", b"late")}).status_code == 403
    assert _push(api, "other", "company", "wiki/w.md")["error"].startswith("admin_only")
    assert "error" not in api.call("other", "brain_read", brain="company", path="wiki/shared-title.md")


def test_write_grant_refuses_agents_deactivated_and_outsiders(access_app):
    api, brains, _ = access_app
    for subject in (REMOVED, "helper@agents.iho"):
        api.call("admin", "brain_grant", brain="company", kind="person", subject=subject, access="write")
    assert api.raw("removed", "brain_push", brain="company", message="no", files=[]).status_code == 401
    assert not brains.access.can_write(Actor("helper@agents.iho", "agent:helper"), "company")
    api.call("admin", "brain_grant", brain="company", kind="person", subject="out@elsewhere.test", access="write")
    assert not brains.access.can_write(Actor("out@elsewhere.test", "t"), "company")
    assert not brains.access.can_write(Actor(OWNER, "t"), PRIVATE)


def test_an_old_database_keeps_its_rows_and_they_grant_nothing(tmp_path):
    db = tmp_path / "iho.db"
    with sqlite3.connect(db) as conn:
        conn.executescript("""
            CREATE TABLE brain_grants (repo TEXT NOT NULL, kind TEXT NOT NULL, subject TEXT NOT NULL,
                                       PRIMARY KEY (repo, kind, subject));
            INSERT INTO brain_grants VALUES ('shared/finance', 'person', 'owner@example.com');
        """)
    settings = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                        dev_user=ADMIN, admin_emails=ADMIN, allowed_domains="example.com")
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    assert brains.access.grants(Actor(ADMIN, "t")) == {"brain": "company", "writers": [], "inactive": [
        {"brain": SHARED, "kind": "person", "subject": OWNER, "access": "read"}]}
    assert not brains.access.can_read(Actor(OWNER, "t"), SHARED, PRIVATE)
    assert not brains.access.can_write(Actor(OWNER, "t"), SHARED)


def _settings(tmp_path):
    return Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                    dev_user=ADMIN, admin_emails=ADMIN, allowed_domains="example.com")


def test_startup_and_doctor_report_leftovers_without_deleting_them(tmp_path, caplog):
    from iho.diagnostics import brain_access_status

    settings = _settings(tmp_path)
    caplog.set_level(logging.WARNING, logger="iho.audit")
    create_application(settings, token_verifier=People())
    assert not [r for r in caplog.records if "brain access" in r.message]
    assert brain_access_status(tmp_path) == {"shared_brains": 0, "group_members": 0, "inactive_grants": 0,
                                             "people_to_regrant": 0}
    git = GitStore(settings.repos_dir)
    legacy(git, settings.db_path)
    with sqlite3.connect(settings.db_path) as db:  # an active grant is not a leftover
        db.execute("INSERT INTO brain_grants VALUES ('company', 'company', '*', 'write')")
    caplog.clear()
    create_application(settings, token_verifier=People())
    [warning] = [r.message for r in caplog.records if "brain access" in r.message]
    assert SHARED in warning and "5 group memberships" not in warning and "2 group memberships" in warning
    assert "writers: other@example.com" in warning and "redone per person" in warning
    assert "company company/* write" not in warning
    # the doctor sees counts only, never names or emails; nothing was deleted
    status = brain_access_status(tmp_path)
    assert status == {"shared_brains": 1, "group_members": 2, "inactive_grants": 5, "people_to_regrant": 1}
    assert OTHER not in json.dumps(status) and "finance" not in json.dumps(status)
    assert git.exists(SHARED)
    with sqlite3.connect(settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM brain_group_members").fetchone() == (2,)
        assert db.execute("SELECT COUNT(*) FROM brain_grants").fetchone() == (6,)


# ---------------------------------------------------------------- brain_changes (LAB-151)
def test_brain_changes_contract(access_app):
    api, _, _ = access_app
    status = api.call("admin", "brain_changes", brain="company")
    assert set(status) == {"repo", "head"} and status["repo"] == "company"
    base = status["head"]
    first = _push(api, "admin", "company", "wiki/a.md", "one")
    _push(api, "admin", "company", "wiki/shared-title.md", "changed")
    api.call("admin", "brain_push", brain="company", message="remove page",
             files=[{"path": "wiki/a.md", "delete": True}, {"path": "wiki/b.md", "content": "two"}])
    changes = api.call("owner", "brain_changes", brain="company", since=base)
    assert set(changes) == {"repo", "head", "commits", "files", "truncated"}
    assert changes["repo"] == "company" and changes["truncated"] is False
    assert [c["message"] for c in changes["commits"]] == ["remove page", "promote page", "promote page"]
    assert all(set(c) == {"sha", "message", "author", "date"} and c["author"] == ADMIN for c in changes["commits"])
    # net change: a.md was added then deleted, so it did not change
    assert changes["files"] == [{"path": "wiki/b.md", "status": "added"},
                                {"path": "wiki/shared-title.md", "status": "modified"}]
    short = api.call("owner", "brain_changes", brain="company", since=first["head"][:10])
    assert len(short["commits"]) == 2
    assert api.call("owner", "brain_changes", brain="company", since=changes["head"])["commits"] == []
    for bad in ("0" * 40, "HEAD~1", "--all", "main", "zz"):
        assert api.call("owner", "brain_changes", brain="company", since=bad)["error"].startswith("unknown_commit")
    # same authorization as brain_read
    assert api.call("other", "brain_changes", brain=SHARED)["error"].startswith("brain_unavailable")
    assert api.call("other", "brain_changes", brain=PRIVATE, since=base)["error"].startswith("brain_unavailable")
    assert api.raw("removed", "brain_changes", brain="company").status_code == 401
    own = api.call("owner", "brain_changes")
    assert own["repo"] == PRIVATE and own["head"]


# ---------------------------------------------------------------- write-grant path rule (LAB-151)
MARKDOWN_RULE = ("processos/**/*.md,decisoes/**/*.md,ritos/**/*.md,projetos/**/*.md,pessoas/**/*.md,"
               "arquitetura/**/*.md,*.md,!CLAUDE.md,!README.md")


@pytest.mark.parametrize("path,ok", [
    ("processos/ok.md", True), ("arquitetura/os.md", True), ("ritos/sub/x.md", True),
    ("glossario.md", True), ("CLAUDE.md", False), ("README.md", False), ("arquitetura/x.svg", False),
    ("wiki/x.md", False), ("raw/slack/x.md", False), ("processosx/a.md", False),
])
def test_write_grant_paths_like_brain_sync(access_app, path, ok):
    api, _, settings = access_app
    settings.write_grant_paths, settings.write_grant_deletes = MARKDOWN_RULE, False
    api.call("admin", "brain_grant", brain="company", kind="person", subject=OTHER, access="write")
    result = _push(api, "other", "company", path)
    assert result.get("committed") is True if ok else result["error"].startswith("forbidden_path")
    # admins are never limited by the rule
    assert "error" not in _push(api, "admin", "company", "wiki/admin-only-place.md")


def test_write_grant_never_deletes_and_rejects_the_whole_upload(access_app):
    api, _, settings = access_app
    settings.write_grant_paths, settings.write_grant_deletes = MARKDOWN_RULE, False
    api.call("admin", "brain_grant", brain="company", kind="person", subject=OTHER, access="write")
    assert _push(api, "other", "company", "decisoes/a.md")["committed"]
    gone = api.call("other", "brain_push", brain="company", message="remove page",
                    files=[{"path": "decisoes/a.md", "delete": True}])
    assert gone["error"].startswith("forbidden_delete")
    head = api.call("other", "brain_status", brain="company")["head"]
    link = api.call("other", "brain_upload_link", brain="company", message="mixed", base_head=head)
    up = api.client.post(link["url"], files=[("file", ("processos/ok.md", b"ok")), ("file", ("wiki/x.md", b"x"))])
    assert up.status_code == 400 and up.json()["error"]["code"] == "forbidden_path"
    link = api.call("other", "brain_upload_link", brain="company", message="delete", base_head=head)
    up = api.client.post(link["url"], data={"delete": "decisoes/a.md"})
    assert up.status_code == 400 and up.json()["error"]["code"] == "forbidden_delete"
    assert api.call("other", "brain_status", brain="company")["head"] == head  # nothing written
    # the writer's own brain is never limited
    own = api.call("other", "brain_push", message="own page", files=[{"path": "wiki/x.md", "delete": True}])
    assert "forbidden" not in json.dumps(own)


def test_write_grant_rule_off_by_default(access_app):
    api, _, settings = access_app
    assert settings.write_grant_paths == "" and settings.write_grant_deletes is True
    api.call("admin", "brain_grant", brain="company", kind="person", subject=OTHER, access="write")
    assert _push(api, "other", "company", "anything/x.svg")["committed"]
    gone = api.call("other", "brain_push", brain="company", message="remove page",
                    files=[{"path": "anything/x.svg", "delete": True}])
    assert gone["committed"]
    assert _push(api, "other", "company", "wiki/compass.md")["error"].startswith("admin_only")


def test_write_grant_glob_syntax():
    s = Settings(_env_file=None, registered_agents=True, dev_token="x" * 24, dev_user=ADMIN, write_grant_paths=" a/**, *.md , !b.md,c/*/d?.txt")
    allowed, excluded = s.write_grant_rules
    match = lambda p: any(r.match(p) for r in allowed) and not any(r.match(p) for r in excluded)
    assert match("a/x/y.bin") and match("top.md") and match("c/z/d1.txt")
    assert not match("b.md") and not match("x/top.md") and not match("c/z/y/d1.txt") and not match("c/z/d12.txt")
