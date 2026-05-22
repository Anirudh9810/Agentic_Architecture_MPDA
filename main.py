import asyncio
import sys

import agent6

QUERIES = {
    "A": (
        "Fetch https://en.wikipedia.org/wiki/Claude_Shannon and tell me his "
        "birth date, death date, and three key contributions to information theory."
    ),
    "B": (
        "Find 3 family-friendly things to do in Tokyo this weekend. "
        "Check Saturday's weather forecast there and tell me which one is most appropriate."
    ),
    "C1": "My mom's birthday is 15 May 2026. Remember that and give me a calendar reminder for two weeks before and on the day.",
    "C2": "When is mom's birthday?",
    "D": (
        "Search for 'Python asyncio best practices', read the top 3 results, "
        "and give me a short numbered list of the advice they agree on."
    ),
}


async def run_query(label: str, query: str) -> None:
    print(f"\n{'='*60}")
    print(f"Query {label}: {query[:80]}...")
    print("=" * 60)
    result = await agent6.run(query)
    print(f"\nAnswer:\n{result}\n")


async def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else None
    if label and label in QUERIES:
        await run_query(label, QUERIES[label])
    else:
        for lbl, q in QUERIES.items():
            await run_query(lbl, q)


if __name__ == "__main__":
    asyncio.run(main())
