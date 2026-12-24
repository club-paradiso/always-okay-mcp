# v0.4 verification and deployment

Baseline server 0.3.0 at `9fdefc4`. Candidate 0.4.0 keeps framework 1.3. The ChatGPT app package and Python server have independent version numbers. The snapshot, historical evidence and prior evaluation records are unchanged.

## Reproducible retrieval results

| Case | 0.3.0 | 0.4.0 |
|---|---:|---:|
| Korean terms with any result | 1/12 | 12/12 |
| English terms with any result | 11/12 | 12/12 |
| Development prompts, Hit@3 | 0/8 | 8/8 |
| Additional Korean prompts, Hit@3 | 3/24 | 24/24 |
| English prompts, Hit@3 | 9/12 | 12/12 |
| Mixed language, Hit@3 | 2/6 | 6/6 |
| Unrelated queries with an unwanted result | 0/6 | 0/6 |

Hit@3 requires an accepted document among the first three. The [fixture](../tests/fixtures/search.tsv) was fixed before implementing the index. The same author designed the fixtures and search annotations. This is a focused regression suite with known vocabulary. It gives no population estimate, blind creative quality score or guarantee for novel wording.

The index applies NFKC and case folding, tokenizes mixed scripts, removes Korean endings only for known terms, then maps a curated set of aliases. An exact ID wins. The strongest matching field contributes per distinct token (title 11, editorial labels 10, topics 4, publisher information in note titles 3, body 1). Exact titles get a boost. Ties use stable IDs. No query cache or embedding service. Unknown synonyms, compound nouns and polysemy can still fail. Search labels are editorial aids. For evidence use the note and source fields.

## Copy review

The [25 bilingual examples](../tests/fixtures/lint.tsv) include deliberately difficult cases. Counts below refer to the named category for each row.

| Category | False alarms before → after | Misses before → after |
|---|---:|---:|
| Declared quality | 4/4 → 0/4 | 1/3 → 0/3 |
| Filler | 1/2 → 0/2 | 0/2 → 0/2 |
| Generic templates | 0/2 → 0/2 | 0/2 → 0/2 |
| Attribution | 0/2 → 0/2 | 2/3 → 0/3 |
| Tropes | 3/3 → 0/3 | 0/2 → 0/2 |

Use `check_draft(text, details=True)` or the standalone script with `--json`. Counts describe unique lowercased expressions, occurrences describe matched spans by category. Offsets are Python Unicode code points, start inclusive and end exclusive. Review suggested attribution checks against sources. This tool cannot verify a person's endorsement or automatically judge creative quality.

## Evidence contract

The normal `trace` response preserves supporting records and adds counter-note IDs. With `detail="full"`, each claim includes expanded counter-evidence, and principles include limits, tension IDs and related records. With `detail="summary"`, claim lists contain IDs. The sample includes distinct notes, each role and claim link, total, link count and omitted count. The default sample limit is 6, bounded to 1–50. Counter-evidence can qualify a claim without invalidating it. P15 carries the P05 retirement record.

A total of 40/164 claims have counter-evidence. 49 additional notes link directly to principles. Narrative tension texts mention 24 distinct source IDs and 3 distinct note IDs absent from the snapshot. Their status is unverified, recorded per tension in `data/reference_gaps.json` and exposed in the returned metadata. No excluded record was restored. Checks compare local identifiers and URL presence. They do not validate the substance or availability of every external source.

## Reproduction

Run from the repository on Python 3.12.

```sh
uv sync --locked
uv run --locked pytest -q
uv run --locked python tools/evaluate_search.py
uv run --locked python tools/evaluate_lint.py
uv run --locked python tools/sync_assets.py --check
uv run --locked python tools/build_skill_refs.py --check
uv run --locked python tools/build_paste_guide.py --check
uv run --locked python tests/stdio_smoke.py
uv build
```

For a baseline comparison, unpack the earlier src into a temporary directory with `git archive 9fdefc4 src` and set PYTHONPATH to that directory's src when running each evaluation script. The fixture and evaluator must be identical for both runs. When editing generated content run the three generation commands without --check, in the order above. The portable review script and delivery notes come from the Python package.

For local HTTP start `HOST=127.0.0.1 PORT=8765 uv run always-okay-mcp-http` and in another terminal run `uv run python tests/http_smoke.py http://127.0.0.1:8765/mcp`. The MCP protocol tests assert initialization, registered names, read-only annotations, prompt rendering, individual operations for all 11 tools, and the making checklist path.

For production verify [health](https://always-okay-mcp.onrender.com/healthz) and run `uv run python tests/http_smoke.py https://always-okay-mcp.onrender.com/mcp`. Use a SOCKS client dependency only when the calling environment needs one. Compare client discovery separately. If a host still lists ten tools while the direct endpoint lists eleven, use `get_checklist("making")` or `fetch("checklist:making")` and refresh discovery in that host when supported. The specific reason for a stale or filtered listing must be checked in the host.

To revert a release, redeploy the last healthy Render revision and revert the release commit through a reviewed PR (use the first parent for a merge commit). Verify health and run the prior revision's smoke tests. No database migration is involved.

## App description and starter prompts

Suggested for the connected app's own description and starter settings. A server deployment does not change account metadata.

**주어진 재료로 서로 다른 기획 세 안을 비교하고, 한 안을 골라 실제 문구와 제작 기준까지 정리합니다.**

- 이 첫 화면에서 가장 헷갈리는 버튼 한 개를 찾아 문구를 고쳐 줘.
- 적은 예산으로 신제품을 알릴 세 가지 방법을 비교하고 하나만 골라 줘.
- 그 판단의 출처와 반대 사례, 우리 상황에 적용하기 어려운 조건을 알려 줘.

[Creative evaluation briefs and rubric](briefs-v4.md) are provided separately. No new blind model or user preference scores are claimed.
