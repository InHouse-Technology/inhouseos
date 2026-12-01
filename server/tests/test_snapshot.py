"""Supersession is evaluated within one authorized snapshot, before search filtering."""
import pytest

from iho.snapshot import search


def find(files, query="needle", **kwargs):
    options = dict(regex=False, case_sensitive=False, context=0, max_results=30,
                   files_only=False, max_line_chars=100)
    options.update(kwargs)
    return search({p: s.encode() for p, s in files.items()}, options.pop("prefix", ""), query, **options)


@pytest.mark.parametrize("metadata,on_new", [
    ("supersedes: wiki/old.md", True),
    ('supersedes: "[[wiki/old]]"', True),
    ("supersedes: [wiki/old.md]", True),
    ("supersedes:\n  - 'wiki/old.md'", True),
    ("superseded_by: wiki/new.md", False),
    ('superseded_by: ["[[wiki/new.md]]"]', False),
    ("superseded_by:\n  - wiki/new.md", False),
])
def test_either_direction_and_supported_path_formats(metadata, on_new):
    page = f"---\ntitle: Version\n{metadata}\n---\nneedle\n"
    files = {"wiki/old.md": "needle\n" if on_new else page,
             "wiki/new.md": page if on_new else "needle\n"}
    result = find(files)
    line = files["wiki/new.md"].splitlines().index("needle") + 1
    assert result == {"total_matches": 1, "files_matched": 1,
                      "matches": [{"path": "wiki/new.md", "line": line, "text": "needle"}],
                      "truncated": False}
    all_hits = find(files, include_superseded=True)
    assert all_hits["total_matches"] == 2
    assert {m["path"] for m in all_hits["matches"] if m.get("superseded")} == {"wiki/old.md"}
    counts = find(files, include_superseded=True, files_only=True)
    assert {m["path"] for m in counts["files"] if m.get("superseded")} == {"wiki/old.md"}


def test_chains_and_multiple_replacements_before_prefix_query_counts_and_limits():
    files = {
        "wiki/old/a.md": "needle\nneedle\n",
        "wiki/old/b.md": "needle\n",
        "wiki/middle.md": "---\nsupersedes: [wiki/old/a.md, wiki/old/b.md]\n---\nneedle\n",
        "wiki/current.md": "---\nsupersedes:\n  - wiki/middle.md\n---\nother words\n",
        "wiki/old/current.md": "needle\n",
    }
    result = find(files, prefix="wiki/old/", max_results=1)
    assert result["total_matches"] == result["files_matched"] == 1
    assert result["truncated"] is False
    assert result["matches"][0]["path"] == "wiki/old/current.md"
    assert find(files, prefix="wiki/old/", files_only=True)["files"] == [
        {"path": "wiki/old/current.md", "matches": 1}]
    assert find(files, include_superseded=True)["total_matches"] == 5


def test_legacy_and_body_notes_have_identical_result_shape_and_line_numbers():
    files = {"wiki/old.md": "needle\nsuperseded_by: wiki/new.md\n",
             "wiki/new.md": "---\ntitle: needle\n---\nneedle\nsupersedes: wiki/old.md\n"}
    result = find(files, context=1)
    assert result["total_matches"] == 3
    assert [m["line"] for m in result["matches"]] == [1, 2, 4]
    assert all("superseded" not in m for m in result["matches"])
    assert result["matches"][0]["after"] == ["superseded_by: wiki/new.md"]
    assert find(files, include_superseded=True, context=1) == result


def test_dangling_self_cycles_and_malformed_metadata_remain_searchable():
    files = {
        "wiki/missing.md": "---\nsuperseded_by: wiki/absent.md\n---\nneedle",
        "wiki/self.md": "---\nsuperseded_by: wiki/self.md\n---\nneedle",
        "wiki/a.md": "---\nsuperseded_by: wiki/b.md\n---\nneedle",
        "wiki/b.md": "---\nsuperseded_by: wiki/a.md\n---\nneedle",
        "wiki/unclosed.md": "---\nsuperseded_by: wiki/self.md\nneedle",
        "wiki/invalid.md": "---\nsuperseded_by: {path: wiki/self.md}\n---\nneedle",
    }
    assert find(files)["files_matched"] == len(files)
    assert find(files, include_superseded=True) == find(files)


def test_crlf_and_regex_case_and_accent_search_still_work():
    files = {"wiki/old.md": "---\r\nsuperseded_by: wiki/new.md\r\n---\r\nDecisão\r\n",
             "wiki/new.md": "Decisão\n"}
    assert find(files, "decis[aã]o", regex=True)["files_matched"] == 1
    assert find(files, "decisao", case_sensitive=True)["files_matched"] == 0
    assert find(files, "Decisão", case_sensitive=True, include_superseded=True)["files_matched"] == 2
