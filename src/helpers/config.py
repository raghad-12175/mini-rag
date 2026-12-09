
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    # Application
    APP_NAME: str
    APP_VERSION: str

    # API Keys
    OPENAI_API_KEY: str
    OPENAI_API_URL: str
    COHERE_API_KEY: str

    # File Configuration
    FILE_ALLOWED_TYPES: List[str]
    FILE_MAX_SIZE: int
    FILE_DEFAULT_CHUNCK_SIZE: int

    # MongoDB
    MONGODB_URL: str
    MONGODB_DATABASE: str

    # LLM Configuration
    GENERATION_BACKEND: str
    EMBEDDING_BACKEND: str

    # Model Configuration
    GENERATION_MODEL_ID: str =None
    EMBEDDING_MODEL_ID: str =None
    EMBEDDING_MODEL_SIZE: int =None
    
    OPENAI_API_KEY: str =None
    OPENAI_API_URL: str =None
    COHERE_API_KEY: str =None
    
    VECTOR_DB_BACKEND : str
    VECTOR_DB_PATH : str
    VECTOR_DB_DISTANCE_METHODE : str


    # Generation Parameters
    INPUT_DEFAULT_MAX_CHARACTERS: int =None
    GENERATION_DEFAULT_MAX_TOKENS: int =None
    GENERATION_DEFAULT_TEMPERATURE: float =None
    #Template Config
    DEFAULT_LANG : str = "english"
    PRIMARY_LANGUAGE: str = "english"

    

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8"
    )


def get_settings():
    return Settings()
