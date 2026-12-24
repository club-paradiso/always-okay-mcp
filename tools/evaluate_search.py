"""Reproduce retrieval scores with a fixed corpus. No network or persisted user data."""
from collections import defaultdict
from pathlib import Path

from always_okay_mcp.server import search

CASES = Path(__file__).resolve().parents[1] / "tests/fixtures/search.tsv"


def evaluate():
    scores = defaultdict(list)
    for line in CASES.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        group, query, target = line.split("\t")
        if group == "pair":
            for lang, term in (("ko", query), ("en", target)):
                scores[f"coverage/{lang}"].append((term, bool(search(term)["results"])))
            continue
        ids = [doc["id"] for doc in search(query)["results"]]
        ok = not ids if group == "noise" else bool(set(target.split()) & set(ids[:3]))
        scores[group].append((query, ok))
    return scores


if __name__ == "__main__":
    for name, results in evaluate().items():
        misses = [q for q, ok in results if not ok]
        print(f"{name}: {len(results)-len(misses)}/{len(results)}; misses {misses}")
