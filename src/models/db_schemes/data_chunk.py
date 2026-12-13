
from typing import Optional

from bson.objectid import ObjectId
from pydantic import BaseModel, ConfigDict, Field, field_validator


class DataChunk(BaseModel):
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True,
    )

    id: Optional[ObjectId] = Field(None, alias="_id")
    chunk_text: str = Field(
        ...,
        min_length=1,
        description="Text content of the data chunk",
    )
    chunk_metadata: dict = Field(
        ...,
        description="Metadata for the data chunk",
    )
    chunk_order: int = Field(
        ...,
        description="Order of the data chunk",
        gt=0
    )
    chunk_project_id: ObjectId
    chunk_asset_id: ObjectId

    @classmethod
    def get_indexes(cls):
        return [
            {
                "key": [
                    ("chunk_project_id", 1),
                    ("chunk_asset_id", 1),
                    ("chunk_order", 1),
                    ("_id", 1)
                ],
                "name": "chunk_project_asset_order_id",
                "unique": False
            }
        ]


class RetrievedDocument(BaseModel):
    text: str
    score: float
