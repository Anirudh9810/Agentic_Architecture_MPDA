from __future__ import annotations

import asyncio
import sys
import uuid
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import action
import decision
import log
import memory
import perception
from artifact import artifacts
from schemas import Goal

MAX_ITERATIONS = 12
GATEWAY_URL = "http://localhost:8101"


def ensure_gateway() -> None:
    try:
        r = httpx.get(f"{GATEWAY_URL}/v1/capabilities", timeout=5)
        r.raise_for_status()
    except Exception as e:
        raise RuntimeError(
            f"LLM Gateway V3 is not reachable at {GATEWAY_URL}. "
            f"Start it with: cd llm_gatewayV3 && python main.py\n{e}"
        )


@asynccontextmanager
async def mcp_session():
    server = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server.py"],
    )
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


async def load_tools(session: ClientSession) -> list[dict]:
    result = await session.list_tools()
    tools = []
    for t in result.tools:
        tools.append({
            "name": t.name,
            "description": t.description or "",
            "input_schema": t.inputSchema or {"type": "object", "properties": {}},
        })
    return tools


def mcp_tools_for_decision(mcp_tools: list[dict]) -> list[dict]:
    return mcp_tools


def final_answer_from(history: list[dict]) -> str:
    for event in reversed(history):
        if event.get("kind") == "answer":
            return event.get("text", "")
    for event in reversed(history):
        if event.get("kind") == "action":
            return event.get("result_descriptor", "No answer found.")
    return "No answer found."


async def run(query: str) -> str:
    ensure_gateway()
    run_id = uuid.uuid4().hex[:8]
    history: list[dict] = []
    prior_goals: list[Goal] = []

    log.header(query)

    # Durable memory: classify the user's query so facts/preferences
    # in it survive into future runs.
    memory.remember(query, source="user_query", run_id=run_id)

    async with mcp_session() as session:
        mcp_tools = await load_tools(session)
        tools = mcp_tools_for_decision(mcp_tools)

        for it in range(1, MAX_ITERATIONS + 1):
            if it > 1:
                await asyncio.sleep(4)  # stay within Gemini 15 RPM (2 calls/iter)

            log.iteration(it)
            hits = memory.read(query, history)
            obs = perception.observe(query, hits, history, prior_goals, run_id)

            # Log newly completed goals (done this iteration vs prior)
            prior_done_ids = {g.id for g in prior_goals if g.done}
            for g in obs.goals:
                if g.done and g.id not in prior_done_ids:
                    log.goal_done(g.text)

            prior_goals = obs.goals
            log.perception_goals(obs.goals)

            if obs.all_done:
                log.perception_all_done()
                # If there's already an answer in history, we're done.
                # If not (e.g. all goals satisfied by memory hits on first pass),
                # run one final Decision call to synthesize the answer.
                if not any(e.get("kind") == "answer" for e in history):
                    summary_goal = Goal(id=f"{run_id}-summary", text=f"Answer the user's query using memory: {query}", done=False)
                    log.decision_working(summary_goal.text)
                    out = decision.next_step(summary_goal, hits, [], history, tools)
                    if out.is_answer:
                        history.append({"iter": it, "kind": "answer",
                                        "goal_id": summary_goal.id, "text": out.answer})
                break

            goal = obs.next_unfinished()
            log.decision_working(goal.text)

            attached = []
            # Attach the artifact Perception explicitly requested
            if goal.attach_artifact_id and artifacts.exists(goal.attach_artifact_id):
                attached.append((
                    goal.attach_artifact_id,
                    artifacts.get_bytes(goal.attach_artifact_id),
                ))
            # Also attach any additional artifacts from recent history not already attached
            seen_ids = {goal.attach_artifact_id}
            for event in history[-6:]:
                art_id = event.get("artifact_id")
                if art_id and art_id not in seen_ids and artifacts.exists(art_id):
                    attached.append((art_id, artifacts.get_bytes(art_id)))
                    seen_ids.add(art_id)

            out = decision.next_step(goal, hits, attached, history, tools)

            if out.is_answer:
                history.append({"iter": it, "kind": "answer",
                                "goal_id": goal.id, "text": out.answer})
                continue

            assert out.tool_call is not None  # guaranteed by DecisionOutput validator
            log.decision_tool(out.tool_call.name, out.tool_call.arguments)
            result_text, art_id = await action.execute(session, out.tool_call)
            log.action_result(out.tool_call.name, result_text, art_id)
            memory.record_outcome(
                tool_call=out.tool_call,
                result_text=result_text,
                artifact_id=art_id,
                run_id=run_id,
                goal_id=goal.id,
            )
            history.append({"iter": it, "kind": "action",
                            "goal_id": goal.id, "tool": out.tool_call.name,
                            "arguments": out.tool_call.arguments,
                            "result_descriptor": result_text[:300],
                            "artifact_id": art_id})

    log.answer_ready()
    return final_answer_from(history)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python agent6.py '<query>'")
        sys.exit(1)
    query = " ".join(sys.argv[1:])
    print(f"\n=== Query: {query} ===\n")
    result = asyncio.run(run(query))
    print("\n=== Answer ===")
    print(result)
