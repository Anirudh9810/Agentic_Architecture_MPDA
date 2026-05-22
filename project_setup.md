# Objective
Build an agent that passes all four target queries.

# Queries
A. Fetch https://en.wikipedia.org/wiki/Claude_Shannon and tell me his
birth date, death date, and three key contributions to information
theory.

B. Find 3 family-friendly things to do in Tokyo this weekend.
Check Saturday's weather forecast there and tell me which one
is most appropriate.

C. Run 1: My mom's birthday is 15 May 2026. Remember that and  give me a calendar reminder for two weeks before and on the day.

    Run 2: When is mom's birthday?


D.Search for 'Python asyncio best practices', read the top 3 results,
and give me a short numbered list of the advice they agree on.


# Architecture

The architecture is described below;

Required.

1. Four code modules with clear separation of concerns: memory.py, perception.py, decision.py, action.py. Plus an agent6.py (or any name) that wires them together in a loop. Plus a schemas.py containing the Pydantic models. Plus the MCP server from earlier sessions.

2. All four target queries must produce correct final answers. The expected answers and iteration counts are documented above. Queries that exceed twice the expected iteration count are not considered passing; tune the prompts and the contracts until convergence is within bounds.

3. Memory must persist across runs in a file under state/. Query C requires the durable-memory behaviour: run 1 records the fact, run 2 reads it.

4. The four cognitive layers must each be backed by typed Pydantic contracts on their inputs and outputs. No free-form dict passing between roles. No regex on LLM output.

The LLM gateway V3 must be the substrate for every LLM call. No direct calls to provider SDKs.

The state/ directory must be cleanable between assignment attempts.

# Constraints.

1. Pydantic v2 on every boundary.
2. uv for Python dependency management and execution. No manual virtualenv activation.
3. MCP server stdio transport for tool calls. No reimplementing tool dispatch.
4. No third-party agentic frameworks (LangGraph, LangChain, CrewAI). The architecture and the contracts are the assignment.