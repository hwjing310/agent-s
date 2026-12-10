from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Empty(InputModel):
    pass


class Query(InputModel):
    query: str = Field(min_length=1, max_length=200)


class OrderRef(InputModel):
    order_id: str = Field(pattern=r"^[A-Z0-9-]{1,32}$")


class RequestRef(InputModel):
    request_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class ReturnArgs(OrderRef):
    reason: Literal["defect", "unwanted"]
    summary: str = Field(min_length=1, max_length=500)


class HandoffArgs(InputModel):
    summary: str = Field(min_length=1, max_length=500)
    order_id: str = Field(default="", pattern=r"^$|^[A-Z0-9-]{1,32}$")


class DraftInput(InputModel):
    kind: Literal["return", "handoff"]
    order_id: str = Field(default="", pattern=r"^$|^[A-Z0-9-]{1,32}$")
    reason: Literal["", "defect", "unwanted"] = ""
    summary: str = Field(min_length=1, max_length=500)
