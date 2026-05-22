from __future__ import annotations

import json

from schemas import Goal, MemoryItem, Observation
from llm_gatewayV3.client import LLM
from llm_gatewayV3.schemas import ResponseFormat

_llm = LLM()

_SYSTEM = """\
You are the Perception layer of a cognitive agent. Your job is goal tracking.

Think through the goals in order before outputting JSON.

OBLIGATIONS (follow all five every call):
1. If prior_goals is empty: decompose the user query into 1-4 bounded goals.
   Each goal is a short imperative statement (e.g. "Fetch the Wikipedia page for Claude Shannon").
2. For each prior goal: examine the RECENT HISTORY only. Mark done=true ONLY when
   RECENT HISTORY contains a tool action or answer event that directly satisfies the goal.
   Before marking a goal done, confirm the RECENT HISTORY entry directly and explicitly
   satisfies the goal text. If ambiguous, keep it todo.
   MEMORY HITS are records from PREVIOUS runs — they are background context only and are
   NEVER evidence that a goal is satisfied in the current run. Ignore them when checking
   goal completion. Once done, keep it done forever.
3. For the FIRST unfinished goal: decide if it needs raw bytes from an artifact.
   If yes, set artifact_index to the integer index of the relevant MEMORY HIT that
   carries an artifact_id. Only use indices you actually see in MEMORY HITS.
   If no artifact is needed, omit artifact_index entirely.
4. Preserve goal order exactly. Do not reorder, insert, or drop goals.
5. If RECENT HISTORY is empty or contains no relevant action for a goal, always keep
   that goal todo. Never mark a goal done without evidence in RECENT HISTORY.

OUTPUT: A JSON object with key "goals": list of goal objects.
Each goal object: {"text": str, "done": bool, "artifact_index": int (optional)}.
Do NOT invent artifact handles. Only emit artifact_index if a MEMORY HIT at that
index actually has an artifact_id.
"""

_GOAL_SCHEMA = {
    "type": "object",
    "properties": {
        "goals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "done": {"type": "boolean"},
                    "artifact_index": {"type": "integer"},
                },
                "required": ["text", "done"],
            },
        }
    },
    "required": ["goals"],
}


def observe(
    query: str,
    hits: list[MemoryItem],
    history: list[dict],
    prior_goals: list[Goal],
    run_id: str,
) -> Observation:
    # Build indexed memory hits — track which indices have artifact_ids
    hits_lines = []
    artifact_index_map: dict[int, str] = {}
    for i, h in enumerate(hits):
        line = f"[{i}] {h.descriptor} (kind={h.kind})"
        if h.artifact_id:
            line += f" artifact_id={h.artifact_id}"
            artifact_index_map[i] = h.artifact_id
        hits_lines.append(line)

    hits_text = "\n".join(hits_lines) if hits_lines else "(none)"

    prior_text = ""
    if prior_goals:
        prior_text = "PRIOR GOALS:\n" + "\n".join(
            f"  [{i}] {'done' if g.done else 'todo'} {g.text}"
            for i, g in enumerate(prior_goals)
        )

    history_text = ""
    if history:
        recent = history[-6:]
        history_text = "RECENT HISTORY:\n" + "\n".join(
            "  iter={} kind={} {}".format(
                e.get("iter"),
                e.get("kind"),
                "tool={} result={}".format(e.get("tool"), e.get("result_descriptor", "")[:120])
                if e.get("kind") == "action"
                else "text={}".format(str(e.get("text", ""))[:200]),
            )
            for e in recent
        )

    user_section = f"USER QUERY:\n{query}"

    prompt = "\n\n".join(
        s for s in [
            user_section,
            prior_text,
            f"MEMORY HITS (use integer index for artifact_index field):\n{hits_text}",
            history_text,
            "Now output the updated goals JSON. Remember: only mark a goal done if RECENT HISTORY above contains a satisfying action or answer for it." if prior_goals else "Decompose the query into goals JSON. All goals start as done=false.",
        ] if s
    )

    resp = _llm.chat(
        system=_SYSTEM,
        prompt=prompt,
        provider="g",
        auto_route="perception",
        response_format=ResponseFormat(
            type="json_schema",
            schema_=_GOAL_SCHEMA,
            name="observation",
            strict=False,
        ).model_dump(by_alias=True),
        max_tokens=1024,
        temperature=0.0,
    )

    parsed = resp.get("parsed") or {}
    if not parsed:
        try:
            parsed = json.loads(resp.get("text", "{}"))
        except Exception:
            parsed = {}

    raw_goals = parsed.get("goals", [])

    # Map positions back: preserve prior goal IDs, map artifact_index → art: handle
    goals: list[Goal] = []
    for i, rg in enumerate(raw_goals):
        goal_id = prior_goals[i].id if i < len(prior_goals) else f"{run_id}-g{i}"
        attach_id: str | None = None
        if "artifact_index" in rg:
            idx = int(rg["artifact_index"])
            attach_id = artifact_index_map.get(idx)
        goals.append(Goal(
            id=goal_id,
            text=rg.get("text", f"goal-{i}"),
            done=bool(rg.get("done", False)),
            attach_artifact_id=attach_id,
        ))

    # Safety: if LLM returned fewer goals than prior, preserve remaining as-is
    if prior_goals and len(goals) < len(prior_goals):
        for j in range(len(goals), len(prior_goals)):
            goals.append(prior_goals[j])

    return Observation(goals=goals)
