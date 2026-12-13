
import logging

from .BaseDataModel import BaseDataModel
from .db_schemes import DataChunk
from .enums.DataBaseEnum import DataBaseEnum

from bson.objectid import ObjectId
from pymongo import InsertOne


logger = logging.getLogger(__name__)


class ChunkModel(BaseDataModel):

    def __init__(self, db_client: object):
        super().__init__(db_client=db_client)

        self.collection = self.db_client[
            DataBaseEnum.COLLECTION_CHUNK_NAME.value
        ]

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client=db_client)
        await instance.init_collection()
        return instance

    async def init_collection(self):
        collection_name = DataBaseEnum.COLLECTION_CHUNK_NAME.value

        all_collections = await self.db_client.list_collection_names()

        if collection_name not in all_collections:
            await self.db_client.create_collection(collection_name)

        self.collection = self.db_client[collection_name]

        indexes = DataChunk.get_indexes()

        for index in indexes:
            await self.collection.create_index(
                index["key"],
                name=index["name"],
                unique=index["unique"]
            )

    async def create_chunk(self, chunk: DataChunk):
        result = await self.collection.insert_one(
            chunk.dict(by_alias=True)
        )

        chunk.id = result.inserted_id

        return chunk

    async def get_chunk(self, chunk_id: str):
        chunk = await self.collection.find_one(
            {"_id": ObjectId(chunk_id)}
        )

        if chunk is None:
            return None

        return DataChunk(**chunk)

    async def insert_many_chunks(
        self,
        chunks: list,
        batch_size: int = 100
    ):
        if not chunks:
            return 0

        if batch_size <= 0:
            raise ValueError(
                "batch_size must be greater than zero"
            )

        if any(
            not isinstance(chunk, DataChunk)
            for chunk in chunks
        ):
            raise TypeError(
                "All items must be DataChunk instances"
            )

        inserted_ids = []

        try:
            for chunk in chunks:
                # Generate fresh IDs for this insertion operation.
                chunk.id = ObjectId()

            inserted_ids = [
                chunk.id for chunk in chunks
            ]

            for i in range(0, len(chunks), batch_size):
                batch = chunks[i:i + batch_size]

                operations = [
                    InsertOne(
                        chunk.dict(by_alias=True)
                    )
                    for chunk in batch
                ]

                await self.collection.bulk_write(
                    operations,
                    ordered=True
                )

                logger.info(
                    "Inserted chunk batch %s (%s records)",
                    (i // batch_size) + 1,
                    len(batch)
                )

            logger.info(
                "Successfully inserted %s chunks",
                len(chunks)
            )

            return len(chunks)

        except Exception as exc:
            logger.exception(
                "Chunk insertion failed. "
                "Attempting to rollback inserted chunks."
            )

            if inserted_ids:
                try:
                    rollback_result = await self.collection.delete_many(
                        {
                            "_id": {
                                "$in": inserted_ids
                            }
                        }
                    )

                    logger.warning(
                        "Chunk insertion rollback completed. "
                        "Deleted %s records.",
                        rollback_result.deleted_count
                    )

                except Exception as rollback_error:
                    logger.exception(
                        "CRITICAL: Chunk insertion rollback failed. "
                        "Manual database inspection may be required."
                    )

                    raise RuntimeError(
                        "Chunk insertion failed and rollback also failed."
                    ) from rollback_error

            raise RuntimeError(
                "Failed to insert chunks. "
                "The insertion operation was rolled back."
            ) from exc

    async def get_chunks_by_asset_ids(
        self,
        project_id: ObjectId,
        asset_ids: list
    ):
        """
        Retrieve existing chunks for specific assets in a project.
        This allows replacing selected assets without affecting
        chunks belonging to other assets.
        """

        if not asset_ids:
            return []

        if any(
            not isinstance(asset_id, ObjectId)
            for asset_id in asset_ids
        ):
            raise TypeError(
                "All asset_ids must be ObjectId instances"
            )

        records = await self.collection.find(
            {
                "chunk_project_id": project_id,
                "chunk_asset_id": {
                    "$in": asset_ids
                }
            }
        ).sort([
            ("chunk_asset_id", 1),
            ("chunk_order", 1),
            ("_id", 1)
        ]).to_list(length=None)

        return [
            DataChunk(**record)
            for record in records
        ]

    async def delete_chunks_by_ids(
        self,
        chunk_ids: list
    ):
        """
        Delete only the chunks whose IDs are provided.
        """

        if not chunk_ids:
            return 0

        if any(
            not isinstance(chunk_id, ObjectId)
            for chunk_id in chunk_ids
        ):
            raise TypeError(
                "All chunk_ids must be ObjectId instances"
            )

        result = await self.collection.delete_many(
            {
                "_id": {
                    "$in": chunk_ids
                }
            }
        )

        logger.info(
            "Deleted %s chunks by IDs",
            result.deleted_count
        )

        return result.deleted_count

    async def delete_chunks_by_project_id(
        self,
        project_id: ObjectId
    ):
        result = await self.collection.delete_many(
            {
                "chunk_project_id": project_id
            }
        )

        return result.deleted_count

    async def get_project_cunks(
        self,
        project_id: ObjectId,
        page_no: int = 1,
        page_size: int = 50
    ):
        if page_no < 1 or page_size < 1:
            raise ValueError(
                "page_no and page_size must be greater than zero"
            )

        records = await self.collection.find(
            {
                "chunk_project_id": project_id
            }
        ).sort([
            ("chunk_asset_id", 1),
            ("chunk_order", 1),
            ("_id", 1)
        ]).skip(
            (page_no - 1) * page_size
        ).limit(
            page_size
        ).to_list(length=None)

        return [
            DataChunk(**record)
            for record in records
        ]
