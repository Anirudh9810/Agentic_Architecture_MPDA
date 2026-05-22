from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from datetime import datetime, timezone

# Re-export the gateway's ToolCall so all agent modules use one definition.
from llm_gatewayV3.schemas import ToolCall  # noqa: F401


class MemoryItem(BaseModel):
    id: str
    kind: Literal["fact", "preference", "tool_outcome", "scratchpad"]
    keywords: list[str]
    descriptor: str             # one short human-readable line
    value: dict[str, Any]       # structured payload; shape varies by kind
    artifact_id: Optional[str] = None   # handle into the artifact store
    source: str
    run_id: str
    goal_id: Optional[str] = None
    confidence: float = 1.0
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class Artifact(BaseModel):
    art_id: str                 # "art:<sha256-prefix>"
    content_type: str
    size_bytes: int
    source: str
    descriptor: str
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class Goal(BaseModel):
    id: str
    text: str                   # short imperative description
    done: bool = False
    attach_artifact_id: Optional[str] = None


class Observation(BaseModel):
    goals: list[Goal]

    @property
    def all_done(self) -> bool:
        return bool(self.goals) and all(g.done for g in self.goals)

    def next_unfinished(self) -> Goal:
        for g in self.goals:
            if not g.done:
                return g
        raise ValueError("All goals are already done")


class DecisionOutput(BaseModel):
    is_answer: bool
    answer: Optional[str] = None
    tool_call: Optional[ToolCall] = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "DecisionOutput":
        if self.is_answer and not self.answer:
            raise ValueError("is_answer=True requires answer to be set")
        if not self.is_answer and not self.tool_call:
            raise ValueError("is_answer=False requires tool_call to be set")
        return self
