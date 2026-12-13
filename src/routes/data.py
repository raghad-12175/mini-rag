
import os
import logging
import aiofiles
import uuid

from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    status,
    File,
    Request
)
from fastapi.responses import JSONResponse

from helpers.config import Settings, get_settings
from controller import DataController, ProjectController, ProcessController
from models import ResponseSignal
from models.projectModel import ProjectModel
from models.chunkModel import ChunkModel
from models.db_schemes import DataChunk, Asset
from models.assetModel import AssetModel
from models.enums.AssetTypeEnum import AssetTypeEnum
from .schemas.data import ProcessRequest


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


data_router = APIRouter(
    prefix="/api/v1/data",
    tags=["api_v1", "data"]
)


@data_router.post("/upload/{project_id}")
async def upload_data(
    request: Request,
    project_id: str,
    file: UploadFile = File(...),
    app_settings: Settings = Depends(get_settings)
):
    project_model = await ProjectModel.create_instance(
        db_client=request.app.db_client
    )

    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )

    data_controller = DataController()

    is_valid, result_signal = data_controller.validate_aploaded_file(
        file=file
    )

    if not is_valid:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"signal": result_signal}
        )

    project_dir_path = ProjectController().get_project_path(
        project_id=project_id
    )

    file_path, file_id = data_controller.generate_unique_filenpath(
        orig_file_name=file.filename,
        project_id=project_id
    )

    try:
        async with aiofiles.open(file_path, "wb") as f:
            while chunk := await file.read(
                app_settings.FILE_DEFAULT_CHUNCK_SIZE
            ):
                await f.write(chunk)

    except Exception as e:
        logger.exception(
            "Error occurred while uploading file %s: %s",
            file_id,
            e
        )

        if os.path.exists(file_path):
            os.remove(file_path)

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "signal": ResponseSignal.FILE_UPLOAD_FAILED.value
            }
        )

    finally:
        await file.close()

    try:
        asset_model = await AssetModel.create_instance(
            db_client=request.app.db_client
        )

        asset_resource = Asset(
            asset_name=file_id,
            asset_project_id=project.id,
            asset_type=AssetTypeEnum.FILE,
            asset_size=os.path.getsize(file_path)
        )

        asset_record = await asset_model.create_asset(
            asset=asset_resource
        )

        asset_record_dict = asset_record.model_dump(by_alias=True)

        if asset_record_dict.get("_id") is not None:
            asset_record_dict["_id"] = str(
                asset_record_dict["_id"]
            )

        asset_record_dict["asset_project_id"] = str(
            asset_record_dict["asset_project_id"]
        )

        asset_record_dict["asset_pushed_at"] = (
            asset_record_dict["asset_pushed_at"].isoformat()
        )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "signal": ResponseSignal.FILE_UPLOAD_SUCCESS.value,
                "file_id": asset_record_dict
            }
        )

    except Exception as e:
        logger.exception(
            "Error occurred while saving asset metadata: %s",
            e
        )

        if os.path.exists(file_path):
            os.remove(file_path)

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "signal": ResponseSignal.FILE_UPLOAD_FAILED.value
            }
        )


@data_router.post("/process/{project_id}")
async def process_endpoint(
    request: Request,
    project_id: str,
    process_request: ProcessRequest,
    app_settings: Settings = Depends(get_settings)
):
    chunk_size = process_request.chunk_size
    overlap_size = process_request.overlap_size
    do_reset = process_request.do_reset

    project_model = await ProjectModel.create_instance(
        db_client=request.app.db_client
    )

    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )

    asset_model = await AssetModel.create_instance(
        db_client=request.app.db_client
    )

    if process_request.file_id:
        asset_record = await asset_model.get_asset_record(
            asset_project_id=project.id,
            asset_name=process_request.file_id
        )

        if asset_record is None:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.FILE_ID_ERROR.value
                }
            )

        project_files_ids = {
            asset_record.id: asset_record.asset_name
        }

    else:
        project_files = await asset_model.get_all_project_assets(
            asset_project_id=project.id,
            asset_type=AssetTypeEnum.FILE.value
        )

        project_files_ids = {
            record.id: record.asset_name
            for record in project_files
        }

    if not project_files_ids:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal": ResponseSignal.NO_FILES_ERROR.value
            }
        )

    process_controller = ProcessController(
        project_id=project_id
    )

    prepared_chunks = []
    processed_files = 0

    for asset_id, file_id in project_files_ids.items():

        try:
            file_content = process_controller.get_file_content(
                file_id=file_id
            )

            if not file_content:
                logger.error(
                    "No content extracted from file: %s",
                    file_id
                )

                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={
                        "signal": ResponseSignal.FILE_PROCESSING_FAILED.value,
                        "failed_file": file_id
                    }
                )

            file_chunks = process_controller.process_file_content(
                file_id=file_id,
                file_content=file_content,
                chunk_size=chunk_size,
                overlap_size=overlap_size
            )

            if not file_chunks:
                logger.error(
                    "No chunks generated for file: %s",
                    file_id
                )

                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={
                        "signal": ResponseSignal.FILE_PROCESSING_FAILED.value,
                        "failed_file": file_id
                    }
                )

            file_chunks_records = [
                DataChunk(
                    chunk_text=chunk.page_content,
                    chunk_metadata=(
                        chunk.metadata
                        if isinstance(chunk.metadata, dict)
                        else {}
                    ),
                    chunk_order=i + 1,
                    chunk_project_id=project.id,
                    chunk_asset_id=asset_id
                )
                for i, chunk in enumerate(file_chunks)
            ]

            prepared_chunks.extend(file_chunks_records)
            processed_files += 1

            logger.info(
                "Prepared %s chunks from file %s",
                len(file_chunks_records),
                file_id
            )

        except Exception as e:
            logger.exception(
                "Failed to process file %s: %s",
                file_id,
                e
            )

            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "signal": ResponseSignal.FILE_PROCESSING_FAILED.value,
                    "failed_file": file_id
                }
            )

    if not prepared_chunks:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal": ResponseSignal.FILE_PROCESSING_FAILED.value
            }
        )

    chunk_model = await ChunkModel.create_instance(
        db_client=request.app.db_client
    )

    try:
        old_chunks = await chunk_model.get_chunks_by_asset_ids(
            project_id=project.id,
            asset_ids=list(project_files_ids.keys())
        )

        old_chunk_ids = [
            chunk.id
            for chunk in old_chunks
            if chunk.id is not None
        ]

    except Exception as e:
        logger.exception(
            "Failed to retrieve existing chunks: %s",
            e
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "signal": ResponseSignal.FILE_PROCESSING_FAILED.value
            }
        )

    try:
        no_records = await chunk_model.insert_many_chunks(
            chunks=prepared_chunks
        )

    except Exception as e:
        logger.exception(
            "Failed to insert new chunks for project %s: %s",
            project_id,
            e
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "signal": ResponseSignal.FILE_PROCESSING_FAILED.value,
                "chunks_inserted": 0,
                "processed_files": processed_files
            }
        )

    collection_name = f"collection_{project.project_id}"
    vectordb_client = request.app.vectordb_client

    old_points = []
    old_vector_ids = []
    vectors_deleted = False

    if old_chunk_ids:
        try:
            collection_exists = (
                vectordb_client.is_collection_existed(
                    collection_name=collection_name
                )
            )

            if collection_exists:
                old_vector_ids = [
                    str(
                        uuid.uuid5(
                            uuid.NAMESPACE_URL,
                            f"mini-rag:{project.id}:{chunk_id}"
                        )
                    )
                    for chunk_id in old_chunk_ids
                ]

                old_points = vectordb_client.client.retrieve(
                    collection_name=collection_name,
                    ids=old_vector_ids,
                    with_payload=True,
                    with_vectors=True
                )

                if len(old_points) != len(old_vector_ids):
                    logger.warning(
                        "Some old vectors were not found in Qdrant. "
                        "Expected %s, found %s.",
                        len(old_vector_ids),
                        len(old_points)
                    )

                vectors_deleted = (
                    vectordb_client.delete_points_by_ids(
                        collection_name=collection_name,
                        record_ids=old_vector_ids
                    )
                )

                if not vectors_deleted:
                    raise RuntimeError(
                        "Qdrant failed to delete old vectors"
                    )

                logger.info(
                    "Deleted %s old vectors from collection %s",
                    len(old_vector_ids),
                    collection_name
                )

        except Exception as e:
            logger.exception(
                "Failed to remove old Qdrant vectors: %s",
                e
            )

            try:
                await chunk_model.delete_chunks_by_ids(
                    chunk_ids=[
                        chunk.id for chunk in prepared_chunks
                        if chunk.id is not None
                    ]
                )
            except Exception:
                logger.exception(
                    "CRITICAL: Failed to rollback newly inserted chunks"
                )

            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "signal": ResponseSignal.FILE_PROCESSING_FAILED.value,
                    "reason": "old_vectors_deletion_failed"
                }
            )

    if old_chunk_ids:
        try:
            deleted_count = await chunk_model.delete_chunks_by_ids(
                chunk_ids=old_chunk_ids
            )

            logger.info(
                "Replaced old chunks: deleted %s records "
                "for project %s",
                deleted_count,
                project_id
            )

        except Exception as e:
            logger.exception(
                "Failed to delete old MongoDB chunks: %s",
                e
            )

            rollback_vectors_success = True

            if vectors_deleted and old_points:
                try:
                    vectordb_client.client.upsert(
                        collection_name=collection_name,
                        points=[
                            type(point)(
                                id=point.id,
                                vector=point.vector,
                                payload=point.payload
                            )
                            for point in old_points
                        ],
                        wait=True
                    )

                    logger.info(
                        "Restored %s old vectors to Qdrant",
                        len(old_points)
                    )

                except Exception:
                    rollback_vectors_success = False
                    logger.exception(
                        "CRITICAL: Failed to restore old Qdrant vectors"
                    )

            try:
                await chunk_model.delete_chunks_by_ids(
                    chunk_ids=[
                        chunk.id for chunk in prepared_chunks
                        if chunk.id is not None
                    ]
                )

            except Exception:
                logger.exception(
                    "CRITICAL: Failed to rollback newly inserted chunks"
                )

            if not rollback_vectors_success:
                logger.critical(
                    "MongoDB and Qdrant may be inconsistent for project %s",
                    project_id
                )

            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "signal": ResponseSignal.FILE_PROCESSING_FAILED.value,
                    "reason": "old_chunks_deletion_failed",
                    "vectors_restored": rollback_vectors_success
                }
            )

    logger.info(
        "Processing completed for project %s: %s files, "
        "%s new chunks, %s old chunks replaced, do_reset=%s",
        project_id,
        processed_files,
        no_records,
        len(old_chunk_ids),
        do_reset
    )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "signal": ResponseSignal.FILE_PROCESSING_SUCCESS.value,
            "chunks_inserted": no_records,
            "old_chunks_replaced": len(old_chunk_ids),
            "processed_files": processed_files
        }
    )
