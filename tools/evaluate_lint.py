"""Report false positives and misses on the same bilingual cases for each release."""
from collections import Counter
from pathlib import Path

from always_okay_mcp.server import check_draft

cases = Path(__file__).resolve().parents[1] / "tests/fixtures/lint.tsv"
results = Counter()
for line in cases.read_text().splitlines()[1:]:
    group, gold, text = line.split("\t")
    flagged = bool(check_draft(text)["counts"][group])
    results[group, "negative" if gold == "-" else "positive"] += 1
    if flagged != (gold != "-"):
        results[group, "fp" if flagged else "fn"] += 1

for group in sorted({k[0] for k in results}):
    print(group, f"FP {results[group, 'fp']}/{results[group, 'negative']}",
          f"FN {results[group, 'fn']}/{results[group, 'positive']}")
