from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict
class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(min_length=1,max_length=128)
    conversation_id: str = Field(min_length=1,max_length=128)
    sequence: int = Field(ge=1)
    event_type: Literal["user_message","agent_message","tool_call","tool_result","system_event"]
    actor: Literal["user","agent","tool","system"]
    text: str = Field(default="",max_length=12000)
    metadata: dict[str,Any] = Field(default_factory=dict)
