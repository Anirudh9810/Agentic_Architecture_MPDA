from __future__ import annotations

from mcp import ClientSession
from mcp.types import TextContent

from artifact import artifacts
from schemas import ToolCall

ARTIFACT_THRESHOLD_BYTES = 4096


async def execute(
    session: ClientSession,
    tool_call: ToolCall,
) -> tuple[str, str | None]:
    # Guard: artifact handles are not valid MCP arguments
    for v in tool_call.arguments.values():
        if isinstance(v, str) and v.startswith("art:"):
            return (
                f"Error: artifact handle '{v}' passed as argument to {tool_call.name}. "
                "Artifact handles are not paths or URLs. Read the bytes from ATTACHED ARTIFACTS instead.",
                None,
            )

    result = await session.call_tool(tool_call.name, arguments=tool_call.arguments)

    # Collapse content blocks to a single string
    parts = []
    for block in (result.content or []):
        if isinstance(block, TextContent):
            parts.append(block.text)
        elif isinstance(block, dict):
            parts.append(block.get("text", str(block)))
        else:
            parts.append(str(block))
    text = "\n".join(parts)

    blob = text.encode("utf-8")
    if len(blob) > ARTIFACT_THRESHOLD_BYTES:
        args_preview = ", ".join(
            f"{k}={str(v)[:30]}" for k, v in list(tool_call.arguments.items())[:2]
        )
        descriptor = f"{tool_call.name}({args_preview})"
        art_id = artifacts.put(
            blob,
            content_type="text/plain",
            source=tool_call.name,
            descriptor=descriptor,
        )
        return (
            f"[artifact {art_id}, {len(blob)} bytes] preview: {text[:200]}",
            art_id,
        )

    return text, None
