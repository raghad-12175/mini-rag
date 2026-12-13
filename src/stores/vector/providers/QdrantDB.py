
import logging
import math
import uuid
from typing import List

from qdrant_client import models, QdrantClient

from ..VectorDBInterface import VectorDBInterface
from ..VectorDBEnums import DistanceMethodEnums
from models.db_schemes import RetrievedDocument


class QdrantDb(VectorDBInterface):

    def __init__(self, db_path: str, distance_methode: str):

        self.client = None
        self.db_path = db_path
        self.distance_methode = None

        if distance_methode == DistanceMethodEnums.COSINE.value:
            self.distance_methode = models.Distance.COSINE

        elif distance_methode == DistanceMethodEnums.DOT.value:
            self.distance_methode = models.Distance.DOT

        self.logger = logging.getLogger(__name__)

    def connect(self):
        try:
            self.client = QdrantClient(path=self.db_path)
            self.logger.info("Connected to Qdrant successfully")
            return True

        except Exception:
            self.logger.exception("Failed to connect to Qdrant")
            self.client = None
            return False

    def disconnect(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                self.logger.exception("Error while disconnecting Qdrant")
            finally:
                self.client = None

    def is_collection_existed(self, collection_name: str) -> bool:
        if self.client is None:
            return False

        try:
            return self.client.collection_exists(
                collection_name=collection_name
            )
        except Exception:
            self.logger.exception(
                "Failed to check collection '%s'",
                collection_name
            )
            return False

    def list_all_collections(self) -> List:
        if self.client is None:
            return []

        try:
            return self.client.get_collections()
        except Exception:
            self.logger.exception("Failed to list Qdrant collections")
            return []

    def get_collection_info(self, collection_name: str) -> dict:
        if not self.is_collection_existed(collection_name):
            return {}

        try:
            return self.client.get_collection(
                collection_name=collection_name
            )
        except Exception:
            self.logger.exception(
                "Failed to get collection info: %s",
                collection_name
            )
            return {}

    def delete_collection(self, collection_name: str):
        if self.client is None:
            self.logger.error("Qdrant client is not connected")
            return False

        if not self.is_collection_existed(collection_name):
            return False

        try:
            return self.client.delete_collection(
                collection_name=collection_name
            )
        except Exception:
            self.logger.exception(
                "Failed to delete collection '%s'",
                collection_name
            )
            return False

    def delete_points_by_ids(
        self,
        collection_name: str,
        record_ids: List[str]
    ):
        if self.client is None:
            self.logger.error("Qdrant client is not connected")
            return False

        if not self.is_collection_existed(collection_name):
            self.logger.error(
                "Collection '%s' does not exist",
                collection_name
            )
            return False

        if not record_ids:
            self.logger.warning("No record IDs provided for deletion")
            return True

        if any(
            not isinstance(record_id, str) or not record_id.strip()
            for record_id in record_ids
        ):
            self.logger.error("Invalid record IDs provided")
            return False

        if len(set(record_ids)) != len(record_ids):
            self.logger.error("Duplicate record IDs provided")
            return False

        try:
            self.client.delete(
                collection_name=collection_name,
                points_selector=models.PointIdsList(
                    points=record_ids
                ),
                wait=True
            )

            self.logger.info(
                "Successfully deleted %s points from '%s'",
                len(record_ids),
                collection_name
            )

            return True

        except Exception:
            self.logger.exception(
                "Failed to delete points from collection '%s'",
                collection_name
            )
            return False

    def create_collection(
        self,
        collection_name: str,
        embedding_size: int,
        do_reset: bool = False
    ):

        if self.client is None:
            self.logger.error("Qdrant client is not connected")
            return False

        if self.distance_methode is None:
            self.logger.error("Invalid vector distance method")
            return False

        if not isinstance(embedding_size, int) or embedding_size <= 0:
            self.logger.error("Embedding size must be a positive integer")
            return False

        if do_reset:
            if self.is_collection_existed(collection_name):
                if not self.delete_collection(collection_name):
                    self.logger.error(
                        "Could not reset collection '%s'",
                        collection_name
                    )
                    return False

        if self.is_collection_existed(collection_name):
            return False

        try:
            self.client.create_collection(
                collection_name=collection_name,
                vectors_config=models.VectorParams(
                    size=embedding_size,
                    distance=self.distance_methode
                )
            )

            self.logger.info(
                "Created collection '%s'",
                collection_name
            )
            return True

        except Exception:
            self.logger.exception(
                "Failed to create collection '%s'",
                collection_name
            )
            return False

    @staticmethod
    def _is_valid_vector(vector):
        if not isinstance(vector, (list, tuple)) or not vector:
            return False

        try:
            return all(
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(float(value))
                for value in vector
            )
        except (TypeError, ValueError, OverflowError):
            return False

    def insert_one(
        self,
        collection_name: str,
        text: str,
        vector: list,
        metadata: dict = None,
        record_id: str = None
    ):

        if self.client is None:
            self.logger.error("Qdrant client is not connected")
            return False

        if not self.is_collection_existed(collection_name):
            self.logger.error(
                "Collection '%s' does not exist",
                collection_name
            )
            return False

        if not isinstance(text, str) or not text.strip():
            self.logger.error("Cannot insert empty text")
            return False

        if not self._is_valid_vector(vector):
            self.logger.error("Invalid vector")
            return False

        if record_id is None:
            record_id = str(uuid.uuid4())

        if not isinstance(record_id, str) or not record_id.strip():
            self.logger.error("Invalid record ID")
            return False

        try:
            self.client.upsert(
                collection_name=collection_name,
                points=[
                    models.PointStruct(
                        id=record_id,
                        vector=vector,
                        payload={
                            "text": text,
                            "metadata": metadata
                        }
                    )
                ],
                wait=True
            )

            return True

        except Exception:
            self.logger.exception("Error while inserting record")
            return False

    def insert_many(
        self,
        collection_name: str,
        texts: List[str],
        vectors: list,
        metadata: list = None,
        record_ids: list = None,
        batch_size: int = 50
    ):

        if self.client is None:
            self.logger.error("Qdrant client is not connected")
            return False

        if not self.is_collection_existed(collection_name):
            self.logger.error(
                "Collection '%s' does not exist",
                collection_name
            )
            return False

        if not isinstance(batch_size, int) or batch_size <= 0:
            self.logger.error("batch_size must be a positive integer")
            return False

        if not texts:
            self.logger.warning("No texts provided for insertion")
            return False

        if metadata is None:
            metadata = [None] * len(texts)

        if record_ids is None:
            record_ids = [
                str(uuid.uuid4()) for _ in range(len(texts))
            ]

        if not (
            len(texts) == len(vectors) ==
            len(metadata) == len(record_ids)
        ):
            self.logger.error(
                "Texts, vectors, metadata and record_ids "
                "must have matching lengths"
            )
            return False

        if any(
            not isinstance(text, str) or not text.strip()
            for text in texts
        ):
            self.logger.error("Empty or invalid text detected")
            return False

        if any(
            not self._is_valid_vector(vector)
            for vector in vectors
        ):
            self.logger.error("Invalid or empty vectors detected")
            return False

        if any(
            not isinstance(record_id, str) or not record_id.strip()
            for record_id in record_ids
        ):
            self.logger.error("Invalid record IDs detected")
            return False

        if len(set(record_ids)) != len(record_ids):
            self.logger.error("Duplicate record IDs detected")
            return False

        # Save existing points before upserting.
        # This allows rollback without losing previously stored vectors.
        try:
            previous_points = self.client.retrieve(
                collection_name=collection_name,
                ids=record_ids,
                with_payload=True,
                with_vectors=True
            )

        except Exception:
            self.logger.exception(
                "Could not snapshot existing points before insertion. "
                "Aborting without modifying the collection."
            )
            return False

        inserted_record_ids = []

        for i in range(0, len(texts), batch_size):

            batch_end = min(i + batch_size, len(texts))

            batch_records = [
                models.PointStruct(
                    id=record_ids[x],
                    vector=vectors[x],
                    payload={
                        "text": texts[x],
                        "metadata": metadata[x]
                    }
                )
                for x in range(i, batch_end)
            ]

            try:
                self.client.upsert(
                    collection_name=collection_name,
                    points=batch_records,
                    wait=True
                )

                inserted_record_ids.extend(
                    record_ids[i:batch_end]
                )

                self.logger.info(
                    "Inserted batch %s (%s records)",
                    i // batch_size + 1,
                    len(batch_records)
                )

            except Exception:
                self.logger.exception(
                    "Failed to insert batch starting at index %s",
                    i
                )

                # Remove all points touched by this operation.
                rollback_delete_success = self.delete_points_by_ids(
                    collection_name=collection_name,
                    record_ids=record_ids
                )

                # Restore points that existed before this operation.
                rollback_restore_success = True

                if previous_points:
                    try:
                        self.client.upsert(
                            collection_name=collection_name,
                            points=[
                                models.PointStruct(
                                    id=point.id,
                                    vector=point.vector,
                                    payload=point.payload
                                )
                                for point in previous_points
                            ],
                            wait=True
                        )

                    except Exception:
                        rollback_restore_success = False
                        self.logger.exception(
                            "Failed to restore previous Qdrant points "
                            "after insertion failure."
                        )

                if not rollback_delete_success or not rollback_restore_success:
                    self.logger.critical(
                        "Rollback was not fully successful for '%s'. "
                        "Manual consistency verification is required.",
                        collection_name
                    )

                else:
                    self.logger.info(
                        "Rollback completed. Previous points restored."
                    )

                return False

        self.logger.info(
            "Successfully upserted %s records into '%s'",
            len(texts),
            collection_name
        )

        return True

    def search_by_vector(
        self,
        collection_name: str,
        vector: list,
        limit: int
    ):

        if self.client is None:
            self.logger.error("Qdrant client is not connected")
            return None

        if not self.is_collection_existed(collection_name):
            self.logger.error(
                "Collection '%s' does not exist",
                collection_name
            )
            return None

        if (
            not self._is_valid_vector(vector)
            or not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit <= 0
        ):
            self.logger.error("Invalid vector or search limit")
            return None

        try:
            results = self.client.search(
                collection_name=collection_name,
                query_vector=vector,
                limit=limit
            )

            documents = []

            for result in results:
                if not result.payload:
                    continue

                text = result.payload.get("text")

                if not isinstance(text, str) or not text.strip():
                    continue

                documents.append(
                    RetrievedDocument(
                        text=text,
                        score=float(result.score)
                    )
                )

            return documents

        except Exception:
            self.logger.exception(
                "Search failed in collection '%s'",
                collection_name
            )
            return None
