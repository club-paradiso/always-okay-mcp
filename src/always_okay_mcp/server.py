"""always-okay: an evidence-grounded creative-direction lens as an MCP server.

Read-only tools over a research snapshot (principles, claims, evidence notes, source metadata,
tensions) reconstructed from public, documented professional statements and credited work of a
creative director. Not affiliated with or endorsed by Min Hee-jin or ooak records (주식회사 오케이).
"""
from __future__ import annotations

import json
import re
from functools import cache, lru_cache
from importlib import resources

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from . import __version__
from .lint import RULES, inspect_draft
from .retrieval import HEADINGS, Index, domain_key, normalize

_RULES = RULES  # Backward-compatible name for the shared lint table.

RO = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

INSTRUCTIONS = """\
always-okay is a creative-direction LENS built from public-record research. Use it to frame a
creative problem, build one concrete signature device from the user's own material, edit, and plan
delivery (Frame → Make → Edit → Deliver). For a new concept use get_moves or, when missing, get_checklist("making")
or fetch("checklist:making"). Try 5+ moves, compare three different mechanisms, pick one with the tests.
For a line edit, return the revision directly. For a critique, name the weakest visible detail, keep/drop/change,
give the replacement and a way to test it. For evidence, distinguish support, counter-evidence and application.
For a handoff, give actual copy, placement, states and recovery where relevant. Preserve prior constraints.
Use get_checklist("delivery") for task-specific guidance. Never claim to inspect or edit unseen assets.

Rules for any assistant using these tools:
- Never speak as or for Min Hee-jin, never claim her opinion on the user's work, never invent quotes.
- Method is not output: never default to her past looks (Y2K, retro, film grain, school uniforms,
  NewJeans references). Derive any look from the user's material.
- Principles are defaults with documented tensions, not absolutes (see list_tensions).
- In public, legal, financial, health or safety contexts, accuracy and official wording come first.
- No private life, gossip or dispute commentary. That restraint is about people: the user's work gets a
  candid verdict with the weak part named.
- Not affiliated with or endorsed by Min Hee-jin or ooak records.
"""

server = MCPServer(
    name="always-okay",
    title="always-okay — evidence-grounded creative lens",
    instructions=INSTRUCTIONS,
    version=__version__,
)


@cache
def _data(name: str):
    text = resources.files("always_okay_mcp").joinpath("data", name).read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else text


def _framework():
    return _data("framework.json")


def _principle(pid: str):
    pid = pid.strip().upper()
    for p in _framework()["principles"]:
        if p["id"] == pid:
            return p
    retired = {r["id"]: r for r in _framework().get("retired", [])}
    if pid in retired:
        return {"id": pid, "retired": retired[pid]}
    return None


@lru_cache(maxsize=1)
def _claims():
    return {c["claim_id"]: c for c in _data("claims.json")}


@lru_cache(maxsize=1)
def _notes():
    return {n["note_id"]: n for n in _data("notes.json")}


@lru_cache(maxsize=1)
def _sources():
    return {s["source_id"]: s for s in _data("sources.json")}


@server.tool(annotations=RO, description="Overview of the lens: the Frame → Make → Edit → Deliver loop, the eight stages and "
             "every principle's id, title, status and evidence support. Call first when starting creative work.")
def get_framework() -> dict:
    fw = _framework()
    return {
        "loop": ["Frame — reframe the brief, reason to exist, unexamined words, who doesn't care yet",
                 ("Make — get_moves or get_checklist('making') or fetch('checklist:making'): inventory the material, run five or more moves, keep three that differ in "
                 "kind, pick one with the taste tests; that signature device is translated across touchpoints"),
                 "Edit — subtract, test newness, decide each convention",
                 "Deliver — first / not yet / never, people, budget, smallest proof, fallback"],
        "stages": fw["stages"],
        "principles": [{"id": p["id"], "stage": p["stage"], "title": p["title"], "status": p.get("status", "core"),
                         "confidence": p["support"]["confidence"], "independent_sources": p["support"]["units"]}
                        for p in fw["principles"]],
        "version": fw["version"],
        "server_version": __version__,
        "fallback": "Use fetch('move:M04') or fetch('taste:T02') for details. Use get_checklist('delivery') for handoffs.",
    }


@server.tool(annotations=RO, description="Full text of one principle (e.g. 'P08'): the rule, its limits, what it guards against, "
             "known tensions, evidence support and the claim IDs behind it.")
def get_principle(principle_id: str) -> dict:
    p = _principle(principle_id)
    if not p:
        return {"error": f"unknown principle {principle_id}; call get_framework for the list"}
    return p


def _topics(note):
    return " ".join([note.get("key_term") or "", *note.get("projects", []), *note.get("domains", [])])


@lru_cache(maxsize=1)
def _evidence_index():
    return Index((nid, nid, "", _topics(n), n["claim"]) for nid, n in _notes().items())


@server.tool(annotations=RO, description="Search the evidence notes (paraphrased statements with source and locator). Filter by "
             "free text, optional domain (e.g. 'launch', 'brand', 'collaboration'), optional era (E0–E8 or 'cross'). "
             "Use to answer 'what is the evidence for…'. Returns at most `limit` notes.")
def search_evidence(query: str = "", domain: str = "", era: str = "", limit: int = 10) -> dict:
    domain = domain_key(domain)
    era = era.strip().upper() if era.strip().casefold() != "cross" else "cross"
    src, notes = _sources(), _notes()
    ids = _evidence_index().ranked(query) if query.strip() else notes.keys()
    hits = [notes[nid] for nid in ids
            if (not domain or domain in notes[nid]["domains"]) and (not era or notes[nid]["era"] == era)]
    out = []
    for n in hits[:max(1, min(limit, 50))]:
        s = src.get(n["source_id"], {})
        out.append({**n, "source": {"publication": s.get("publication"), "date": s.get("date"), "url": s.get("url"),
                                    "tier": s.get("tier")}})
    return {"count": len(hits), "notes": out,
            "note": "Notes are paraphrases. dispute_context=true marks statements from the 2024–2026 dispute window."}


def _cite(nid):
    n = _notes()[nid]
    source = _sources()[n["source_id"]]
    return {"note_id": nid, "paraphrase": n["claim"], "locator": n["locator"],
            "type": n["evidence_type"], "dispute_context": n.get("dispute_context"),
            "source": f"{source['publication']} ({source['date']})", "url": source["url"]}


@server.tool(annotations=RO, description="Trace a principle or claim to public sources. Default keeps the original "
             "supporting chain and lists counter-note IDs. Use detail='full' for expanded counter-evidence, "
             "limits, tensions and related records, or 'summary' for a deduplicated sample with link counts.")
def trace(item_id: str, detail: str = "standard", limit: int = 6) -> dict:
    level = normalize(detail)
    if level not in {"standard", "full", "summary"}:
        return {"error": "detail must be standard, full or summary"}
    item_id = item_id.strip().upper()
    claims = _claims()
    head = {}
    related = []
    if item_id.startswith("P"):
        p = _principle(item_id)
        if not p:
            return {"error": f"unknown principle {item_id}"}
        if "retired" in p:
            return p
        ids = p["claims"]
        head = {"principle": item_id, "title": p["title"], "rule": p["rule"]}
        if level != "standard":
            head.update(limits=p["limits"], tensions=p["tensions"])
            related = [n["note_id"] for n in _notes().values() if item_id in n.get("principles", [])]
    elif item_id in claims:
        ids = [item_id]
    else:
        return {"error": f"unknown claim {item_id}"}

    chain = []
    links = {}
    for cid in ids:
        c = claims[cid]
        row = {"claim_id": cid, "claim": c["claim"], "class": c["epistemic_class"], "confidence": c["confidence"]}
        for key in ("evidence", "counter_evidence"):
            notes = c[key]
            row[key] = ([_cite(nid) for nid in notes] if level == "full" or
                        (level == "standard" and key == "evidence") else notes)
            for nid in notes:
                links.setdefault(nid, []).append({"claim_id": cid, "role": key})
        chain.append(row)
    if level == "full":
        head["related_records"] = [_cite(nid) for nid in related]
    if level == "summary":
        for nid in related:
            links.setdefault(nid, []).append({"principle": item_id, "role": "related"})
        # Start with one record per role, so a long supporting chain cannot hide a caveat.
        sample = []
        for role in ("evidence", "counter_evidence", "related"):
            first = next((nid for nid, refs in links.items() if any(r["role"] == role for r in refs)), None)
            if first:
                sample.append(first)
        chosen = list(dict.fromkeys([*sample, *links]))[:max(1, min(limit, 50))]
        head["summary"] = {
            "total": len(links), "omitted": len(links) - len(chosen),
            "links": sum(map(len, links.values())),
            "notes": [{**_cite(nid), "references": links[nid]} for nid in chosen],
        }
    if level != "standard":
        head["interpretation"] = ("Notes paraphrase the source. Counter-evidence may qualify a claim. "
                                  "Related records link to the principle independently. Applying it to a new brief "
                                  "is a proposal, never a person's endorsement.")
    return {**head, "chain": chain}


def _tension_doc(t):
    refs = _data("reference_gaps.json")["unresolved"].get(t["id"], [])
    if not refs:
        return t
    return {**t, "unresolved_ids": refs, "reference_status": "Missing from snapshot. Reason unverified."}


@server.tool(annotations=RO, description="Documented tensions, contradictions and myths the lens keeps open (e.g. retro rejected "
             "as a target vs a nostalgic record; creative–management integration vs 'not universal'). Pass a "
             "principle id to get only its tensions, or a text query.")
def list_tensions(principle_id: str = "", query: str = "") -> dict:
    tens = _data("tensions.json")
    if principle_id:
        p = _principle(principle_id)
        ids = set((p or {}).get("tensions") or [])
        tens = [t for t in tens if t["id"] in ids]
    if query:
        q = query.lower()
        tens = [t for t in tens if q in (t["title"] + t["body"]).lower()]
    return {"count": len(tens), "tensions": [_tension_doc(t) for t in tens]}


_MODE_ALIASES = {
    "전략": "STRATEGIST", "전략가": "STRATEGIST", "기획": "CREATIVE DIRECTOR",
    "크리에이티브디렉터": "CREATIVE DIRECTOR", "제품": "PRODUCT", "서비스": "PRODUCT",
    "브랜드": "BRAND ARCHITECT", "브랜딩": "BRAND ARCHITECT", "카피": "COPY / EDITOR",
    "편집": "COPY / EDITOR", "문구": "COPY / EDITOR", "비평": "CRITIC", "검토": "CRITIC",
    "경영": "EXECUTIVE", "출시": "LAUNCH DIRECTOR", "런칭": "LAUNCH DIRECTOR",
    "론칭": "LAUNCH DIRECTOR", "레퍼런스": "REFERENCE CURATOR", "참고": "REFERENCE CURATOR",
    "전체기획": "FULL DIRECTOR", "총괄": "FULL DIRECTOR",
}


@server.tool(annotations=RO, description="Working mode guide in Korean or English (제품, 비평, 전체 기획, "
             "PRODUCT, COPY / EDITOR, CRITIC, etc.). Empty = list all.")
def get_mode(mode: str = "") -> dict:
    modes = _data("modes.json")
    key = normalize(mode).replace(" ", "")
    if not key:
        return {"modes": modes}
    key = _MODE_ALIASES.get(key, key).lower().replace(" ", "")
    matched = [m for m in modes if key in m["mode"].lower().replace(" ", "")]
    return {"modes": matched} if matched else {"error": f"unknown mode {mode}", "available": [m["mode"] for m in modes]}


@server.tool(annotations=RO, description="The making layer for the Make step: the five-step procedure, the generative moves "
             "(M01–M13: a way of producing an idea from the user's own material, each with the evidence notes "
             "where it is on record) and the taste tests (T01–T09, with pass/fail). Empty = procedure plus every "
             "move and test in brief; pass an id such as 'M04' or 'T02' for one in full. Instances are evidence, "
             "never a look or format to reuse.")
def get_moves(item_id: str = "") -> dict:
    mv, notes, src = _data("moves.json"), _notes(), _sources()
    k = item_id.strip().upper()

    def cite(nid):
        n = notes[nid]
        s = src.get(n["source_id"], {})
        return {"note_id": nid, "type": n["evidence_type"], "source": f"{s.get('publication')} ({s.get('date')})",
                "url": s.get("url")}
    if not k:
        return {"purpose": mv["purpose"], "procedure": mv["procedure"],
                "moves": [{"id": m["id"], "name": m["name"], "ko": m["ko"], "move": m["move"], "ask": m["ask"],
                           "misuse": m["misuse"]} for m in mv["moves"]],
                "taste": [{k2: x[k2] for k2 in ("id", "name", "ko", "test", "pass", "fail")} for x in mv["taste"]]}
    for m in mv["moves"]:
        if m["id"] == k:
            return {**m, "instances": [{**i, **cite(i["note"])} for i in m["instances"]]}
    for x in mv["taste"]:
        if x["id"] == k:
            return {**x, "evidence": [cite(e) for e in x["evidence"]]}
    return {"error": f"unknown id {item_id}", "available": [m["id"] for m in mv["moves"]] + [x["id"] for x in mv["taste"]]}


@server.tool(annotations=RO, description="Return a working checklist as text: 'brief' (brief interrogation), 'concept', "
             "'signature' (signature device test), 'edit' (critique pass), 'launch', 'briefing' (briefing a "
             "specialist), 'conventions', 'taste', 'language' (copy rules KO/EN), 'limits', 'delivery' or 'making' (all moves and tests if get_moves is absent).")
def get_checklist(kind: str = "brief") -> str:
    k = normalize(kind)
    if k == "making":
        mv = _data("moves.json")
        rows = ["## Making / 발상과 선택", "Use fetch('move:M04') or fetch('taste:T02') for full entries."]
        labels = ["재료 정리", "다섯 가지 이상 시도", "서로 다른 세 안 추리기", "한 안 선택", "구체화"]
        rows.extend(f"{i}. {label} — {step['do']}"
                    for i, (label, step) in enumerate(zip(labels, mv["procedure"], strict=True), 1))
        rows.extend(f"- {m['id']} {m['ko']} / {m['name']} — {m['move']}" for m in mv["moves"])
        rows.extend(f"- {t['id']} {t['ko']} / {t['name']} — {t['test']}" for t in mv["taste"])
        return "\n".join(rows)
    if k == "delivery":
        return _data("delivery.md")
    if k == "language":
        return _data("language.md")
    if k == "limits":
        return _data("limits.md")
    text = _data("checklists.md")
    heads = {"brief": "Brief interrogation", "concept": "Concept test", "signature": "Signature device test",
             "edit": "Edit pass", "launch": "Launch plan check", "briefing": "Briefing a specialist",
             "conventions": "Convention audit", "taste": "Taste tests"}
    h = heads.get(k)
    if not h:
        return "unknown checklist; options: " + ", ".join(list(heads) + ["language", "limits", "making", "delivery"])
    m = re.search(r"(## " + re.escape(h) + r".*?)(?=\n## |\Z)", text, re.DOTALL)
    return m.group(1).strip() if m else text


@server.tool(annotations=RO, description="Review Korean or English draft wording without editing. Counts are "
             "distinct expressions, occurrences count matches. details=true adds offsets, text and reasons. "
             "Flags attribution for verification, never settles truth.")
def check_draft(text: str, details: bool = False) -> dict:
    return inspect_draft(text, details)


# --- OpenAI connector compatibility: `search` and `fetch` ----------------------------------------
# ChatGPT chat/deep-research connectors expect exactly these two tools: `search` returns
# {"results": [{"id", "title", "url"}]} and `fetch` returns {"id", "title", "text", "url", "metadata"}.

REPO = "https://github.com/club-paradiso/always-okay-mcp"


def _documents():
    fw = _framework()
    docs = []
    for p in fw["principles"]:
        text = (f"{p['id']} {p['title']}\n\nRule: {p['rule']}\n\nLimits: {p['limits']}\n\nGuards against: "
                f"{p['guards_against']}\n\nKnown tensions: {', '.join(p.get('tensions') or []) or 'none'}\n\n"
                f"Evidence: {p['support']['class']}, {p['support']['confidence']} confidence, "
                f"{p['support']['units']} independent sources; claims {', '.join(p['claims'])}")
        docs.append({"id": f"principle:{p['id']}", "title": f"{p['id']} {p['title']}", "text": text,
                     "url": f"{REPO}#tools", "metadata": {"type": "principle", "stage": p["stage"],
                                                         "status": p.get("status", "core")}})
    src = _sources()
    for n in _data("notes.json"):
        s = src.get(n["source_id"], {})
        docs.append({"id": f"note:{n['note_id']}", "title": f"{n['note_id']} ({s.get('publication')}, {s.get('date')})",
                     "text": n["claim"], "url": s.get("url") or REPO,
                     "metadata": {"type": "evidence_note", "era": n.get("era"), "domains": n.get("domains"),
                                  "dispute_context": n.get("dispute_context"), "locator": n.get("locator")}})
    for raw in _data("tensions.json"):
        t = _tension_doc(raw)
        status = {k: t[k] for k in ("reference_status", "unresolved_ids") if k in t}
        docs.append({"id": f"tension:{t['id']}", "title": f"{t['id']} {t['title']}", "text": t["body"],
                     "url": f"{REPO}#tools", "metadata": {"type": "tension", **status}})
    mv = _data("moves.json")
    for m in mv["moves"]:
        docs.append({"id": f"move:{m['id']}", "title": f"{m['id']} {m['name']} ({m['ko']})",
                     "text": (f"{m['move']}\n\nAsk: {' '.join(m['ask'])}\n\nOn record: "
                              f"{' '.join(i['what'] + ' (' + i['note'] + ')' for i in m['instances'])}\n\n"
                              f"Principles: {', '.join(m['principles'])}\n\nGoes wrong as: {m['misuse']}"),
                     "url": f"{REPO}#tools", "metadata": {"type": "move"}})
    for x in mv["taste"]:
        docs.append({"id": f"taste:{x['id']}", "title": f"{x['id']} Taste test: {x['name']} ({x['ko']})",
                     "text": f"{x['test']}\n\nPasses: {x['pass']}\n\nFails: {x['fail']}\n\nNotes: {', '.join(x['evidence'])}",
                     "url": f"{REPO}#tools", "metadata": {"type": "taste_test"}})
    for k in ("brief", "concept", "signature", "edit", "launch", "briefing", "conventions", "taste",
              "language", "limits", "making", "delivery"):
        docs.append({"id": f"checklist:{k}", "title": f"Checklist: {k}", "text": get_checklist(k),
                     "url": f"{REPO}#tools", "metadata": {"type": "checklist"}})
    return docs


@lru_cache(maxsize=1)
def _doc_index():
    return {d["id"]: d for d in _documents()}


@lru_cache(maxsize=1)
def _search_index():
    def rows():
        for doc_id, d in _doc_index().items():
            short = doc_id.split(":")[1]
            topics = _topics(_notes()[short]) if doc_id.startswith("note:") else ""
            yield doc_id, d["title"], HEADINGS.get(short, ""), topics, d["text"]
    return Index(rows())


@server.tool(annotations=RO, description="Search in Korean or English across principles, moves, taste tests, "
             "evidence notes, tensions and checklists. Pass result ids to fetch.")
def search(query: str) -> dict:
    docs = _doc_index()
    ids = _search_index().ranked(query)
    return {"results": [{k: docs[i][k] for k in ("id", "title", "url")} for i in ids[:10]]}


@server.tool(annotations=RO, description="Fetch the full text of one always-okay document by the id returned "
             "from `search` (e.g. 'principle:P08', 'note:MHJ-EV-00412', 'checklist:launch').")
def fetch(id: str) -> dict:
    prefix, sep, local = id.strip().partition(":")
    key = prefix.lower() + sep + (local.lower() if prefix.lower() == "checklist" else local.upper())
    d = _doc_index().get(key)
    if not d:
        return {"id": id, "title": "not found", "text": "Unknown id; call search first.", "url": REPO,
                "metadata": {}}
    return d


@server.prompt(description="Start a creative-direction session with the lens on a brief.")
def creative_direction(brief: str) -> str:
    return ("Use always-okay. First call get_framework. Use only tools available in this host. "
            "For new concepts, Frame → Make → Edit → Deliver. Use get_moves or get_checklist('making') "
            "or fetch('checklist:making'). Try at least five moves, compare three distinct mechanisms, "
            "choose one and translate it into the requested work. Run check_draft on final copy. "
            "Never impersonate Min Hee-jin or default to her past looks.\n\n"
            + get_checklist("delivery") + "\n\nBrief:\n" + brief)


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
