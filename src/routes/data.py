
import os
import re
import aiofiles
import logging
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
from .schemas.data import ProcessRequest
from models.projectModel import ProjectModel
from models.chunkModel import ChunkModel
from models.db_schemes import DataChunk ,Asset
from models.assetModel import AssetModel
from models.enums.AssetTypeEnum import AssetTypeEnum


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
    project_model =await ProjectModel.create_instance(
        db_client=request.app.db_client
    )

    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )

    # 1. Validate uploaded file
    data_controller = DataController()

    is_valid, result_signal = data_controller.validate_aploaded_file(
        file=file
    )

    if not is_valid:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal": result_signal
            }
        )

    # 2. Get project directory
    project_dir_path = ProjectController().get_project_path(
        project_id=project_id
    )

    # 3. Create unique file path
    file_path, file_id = data_controller.generate_unique_filenpath(
        orig_file_name=file.filename,
        project_id=project_id
    )

    # 4. Save uploaded file
    try:
        async with aiofiles.open(file_path, "wb") as f:

            while chunk := await file.read(
                app_settings.FILE_DEFAULT_CHUNCK_SIZE
            ):
                await f.write(chunk)

    except Exception as e:
        logger.error(f"Error occurred while uploading file: {e}")

        # Remove incomplete file if upload failed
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
        
    asset_model = await AssetModel.create_instance(
        db_client=request.app.db_client
    )
    asset_resource = Asset(
        asset_name=file_id,
        asset_project_id=project.id,
        asset_type=AssetTypeEnum.FILE,
        asset_size=os.path.getsize(file_path)
    )
    
    asset_record= await asset_model.create_asset(asset=asset_resource)
    asset_record_dict = asset_record.model_dump(by_alias=True)

    if asset_record_dict.get("_id") is not None:
          asset_record_dict["_id"] = str(asset_record_dict["_id"])
      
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

@data_router.post("/process/{project_id}")
async def process_endpoint(
    request: Request,
    project_id: str,
    process_request: ProcessRequest,
    app_settings: Settings = Depends(get_settings)
):
    # 1. Get request data
    chunk_size = process_request.chunk_size
    overlap_size = process_request.overlap_size
    do_reset = process_request.do_reset

    # 2. Get or create project
    project_model = await ProjectModel.create_instance(
        db_client=request.app.db_client
    )
    project = await project_model.get_project_or_create_one(
        project_id=project_id
    )

    # 3. Build {asset_id: asset_name} for the files to process
    asset_model = await AssetModel.create_instance(
        db_client=request.app.db_client
    )

    project_files_ids = {}
    if process_request.file_id:
        asset_record = await asset_model.get_asset_record(
            asset_project_id=project.id,
            asset_name=process_request.file_id
        )
            
        if asset_record is None:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"signal": ResponseSignal.FILE_ID_ERROR.value}
            )
        project_files_ids = {asset_record.id: asset_record.asset_name}
    else:
        project_files = await asset_model.get_all_project_assets(
            asset_project_id=project.id,
            asset_type=AssetTypeEnum.FILE.value,
        )
        project_files_ids = {
            record.id: record.asset_name
            for record in project_files
        }

    if len(project_files_ids) == 0:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"signal": ResponseSignal.NO_FILES_ERROR.value}
        )

    # 4. Initialize controllers / models
    process_controller = ProcessController(project_id=project_id)
    chunk_model = await ChunkModel.create_instance(
        db_client=request.app.db_client
    )

    no_records = 0
    no_files = 0

    if do_reset == 1:
        await chunk_model.delete_chunks_by_project_id(project_id=project.id)

    # 5. Process each file
    for asset_id, file_id in project_files_ids.items():
        file_content = process_controller.get_file_content(file_id=file_id)
        if file_content is None:
            logger.error(f"Failed to load file: {file_id}")
            continue

        file_chunks = process_controller.process_file_content(
            file_id=file_id,
            file_content=file_content,
            chunk_size=chunk_size,
            overlap_size=overlap_size
        )
        if not file_chunks or len(file_chunks) == 0:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"signal": ResponseSignal.FILE_PROCESSING_FAILED.value}
            )

        file_chunks_records = [
            DataChunk(
                chunk_text=chunk.page_content,
                chunk_metadata=(
                    chunk.metadata if hasattr(chunk, "metadata") else None
                ),
                chunk_order=i + 1,
                chunk_project_id=project.id,
                chunk_asset_id=asset_id
            )
            for i, chunk in enumerate(file_chunks)
        ]

        no_records += await chunk_model.insert_many_chunks(
            chunks=file_chunks_records
        )
        no_files += 1

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "signal": ResponseSignal.FILE_PROCESSING_SUCCESS.value,
            "chunks_inserted": no_records,
            "processed_files": no_files
        }
    )