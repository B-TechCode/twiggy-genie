from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=160)


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class OrderApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: str = Field(min_length=32, max_length=64)
    approved: StrictBool


class MessageStartData(BaseModel):
    conversation_id: str
    correlation_id: str


class MessageDeltaData(BaseModel):
    delta: str


class ToolCallStartedData(BaseModel):
    tool: str
    arguments: dict[str, Any]
    call_id: str | None = None


class ToolCallCompletedData(BaseModel):
    tool: str
    result: dict[str, Any]
    latency_ms: float | None = None
    call_id: str | None = None


class ToolCallFailedData(BaseModel):
    tool: str
    error: dict[str, Any]
    latency_ms: float | None = None
    call_id: str | None = None


class RestrictionRefusalData(BaseModel):
    code: Literal["ALLERGEN_RESTRICTION"]
    allergen: str


class ClarificationRequiredData(BaseModel):
    question: str


class ApprovalRequiredData(BaseModel):
    approval_id: str
    items: list[dict[str, Any]]
    total: str
    delivery_address: str
    estimated_delivery_minutes: int
    estimated_delivery_at: str
    confirmation_expires_at: str
    requires_second_approval: bool
    estimated_delivery_at_local: str | None = None
    allergen_note: str | None = None


class CartUpdatedData(BaseModel):
    tool: str
    result: dict[str, Any]
    allergen_note: str | None = None


class OrderPlacedData(BaseModel):
    order: dict[str, Any]
    reconciled: bool


class ErrorData(BaseModel):
    code: str
    message: str
    correlation_id: str
    details: dict[str, str] | None = None


class DoneData(BaseModel):
    correlation_id: str
    status: Literal["completed", "error"]


class ChatEvent(BaseModel):
    event: Literal[
        "message_start",
        "message_delta",
        "tool_call_started",
        "tool_call_completed",
        "tool_call_failed",
        "restriction_refusal",
        "clarification_required",
        "approval_required",
        "cart_updated",
        "order_placed",
        "error",
        "done",
    ]
    data: (
        MessageStartData
        | MessageDeltaData
        | ToolCallStartedData
        | ToolCallCompletedData
        | ToolCallFailedData
        | RestrictionRefusalData
        | ClarificationRequiredData
        | ApprovalRequiredData
        | CartUpdatedData
        | OrderPlacedData
        | ErrorData
        | DoneData
    )


EVENT_DATA_MODELS = {
    "message_start": MessageStartData,
    "message_delta": MessageDeltaData,
    "tool_call_started": ToolCallStartedData,
    "tool_call_completed": ToolCallCompletedData,
    "tool_call_failed": ToolCallFailedData,
    "restriction_refusal": RestrictionRefusalData,
    "clarification_required": ClarificationRequiredData,
    "approval_required": ApprovalRequiredData,
    "cart_updated": CartUpdatedData,
    "order_placed": OrderPlacedData,
    "error": ErrorData,
    "done": DoneData,
}
