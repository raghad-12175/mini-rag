    
from enum import Enum
class LLMEnums(Enum):
    OPENAI = "OPENAI"
    COHERE = "COHERE"
    
    
class OpenAIEnums(Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTENT = "assistant"
    
class CohereEnums(Enum):
    USER = "user"
    SYSTEM = "system"
    ASSISTENT ="chatbot"
    QUERY = "search_query"
    DOCUMENT = "search_document"
    
class DocumentTypeEnum(Enum):
    QUERY = "query"
    DOCUMENT = "document"