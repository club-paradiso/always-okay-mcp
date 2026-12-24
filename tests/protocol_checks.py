"""Run identical assertions against local stdio, HTTP and the deployed endpoint."""
import json

from always_okay_mcp import __version__

EXPECTED = {"get_framework", "get_principle", "search_evidence", "trace", "list_tensions",
            "get_mode", "get_moves", "get_checklist", "check_draft", "search", "fetch"}


async def verify(session):
    info = await session.initialize()
    tools = (await session.list_tools()).tools
    names = {t.name for t in tools}
    print(info.server_info.name, info.server_info.version, sorted(names))
    assert info.server_info.version == __version__
    assert names == EXPECTED and len(tools) == len(names)
    assert all(tool.annotations.read_only_hint for tool in tools)
    prompts = await session.list_prompts()
    assert "creative_direction" in {p.name for p in prompts.prompts}
    prompt = await session.get_prompt("creative_direction", arguments={"brief": "앱 화면 비평"})
    assert "checklist:making" in prompt.messages[0].content.text

    async def call(name, **args):
        result = await session.call_tool(name, args)
        assert not result.is_error, result.content
        raw = result.content[0].text
        return raw if name == "get_checklist" else json.loads(raw)

    fw = await call("get_framework")
    assert fw["server_version"] == __version__ and "checklist:making" in fw["loop"][1]
    assert (await call("get_principle", principle_id="P15"))["retired"]["merged_into"] == "P05"
    assert (await call("get_mode", mode="제품"))["modes"][0]["mode"] == "PRODUCT"
    assert (await call("search_evidence", query="브랜드", limit=1))["count"] > 0
    assert (await call("list_tensions", principle_id="P11"))["count"] >= 1
    assert (await call("search", query="브랜드 로고"))["results"][0]["id"] == "principle:P17"
    assert (await call("check_draft", text="청량리역", details=True))["findings"] == []
    trace = await call("trace", item_id="MHJ-CL-023", detail="full")
    assert len(trace["chain"][0]["counter_evidence"]) == 3
    # This path works even if a host has not discovered get_moves.
    making = await call("get_checklist", kind="making")
    assert making in (await call("fetch", id="checklist:making"))["text"]
    assert "M13" in making and "T09" in making
    assert (await call("fetch", id="move:M04"))["metadata"]["type"] == "move"
    assert (await call("fetch", id="taste:T02"))["metadata"]["type"] == "taste_test"
    overview = await call("get_moves")
    assert [len(overview[k]) for k in ("procedure", "moves", "taste")] == [5, 13, 9]
    assert (await call("get_moves", item_id="M04"))["instances"][0]["note_id"]
    assert (await call("get_moves", item_id="T02"))["evidence"][0]["source"]
    assert "error" in await call("get_moves", item_id="M99")
    print("PASS: discovery, prompt, 11 tools, fallback, Korean, provenance and lint")
