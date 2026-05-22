from __future__ import annotations

# ANSI colors
_R = "\033[0m"
_BOLD = "\033[1m"
_CYAN = "\033[96m"
_YELLOW = "\033[93m"
_GREEN = "\033[92m"
_MAGENTA = "\033[95m"
_BLUE = "\033[94m"
_DIM = "\033[2m"


def header(query: str) -> None:
    print(f"\n{_BOLD}{'─'*60}{_R}")
    print(f"{_BOLD}  QUERY:{_R} {query}")
    print(f"{_BOLD}{'─'*60}{_R}\n")


def iteration(it: int) -> None:
    print(f"\n{_BOLD}{_CYAN}┌─ Iteration {it} {'─'*40}{_R}")


def perception_goals(goals: list) -> None:
    print(f"{_CYAN}│  [PERCEPTION] Goals:{_R}")
    for i, g in enumerate(goals):
        status = f"{_GREEN}✔ done{_R}" if g.done else f"{_YELLOW}○ todo{_R}"
        print(f"{_CYAN}│{_R}    [{i}] {status}  {g.text}")


def perception_all_done() -> None:
    print(f"{_CYAN}│  [PERCEPTION]{_R} {_GREEN}{_BOLD}All goals satisfied ✔{_R}")


def decision_working(goal_text: str) -> None:
    print(f"{_BLUE}│  [DECISION]{_R}  Working on → {_BOLD}{goal_text}{_R}")


def decision_tool(tool_name: str, args: dict) -> None:
    arg_str = ", ".join(f"{k}={repr(v)[:60]}" for k, v in args.items())
    print(f"{_BLUE}│  [DECISION]{_R}  → tool call: {_BOLD}{tool_name}{_R}({arg_str})")


def action_result(tool_name: str, result: str, art_id: str | None) -> None:
    short = result[:120].replace("\n", " ")
    art = f"  {_DIM}[artifact: {art_id}]{_R}" if art_id else ""
    print(f"{_MAGENTA}│  [ACTION]{_R}    {tool_name} result: {short}…{art}")


def goal_done(goal_text: str) -> None:
    print(f"{_GREEN}│  [PERCEPTION]{_R} {_GREEN}{_BOLD}✔ GOAL DONE:{_R} {goal_text}")


def answer_ready() -> None:
    print(f"\n{_BOLD}{'─'*60}{_R}")
    print(f"{_BOLD}{_GREEN}  ANSWER READY{_R}")
    print(f"{_BOLD}{'─'*60}{_R}\n")
