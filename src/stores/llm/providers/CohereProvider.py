
from ..LLMInterface import LLMInterface
import logging
from ..LLMEnums import CohereEnums, DocumentTypeEnum
import cohere


class CohereProvider(LLMInterface):

    def __init__(
        self,
        api_key: str,
        default_input_max_characters: int = 1000,
        default_generation_max_tokens: int = 1000,
        default_generation_temperature: float = 0.1
    ):
        self.api_key = api_key
        self.default_input_max_characters = default_input_max_characters
        self.default_generation_max_tokens = default_generation_max_tokens
        self.default_generation_temperature = default_generation_temperature

        self.generation_model_id = None
        self.embedding_model_id = None
        self.embedding_size = None

        self.client = cohere.Client(api_key=self.api_key)
        self.enums = CohereEnums
        self.logger = logging.getLogger(__name__)

    def set_generation_model(self, model_id: str):
        self.generation_model_id = model_id

    def set_embedding_model(self, model_id: str, embedding_size: int):
        if not model_id or not isinstance(model_id, str):
            raise ValueError("A valid embedding model ID is required")

        if not isinstance(embedding_size, int) or embedding_size <= 0:
            raise ValueError("Embedding size must be a positive integer")

        self.embedding_model_id = model_id
        self.embedding_size = embedding_size

    def process_text(self, text: str):
        if not isinstance(text, str):
            raise TypeError("Embedding input must be a string")

        return text[:self.default_input_max_characters].strip()

    def generate_text(
        self,
        prompt: str,
        chat_history: list = None,
        max_tokens: int = None,
        temperature: float = None
    ):
        if not self.client or not self.generation_model_id:
            self.logger.error("Cohere client or generation model is not initialized")
            return None

        max_tokens = (
            max_tokens if max_tokens is not None
            else self.default_generation_max_tokens
        )

        temperature = (
            temperature if temperature is not None
            else self.default_generation_temperature
        )

        history = list(chat_history) if chat_history else []
        history.append(
            self.construct_prompt(prompt=prompt, role=CohereEnums.USER.value)
        )

        try:
            response = self.client.chat(
                model=self.generation_model_id,
                chat_history=history,
                message=self.process_text(prompt),
                temperature=temperature,
                max_tokens=max_tokens
            )

            if not response or not response.text:
                self.logger.error("Failed to generate text")
                return None

            return response.text.strip()

        except Exception as e:
            self.logger.exception("Cohere text generation failed: %s", str(e))
            return None

    def construct_prompt(self, prompt: str, role: str):
        return {
            "role": role,
            "text": self.process_text(prompt)
        }

    def _get_embedding_input_type(self, document_type: str):
        if document_type == DocumentTypeEnum.QUERY.value:
            return CohereEnums.QUERY

        if document_type == DocumentTypeEnum.DOCUMENT.value:
            return CohereEnums.DOCUMENT

        raise ValueError(f"Unsupported document type: {document_type}")

    def _validate_embedding(self, vector):
        if vector is None or len(vector) != self.embedding_size:
            self.logger.error(
                "Invalid embedding dimensions. Expected %s, received %s",
                self.embedding_size,
                len(vector) if vector is not None else None
            )
            return None

        return vector

    def embed_text(self, text: str, document_type: str):
        if not self.client or not self.embedding_model_id:
            self.logger.error("Cohere client or embedding model is not initialized")
            return None

        if not isinstance(text, str) or not text.strip():
            self.logger.error("Embedding text is empty or invalid")
            return None

        try:
            response = self.client.embed(
                texts=[self.process_text(text)],
                model=self.embedding_model_id,
                input_type=self._get_embedding_input_type(document_type),
                embedding_types=["float"]
            )

            if not response or not response.embeddings or not response.embeddings.float_:
                self.logger.error("Failed to embed text")
                return None

            return self._validate_embedding(response.embeddings.float_[0])

        except Exception as e:
            self.logger.exception("Cohere embedding failed: %s", str(e))
            return None

    def embed_texts(self, texts: list, document_type: str):
        if not self.client or not self.embedding_model_id:
            self.logger.error("Cohere client or embedding model is not initialized")
            return None

        if not texts:
            return []

        if not all(isinstance(text, str) and text.strip() for text in texts):
            self.logger.error("Batch contains empty or invalid text")
            return None

        try:
            input_type = self._get_embedding_input_type(document_type)
            vectors = []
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

                batch_vectors = response.embeddings.float_

                if len(batch_vectors) != len(batch):
                    self.logger.error(
                        "Embedding count mismatch: expected %s, received %s",
                        len(batch),
                        len(batch_vectors)
                    )
                    return None

                for vector in batch_vectors:
                    validated = self._validate_embedding(vector)

                    if validated is None:
                        return None

                    vectors.append(validated)

            if len(vectors) != len(texts):
                self.logger.error("Total embedding count mismatch")
                return None

            return vectors

        except Exception as e:
            self.logger.exception("Cohere batch embedding failed: %s", str(e))
            return None
