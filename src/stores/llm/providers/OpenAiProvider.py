
from ..LLMInterface import LLMInterface
from openai import OpenAI
import logging
from ..LLMEnums import OpenAIEnums


class OpenAiProvider(LLMInterface):

    def __init__(
        self,
        api_key: str,
        api_url: str = None,
        default_input_max_characters: int = 10000,
        default_generation_max_tokens: int = 2000,
        default_generation_temperature: float = 0.2
    ):

        self.api_key = api_key
        self.api_url = api_url

        self.default_input_max_characters = default_input_max_characters
        self.default_generation_max_tokens = default_generation_max_tokens
        self.default_generation_temperature = default_generation_temperature

        self.generation_model_id = None
        self.embedding_model_id = None
        self.embedding_size = None

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.api_url if self.api_url and len(self.api_url) > 0 else None
        )

        self.enums = OpenAIEnums
        self.logger = logging.getLogger(__name__)

    # Model configuration

    def set_generation_model(self, model_id: str):
        self.generation_model_id = model_id

    def set_embedding_model(self, model_id: str, embedding_size: int):
        self.embedding_model_id = model_id
        self.embedding_size = embedding_size

    # Helper methods

    def process_text(self, text: str):
        if not text:
            return ""

        return text.strip()

    # Text generation

    def generate_text(
        self,
        prompt: str,
        chat_history: list = None,
        max_tokens: int = None,
        temperature: float = None
    ):

        if not self.client:
            self.logger.error("OpenAI client is not initialized")
            return None

        if not self.generation_model_id:
            self.logger.error("Generation model is not initialized")
            return None

        max_tokens = (
            max_tokens
            if max_tokens is not None
            else self.default_generation_max_tokens
        )

        temperature = (
            temperature
            if temperature is not None
            else self.default_generation_temperature
        )

        messages = list(chat_history) if chat_history else []

        messages.append(
            self.construct_prompt(
                prompt=prompt,
                role=OpenAIEnums.USER.value
            )
        )

        try:
            response = self.client.chat.completions.create(
                model=self.generation_model_id,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature
            )

            if (
                not response
                or not response.choices
                or not response.choices[0].message
            ):
                self.logger.error("Failed to generate text")
                return None

            answer = response.choices[0].message.content

            if not answer or not answer.strip():
                self.logger.error("Generated answer is empty")
                return None

            return answer.strip()

        except Exception as e:
            self.logger.exception("Text generation failed: %s", str(e))
            return None

    # Text embeddings

    def embed_text(self, text: str, document_type: str = None):

        if not self.client:
            self.logger.error("OpenAI client is not initialized")
            return None

        if not self.embedding_model_id:
            self.logger.error("Embedding model is not initialized")
            return None

        if not self.embedding_size:
            self.logger.error("Embedding size is not initialized")
            return None

        try:
            response = self.client.embeddings.create(
                model=self.embedding_model_id,
                input=text,
                dimensions=self.embedding_size
            )

            if (
                not response
                or not response.data
                or len(response.data) == 0
                or not response.data[0].embedding
            ):
                self.logger.error("Failed to generate embedding")
                return None

            return response.data[0].embedding

        except Exception as e:
            self.logger.exception("Text embedding failed: %s", str(e))
            return None

    # Prompt construction

    def construct_prompt(self, prompt: str, role: str):
        return {
            "role": role,
            "content": self.process_text(prompt)
        }
