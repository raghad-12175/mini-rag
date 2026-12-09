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
from controller.NLPController import NLPController
from models import ResponseSignal
from .schemas.nlp import PushRequest ,SearchRequest
from models.projectModel import ProjectModel
from models.chunkModel import ChunkModel
from models.db_schemes import DataChunk ,Asset, asset
from models.assetModel import AssetModel
from models.enums.AssetTypeEnum import AssetTypeEnum
 
logger = logging.getLogger('uvicorn.error')


nlp_router = APIRouter(
    prefix="/api/v1/nlp",
    tags=["api_v1", "nlp"]
)
@nlp_router.post("/index/push/{project_id}")
async def index_project(request:Request, project_id: str ,push_request: PushRequest):
    
    project_model = await ProjectModel.create_instance(
        db_client=request.app.db_client
    )
    chunk_model = await ChunkModel.create_instance(
            db_client=request.app.db_client
        )
    
    project =await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal":ResponseSignal.PROJECT_NOT_FOUND_ERROR.value
            }
        )
    nlp_controller = NLPController(
        vectordb_client = request.app.vectordb_client,
        embedding_client = request.app.embedding_client,
        generation_client = request.app.generation_client,
        template_parser = request.app.template_parser,
    )
        
    has_records = True
    page_no = 1
    inserted_items_count = 0
    idx = 0

    while has_records:
        page_chunks = await chunk_model.get_project_cunks(
            project_id=project.id,
            page_no=page_no
        )

        if not page_chunks:
            has_records = False
            break

        chunks_ids = list(range(idx, idx + len(page_chunks)))
        idx += len(page_chunks)

        is_inserted = nlp_controller.index_info_vector_db(
            project=project,
            chunks=page_chunks,
            do_reset=push_request.do_reset if page_no == 1 else False,
            chunks_ids=chunks_ids
        )

        if not is_inserted:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal": ResponseSignal.INSERT_INTO_VECTORDB_ERROR.value
                }
            )

        inserted_items_count += len(page_chunks)
        page_no += 1

    return JSONResponse(
        content={
            "signal": ResponseSignal.INSERT_INTO_VECTORDB_SUCCESS.value,
            "inserted_items_count": inserted_items_count
        }
    )


@nlp_router.get("/index/info/{project_id}")
async def get_project_index_info(request:Request, project_id: str):
    
    project_model = await ProjectModel.create_instance(
        db_client=request.app.db_client
    )
    
    project =await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal":ResponseSignal.PROJECT_NOT_FOUND_ERROR.value
            }
        )
    nlp_controller = NLPController(
        vectordb_client = request.app.vectordb_client,
        embedding_client = request.app.embedding_client,
        generation_client = request.app.generation_client,
        template_parser = request.app.template_parser,
    )
    collection_info =nlp_controller.get_vector_db_collection_info(project=project)
    
    return JSONResponse(
             content={
                 "signal": ResponseSignal.VECTORDB_COLLECTION_RETRIEVED.value,
                 "collection_info": collection_info
             }
         )
     
    
@nlp_router.post("/index/search/{project_id}")
async def search(request:Request, project_id: str, search_request:SearchRequest):
    project_model = await ProjectModel.create_instance(
            db_client=request.app.db_client
        )
        
    project =await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal":ResponseSignal.PROJECT_NOT_FOUND_ERROR.value
            }
        )
    nlp_controller = NLPController(
        vectordb_client = request.app.vectordb_client,
        embedding_client = request.app.embedding_client,
        generation_client = request.app.generation_client,
        template_parser = request.app.template_parser,
        )
    results = nlp_controller.search_vector_db_collection(
        project=project,
        text=search_request.text,
        limit=search_request.limit
    )
    if not results:
        return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "signal":ResponseSignal.VECTORDB_SEARCH_ERROR.value
                }
         )
    return JSONResponse(
            content={
                "signal":ResponseSignal.VECTORDB_SEARCH_SUCCESS.value,
                "results":[result.dict() for result in results]
            }
        )
    
        
@nlp_router.post("/index/answer/{project_id}")
async def answer_rag(request:Request, project_id: str, search_request:SearchRequest):
    project_model = await ProjectModel.create_instance(
            db_client=request.app.db_client
        )
        
    project =await project_model.get_project_or_create_one(
        project_id=project_id
    )
    if not project:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal":ResponseSignal.PROJECT_NOT_FOUND_ERROR.value
            }
        )
    nlp_controller = NLPController(
        vectordb_client = request.app.vectordb_client,
        embedding_client = request.app.embedding_client,
        generation_client = request.app.generation_client,
        template_parser = request.app.template_parser,
        )
    answer , full_prompt , chat_history = nlp_controller.answer_rag_question(
        project=project,
        query=search_request.text,
        limit=search_request.limit
    )
    if not answer:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal":ResponseSignal.RAG_ANSWER_ERROR.value
            }
        )
    return JSONResponse(
        content={
            "signal":ResponseSignal.RAG_ANSWER_SUCCESS.value,
            "answer": answer,
            "full_prompt": full_prompt,
            "chat_history": chat_history
        }
    )
