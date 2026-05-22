from __future__ import annotations

from schemas import DecisionOutput, Goal, MemoryItem, ToolCall
from llm_gatewayV3.client import LLM

_llm = LLM()

_SYSTEM = """\
You are the Decision layer of a cognitive agent. Given a goal and context, do exactly ONE of:

A) Call a tool — emit a tool call with real arguments.
B) Give a final answer — write the answer as plain text.

Reason internally about what information is already available before deciding.
Do not narrate your action choice — just execute it.

RULES:
1. Never do both. Choose a tool when the goal requires external data you do not yet have.
   Choose an answer when ATTACHED ARTIFACTS or HISTORY already contain sufficient data to respond.
2. Strings beginning with "art:" are internal artifact handles. They are NOT file paths
   or URLs. Never pass an art: handle to any MCP tool argument.
   When a goal requires artifact bytes, those bytes appear under ATTACHED ARTIFACTS.
   Read them there.
3. When answering (not calling a tool), the answer must be substantive:
   at least three complete sentences OR a numbered/bulleted list with at least three items.
   Do not give a meta-answer. Example:
     BAD:  "I have retrieved the weather forecast. The results are in the artifact.
            Let me know if you'd like a summary."
     GOOD: "London this Sunday will be overcast with a high of 14°C and a 70% chance
            of rain in the afternoon. Outdoor activities like cycling are not recommended.
            A museum visit or indoor dining would be a better choice for the day."
   If the available data is incomplete, state what is known and note what could not be confirmed.
4. When ATTACHED ARTIFACTS or HISTORY contain factual data (weather, dates, search results),
   you MUST state those specific facts in your answer. Do not give conditional or hypothetical
   answers when real data is already available. If history shows a weather search was run,
   state the actual forecast — temperature, conditions, day — not "if it rains / if it's sunny".
5. If no tool clearly fits the current goal and you lack sufficient data to answer,
   default to web_search with the most relevant keywords from the goal.
"""


def next_step(
    goal: Goal,
    hits: list[MemoryItem],
    attached: list[tuple[str, bytes]],
    history: list[dict],
    mcp_tools: list[dict],
) -> DecisionOutput:
    memory_text = ""
    if hits:
        memory_text = "MEMORY HITS:\n" + "\n".join(
            "  - {}{}".format(
                h.descriptor,
                f" [artifact: {h.artifact_id}]" if h.artifact_id else "",
            )
            for h in hits
        )

    history_text = ""
    if history:
        recent = history[-8:]
        history_text = "HISTORY:\n" + "\n".join(
            "  iter={} kind={} {}".format(
                e.get("iter"),
                e.get("kind"),
                "tool={} result={}".format(e.get("tool"), e.get("result_descriptor", "")[:150])
                if e.get("kind") == "action"
                else "answer={}".format(str(e.get("text", ""))[:300]),
            )
            for e in recent
        )

    artifacts_text = ""
    if attached:
        parts = []
        for art_id, blob in attached:
            try:
                content = blob.decode("utf-8", errors="replace")
            except Exception:
                content = repr(blob[:200])
            parts.append(f"=== {art_id} ===\n{content[:8000]}")
        artifacts_text = "ATTACHED ARTIFACTS:\n" + "\n\n".join(parts)

    goal_text = f"CURRENT GOAL:\n{goal.text}"

    prompt = "\n\n".join(
        s for s in [
            memory_text,
            history_text,
            artifacts_text,
            goal_text,
            "Now either call a tool or write your final answer.",
        ] if s
    )

    resp = _llm.chat(
        system=_SYSTEM,
        prompt=prompt,
        provider="g",
        auto_route="decision",
        tools=mcp_tools,
        tool_choice="auto",
        max_tokens=2048,
        temperature=0.2,
    )

    tool_calls = resp.get("tool_calls") or []
    if tool_calls:
        tc = tool_calls[0]
        return DecisionOutput(
            is_answer=False,
            tool_call=ToolCall(
                id=tc.get("id", "call_x"),
                name=tc["name"],
                arguments=tc.get("arguments", {}),
            ),
        )

    answer = (resp.get("text") or "").strip()
    if not answer:
        answer = "I was unable to determine an answer for this goal."
    return DecisionOutput(is_answer=True, answer=answer)
