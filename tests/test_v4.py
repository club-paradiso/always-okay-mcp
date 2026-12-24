import json
import re
import subprocess
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

import pytest

from always_okay_mcp import __version__
from always_okay_mcp import server as s
from always_okay_mcp.retrieval import _GROUPS, ALIAS, HEADINGS

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/always-okay/skills/always-okay"


def test_search_regression():
    buckets = defaultdict(list)
    for line in (ROOT / "tests/fixtures/search.tsv").read_text().splitlines():
        if line.startswith("#") or not line:
            continue
        kind, query, gold = line.split("\t")
        if kind == "pair":
            for key in (query, gold):
                assert s.search(key)["results"], key
            continue
        found = [d["id"] for d in s.search(query)["results"]]
        if kind == "noise":
            assert not found, query
            continue
        assert set(gold.split()) <= s._doc_index().keys()
        buckets[kind].append(bool(set(found[:3]) & set(gold.split())))
    assert len(buckets["ko"]) >= 20
    for group, threshold in (("ko", .8), ("en", .75), ("dev", .875), ("mixed", .8)):
        assert sum(buckets[group]) / len(buckets[group]) >= threshold, group


@pytest.mark.parametrize(("query", "expected"), [
    ("브랜드의", "principle:P17"), ("Ｐ０８", "principle:P08"), ("m04", "move:M04"),
    ("  T02  ", "taste:T02"), ("CHECKLIST:MAKING", "checklist:making"),
    ("mhj-ev-00412", "note:MHJ-EV-00412"), ("MHJ-CX-09", "tension:MHJ-CX-09"),
    ("민원실 사진 촬영 금지 A3 안내문", "checklist:limits"),
    ("모바일에서 인쇄할 파일 전송과 스캔 버튼만 보여줘", "principle:P14"),
    ("첫 화면 검색창 배치", "principle:P14"),
])
def test_retrieval(query, expected):
    results = s.search(query)["results"]
    assert results[0]["id"] == expected
    for doc in results:
        assert set(doc) == {"id", "title", "url"}
        assert s.fetch(doc["id"])["title"] == doc["title"]


def test_normalization_and_filters():
    assert s.search("브랜드 브랜드 브랜드") == s.search("brand")
    assert s.search("  ") == s.search("M99") == {"results": []}
    assert s.search_evidence("브랜드") == s.search_evidence("brand")
    notes = s.search_evidence("타이포그래피", domain="타이포그래피", limit=2)
    assert notes["count"] >= 2 and len(notes["notes"]) == 2
    assert all("typography" in n["domains"] for n in notes["notes"])
    assert s.search_evidence(domain="없는분야")["count"] == 0
    assert s.search_evidence("MHJ-EV-00037")["notes"][0]["note_id"] == "MHJ-EV-00037"
    assert len(ALIAS) == sum(len(row.split()) for row in _GROUPS)
    assert set(HEADINGS) <= {d.split(":")[1] for d in s._doc_index()}


def test_aliases_and_modes():
    for ko, en in s._MODE_ALIASES.items():
        assert s.get_mode(ko) == s.get_mode(en)
    assert s.get_mode("  전체 기획 ")["modes"][0]["detail"] == "brief"
    active = {x["id"] for x in s.get_framework()["principles"]}
    for mode in s.get_mode()["modes"]:
        assert set(mode["principles"]) <= active
    assert set(s.get_mode("FULL DIRECTOR")["modes"][0]["principles"]) == active
    assert "error" in s.get_mode("???")
    assert s.get_mode("copy/editor") == s.get_mode("카피")


def test_without_get_moves(monkeypatch):
    monkeypatch.delattr(s, "get_moves")
    s._doc_index.cache_clear()
    doc = s.fetch("checklist:making")["text"]
    assert s.get_checklist("making") in doc
    assert len(re.findall(r"^\d\. ", doc, re.MULTILINE)) == 5
    for kind, n, prefix in (("move", 13, "M"), ("taste", 9, "T")):
        for i in range(1, n+1):
            key = f"{prefix}{i:02d}"
            assert key in doc and s.fetch(f"{kind}:{key}")["title"].startswith(key)
    for kind in ("limits", "language", "delivery"):
        assert s.get_checklist(kind) in s.fetch(f"checklist:{kind}")["text"]
    assert "checklist:making" in s.INSTRUCTIONS and "checklist:making" in s.creative_direction("test")


def test_evidence_and_summary():
    assert s.trace("p15") == s.get_principle("P15")
    assert s.trace("P15")["retired"]["merged_into"] == "P05"
    assert "error" in s.trace("P99")
    assert "error" in s.trace("P01", "nope")
    claim = s.trace("MHJ-CL-023", "full")["chain"][0]
    assert len(claim["evidence"]) == 6
    assert len(claim["counter_evidence"]) == 3
    assert {x["note_id"] for x in claim["counter_evidence"]} == set(s.trace("MHJ-CL-023")["chain"][0]["counter_evidence"])
    for entry in s.get_framework()["principles"]:
        pid = entry["id"]
        full = s.trace(pid, detail="full")
        assert full["limits"] and full["tensions"] == s.get_principle(pid)["tensions"]
        mapping = defaultdict(list)
        for row in full["chain"]:
            for role in ("evidence", "counter_evidence"):
                for n in row[role]:
                    mapping[n["note_id"]].append({"claim_id": row["claim_id"], "role": role})
        related = {x["note_id"] for x in full["related_records"]}
        assert related == {i for i, n in s._notes().items() if pid in n.get("principles", [])}
        for nid in related:
            mapping[nid].append({"principle": pid, "role": "related"})
        result = s.trace(pid, detail="summary", limit=4)["summary"]
        assert result["total"] == len(mapping) == result["omitted"] + len(result["notes"])
        assert len(result["notes"]) == len({n["note_id"] for n in result["notes"]}) <= 4
        for note in result["notes"]:
            assert mapping[note["note_id"]] == note["references"]


def test_snapshot_and_reference_exceptions():
    fw = s._framework()
    moves = s._data("moves.json")
    for rows, key in [(fw["principles"] + fw["retired"], "id"), (moves["moves"] + moves["taste"], "id"),
                      (s._data("notes.json"), "note_id"), (s._data("sources.json"), "source_id"),
                      (s._data("claims.json"), "claim_id"), (s._data("tensions.json"), "id")]:
        assert len(rows) == len({r[key] for r in rows})
    assert all(s._principle(p["merged_into"]).get("rule") for p in fw["retired"])
    assert all(s._principle(pid).get("rule") for n in s._notes().values() for pid in n.get("principles", []))
    for row in s._claims().values():
        assert set(row["evidence"] + row["counter_evidence"]) <= s._notes().keys()
    for n in s._notes().values():
        assert s._sources()[n["source_id"]]["url"].startswith(("https://", "http://"))
    expected = s._data("reference_gaps.json")
    assert expected["snapshot"] == fw["version"] and expected["reason"]
    missing = {}
    for t in s.list_tensions()["tensions"]:
        ids = set(re.findall(r"MHJ-(?:EV|SRC)-\d+", t["body"]))
        gaps = sorted(ids - s._notes().keys() - s._sources().keys())
        if gaps:
            missing[t["id"]] = gaps
            assert s.fetch("tension:" + t["id"])["metadata"]["unresolved_ids"] == gaps
    assert missing == expected["unresolved"]


def test_versions_and_asset_sync():
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"] == __version__
    assert json.loads((SKILL.parents[1] / ".codex-plugin/plugin.json").read_text())["version"] == __version__
    subprocess.run([sys.executable, "tools/sync_assets.py", "--check"], cwd=ROOT, check=True)


def test_offsets_and_cli_parity():
    text = "☕ 프리미엄 프리미엄 프리미엄. Premium premium. 청량리역."
    report = s.check_draft(text, details=True)
    assert report["counts"]["declared"] == 2
    assert report["occurrences"]["declared"] == 5
    assert all(text[m["start"]:m["end"]] == m["text"] for m in report["findings"])
    assert "findings" not in s.check_draft(text)
    script = SKILL / "scripts/check_draft.py"
    assert json.loads(subprocess.check_output([sys.executable, str(script), "--json", "-"],
                                              input=text, text=True)) == report


@pytest.mark.parametrize("row", (ROOT / "tests/fixtures/lint.tsv").read_text().splitlines()[1:])
def test_lint_fixture(row):
    _, gold, text = row.split("\t")
    hits = {k for k, n in s.check_draft(text)["counts"].items() if n}
    assert hits == (set() if gold == "-" else {gold})


@pytest.mark.parametrize(("query", "goal"), [
    ("문구", {"checklist:language", "principle:P18"}),
    ("앱", {"checklist:delivery", "principle:P19"}),
    ("포스터", {"principle:P14"}),
    ("팀 구성", {"principle:P31"}),
    ("교재 표지", {"principle:P14", "principle:P07"}),
    ("음악 큐레이션 계정 운영", {"move:M13", "principle:P31", "move:M08"}),
    ("무엇을 삭제해야 하나요", {"principle:P12", "taste:T05"}),
])
def test_ambiguous_labels(query, goal):
    assert s.search(query)["results"][0]["id"] in goal
