from ..LLMInterface import LLMInterface
import logging 
from ..LLMEnums import CohereEnums ,DocumentTypeEnum
import cohere

class CohereProvider(LLMInterface):
    def __init__(self, api_key: str ,
                            default_input_max_characters: int = 1000,
                            default_generation_max_tokens: int = 1000,
                            default_generation_temperature: float = 0.1):
            
            self.api_key = api_key
            self.default_input_max_characters=default_input_max_characters
            self.default_generation_max_tokens=default_generation_max_tokens
            self.default_generation_temperature=default_generation_temperature
            self.generation_model_id = None
            self.embedding_model_id = None
            self.embedding_size = None
            
            self.client = cohere.Client(api_key=self.api_key)
            self.enums = CohereEnums
            self.logger= logging.getLogger(__name__)
            
    def set_generation_model(self, model_id: str):
            self.generation_model_id = model_id
    
    def set_embedding_model(self, model_id: str, embedding_size: int):
            self.embedding_model_id = model_id
            self.embedding_size = embedding_size
            
        # helper methods
    def process_text(self, text: str):
        return text[:self.default_input_max_characters].strip()
    
  
    def generate_text(self, prompt: str, chat_history: list = [], max_tokens: int = None, temperature: float = None):
        
        if not self.client:
            self.logger.error("Cohere client is not initialized")
            return None
        if not self.generation_model_id:
            self.logger.error("Generation model is not initialized")
            return None
        
        max_tokens = max_tokens if max_tokens  else self.default_generation_max_tokens
        temperature = temperature if temperature  else self.default_generation_temperature
        
        chat_history.append(
            self.construct_prompt(prompt=prompt , role=CohereEnums.USER.value)
        )
        response = self.client.chat(
            model=self.generation_model_id,
            chat_history = chat_history,
            message = self.process_text(prompt),
            temperature= temperature,
            max_tokens =max_tokens
            
        )
        if not response or not response.text:
            self.logger.error("Failed to generate text")
            return None
        return response.text
    
        
    def construct_prompt(self, prompt: str, role: str):
        return {"role": role, "text": self.process_text(prompt)}
    
    def embed_text(self, text: str, document_type: str ):
        if not self.client:
            self.logger.error("Cohere client is not initialized")
            return None
        if not self.embedding_model_id:
            self.logger.error("Embedding model is not initialized")
            return None
        
        input_type = CohereEnums.DOCUMENT
        if document_type == DocumentTypeEnum.QUERY.value:
            input_type = CohereEnums.QUERY
        
        response = self.client.embed(
            texts=[self.process_text(text)], 
            model=self.embedding_model_id, 
            input_type=input_type,
            embedding_types=['float']
            )
        if not response or not response.embeddings or not response.embeddings.float_:
            self.logger.error("Failed to embed text")
            return None
        return response.embeddings.float_[0]
    
    def embed_texts(self, texts: list, document_type: str):
        if not self.client:
            self.logger.error("Cohere client is not initialized")
            return None

        if not self.embedding_model_id:
            self.logger.error("Embedding model is not initialized")
            return None

        if not texts:
            return []

        input_type = CohereEnums.DOCUMENT
        if document_type == DocumentTypeEnum.QUERY.value:
            input_type = CohereEnums.QUERY

        vectors = []

        # Cohere supports batching multiple texts in one API request.
        batch_size = 90

        for start in range(0, len(texts), batch_size):
            batch = [
                self.process_text(text)
                for text in texts[start:start + batch_size]
            ]

            response = self.client.embed(
                texts=batch,
                model=self.embedding_model_id,
                input_type=input_type,
                embedding_types=["float"]
            )

            if (
                not response
                or not response.embeddings
                or not response.embeddings.float_
            ):
                self.logger.error("Failed to embed text batch")
                return None

            vectors.extend(response.embeddings.float_)

        return vectors
