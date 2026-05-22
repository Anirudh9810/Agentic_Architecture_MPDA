from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from schemas import MemoryItem, ToolCall
from llm_gatewayV3.client import LLM
from llm_gatewayV3.schemas import ResponseFormat

STATE_PATH = Path(__file__).parent / "state" / "memory.json"
STATE_PATH.parent.mkdir(parents=True, exist_ok=True)

_llm = LLM()

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "is", "was", "are", "were", "be", "been", "being", "have", "has", "had", "do",
    "does", "did", "will", "would", "could", "should", "may", "might", "i", "me",
    "my", "you", "your", "we", "our", "they", "their", "it", "its", "what", "when",
    "where", "who", "how", "tell", "give", "find", "get", "show", "please",
}

_CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["fact", "preference", "tool_outcome", "scratchpad"]},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "descriptor": {"type": "string"},
        "value": {"type": "object"},
        "confidence": {"type": "number"},
    },
    "required": ["kind", "keywords", "descriptor", "value", "confidence"],
}


def _load() -> list[MemoryItem]:
    if not STATE_PATH.exists():
        return []
    try:
        raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return [MemoryItem(**r) for r in raw]
    except Exception:
        return []


def _save(items: list[MemoryItem]) -> None:
    STATE_PATH.write_text(
        json.dumps([i.model_dump() for i in items], indent=2, default=str),
        encoding="utf-8",
    )


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {t for t in tokens if t not in STOPWORDS and len(t) > 1}


def remember(raw_text: str, source: str, run_id: str, goal_id: str | None = None) -> MemoryItem:
    resp = _llm.chat(
        system=(
            "You are a memory classifier. Given free-form text, extract a structured memory item. "
            "Choose kind: 'fact' for durable truths/dates/entities, 'preference' for user preferences, "
            "'scratchpad' for temporary working notes, 'tool_outcome' only if explicitly a tool result. "
            "keywords: 5-10 lowercase searchable tokens. "
            "value: structured dict with relevant fields (entity, attribute, value for facts). "
            "descriptor: one short human-readable line under 80 chars. "
            "confidence: 0.0-1.0."
        ),
        prompt=f"Classify this text into a memory item:\n\n{raw_text}",
        provider="g",
        auto_route="memory",
        response_format=ResponseFormat(
            type="json_schema",
            schema_=_CLASSIFY_SCHEMA,
            name="memory_classify",
            strict=False,
        ).model_dump(by_alias=True),
        max_tokens=512,
        temperature=0.0,
    )

    parsed = resp.get("parsed") or {}
    if not parsed:
        try:
            parsed = json.loads(resp.get("text", "{}"))
        except Exception:
            parsed = {}

    item = MemoryItem(
        id=uuid.uuid4().hex,
        kind=parsed.get("kind", "scratchpad"),
        keywords=parsed.get("keywords", list(_tokenize(raw_text))[:8]),
        descriptor=parsed.get("descriptor", raw_text[:80]),
        value=parsed.get("value", {"raw": raw_text}),
        confidence=float(parsed.get("confidence", 0.8)),
        source=source,
        run_id=run_id,
        goal_id=goal_id,
    )
    items = _load()
    items.append(item)
    _save(items)
    return item


def record_outcome(
    tool_call: ToolCall,
    result_text: str,
    artifact_id: str | None,
    run_id: str,
    goal_id: str | None,
) -> MemoryItem:
    arg_tokens = []
    for v in tool_call.arguments.values():
        arg_tokens.extend(re.findall(r"[a-z0-9]+", str(v).lower()))
    keywords = list({tool_call.name} | set(arg_tokens[:6]))

    args_preview = ", ".join(
        f"{k}={str(v)[:40]}" for k, v in list(tool_call.arguments.items())[:2]
    )
    result_preview = result_text[:80].replace("\n", " ")
    descriptor = f"{tool_call.name}({args_preview}) → {result_preview}"

    item = MemoryItem(
        id=uuid.uuid4().hex,
        kind="tool_outcome",
        keywords=keywords,
        descriptor=descriptor,
        value={
            "tool": tool_call.name,
            "arguments": tool_call.arguments,
            "result_preview": result_text[:200],
        },
        artifact_id=artifact_id,
        source="action",
        run_id=run_id,
        goal_id=goal_id,
        confidence=1.0,
    )
    items = _load()
    items.append(item)
    _save(items)
    return item


def read(
    query: str,
    history: list[dict],
    kinds: list[str] | None = None,
    top_k: int = 8,
) -> list[MemoryItem]:
    items = _load()
    if kinds:
        items = [i for i in items if i.kind in kinds]
    if not items:
        return []

    query_tokens = _tokenize(query)
    if history:
        last = history[-1]
        query_tokens |= _tokenize(
            str(last.get("text", "")) + " " + str(last.get("result_descriptor", ""))
        )

    scored = []
    for item in items:
        item_tokens = set(item.keywords) | _tokenize(item.descriptor)
        score = len(query_tokens & item_tokens)
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def filter_items(
    kinds: list[str] | None = None,
    goal_id: str | None = None,
    recent: int | None = None,
) -> list[MemoryItem]:
    items = _load()
    if kinds:
        items = [i for i in items if i.kind in kinds]
    if goal_id:
        items = [i for i in items if i.goal_id == goal_id]
    if recent:
        items = items[-recent:]
    return items


def relevant(
    query: str,
    kinds: list[str] | None = None,
    top_k: int = 5,
) -> list[MemoryItem]:
    candidates = filter_items(kinds=kinds)
    if not candidates:
        return []
    if len(candidates) <= top_k:
        return candidates

    listing = "\n".join(
        f"[{i}] {c.descriptor} (kind={c.kind})"
        for i, c in enumerate(candidates)
    )
    resp = _llm.chat(
        system=(
            "You are a relevance ranker. Given a query and a list of memory items, "
            "return the indices of the most relevant items as a JSON array of integers."
        ),
        prompt=f"Query: {query}\n\nMemory items:\n{listing}\n\nReturn top {top_k} indices as JSON array.",
        auto_route="memory",
        response_format=ResponseFormat(
            type="json_schema",
            schema_={"type": "array", "items": {"type": "integer"}},
            name="ranked_indices",
            strict=False,
        ).model_dump(by_alias=True),
        max_tokens=128,
        temperature=0.0,
    )
    try:
        parsed = resp.get("parsed") or json.loads(resp.get("text", "[]"))
        indices = [int(i) for i in parsed if 0 <= int(i) < len(candidates)]
        return [candidates[i] for i in indices[:top_k]]
    except Exception:
        return candidates[:top_k]
