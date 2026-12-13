
from pydantic import BaseModel, Field
from typing import Optional


class PushRequest(BaseModel):
    do_reset: int = Field(default=0, ge=0, le=1)


class SearchRequest(BaseModel):
    text: str
    limit: Optional[int] = Field(default=20, ge=1, le=100)
