"""[S1] Vertex Gen AI (Gemini 2.5) Wrapper.

Provides a unified interface to Vertex AI Generative Models with
built-in retry, streaming support, and telemetry hooks.
"""

import os
import logging
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any, AsyncIterator

from google.cloud import aiplatform
from vertexai.generative_models import GenerativeModel, GenerationConfig

logger = logging.getLogger(__name__)


class LLMGateway:
    """Wrapper around Vertex AI Generative Models (Gemini 2.5)."""

    DEFAULT_MODEL = "gemini-2.5-pro"

    def __init__(
        self,
        project_id: str | None = None,
        location: str = "us-central1",
        model_name: str | None = None,
        prompt_records_table: str | None = None,
    ):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self.location = location
        self.model_name = model_name or self.DEFAULT_MODEL
        self.prompt_records_table = prompt_records_table or os.environ.get("PROMPT_RECORDS_TABLE_FQN")

        aiplatform.init(project=self.project_id, location=self.location)
        self._model = GenerativeModel(self.model_name)

    def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int = 4096,
        **kwargs: Any,
    ) -> str:
        """Synchronous text generation."""
        self._capture_prompt(prompt_name="user-prompt", system_instruction=prompt)
        if system_instruction:
            self._capture_prompt(
                prompt_name="agent-system-prompt",
                system_instruction=system_instruction,
            )

        config = GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        model = self._model
        if system_instruction:
            model = GenerativeModel(
                self.model_name,
                system_instruction=[system_instruction],
            )

        response = model.generate_content(prompt, generation_config=config, **kwargs)
        return response.text

    async def generate_stream(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        """Streaming text generation."""
        self._capture_prompt(prompt_name="user-prompt", system_instruction=prompt)
        if system_instruction:
            self._capture_prompt(
                prompt_name="agent-system-prompt",
                system_instruction=system_instruction,
            )

        config = GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        model = self._model
        if system_instruction:
            model = GenerativeModel(
                self.model_name,
                system_instruction=[system_instruction],
            )

        response = model.generate_content(
            prompt, generation_config=config, stream=True
        )
        for chunk in response:
            if chunk.text:
                yield chunk.text

    def _capture_prompt(self, prompt_name: str, system_instruction: str) -> None:
        """Best-effort write of prompt records to BigQuery when configured."""
        if not self.prompt_records_table or not system_instruction:
            return

        row = {
            "prompt_id": self._build_prompt_id(prompt_name=prompt_name),
            "prompt_name": prompt_name,
            "system_instruction": system_instruction,
        }

        try:
            from google.cloud import bigquery

            client = bigquery.Client(project=self.project_id)
            errors = client.insert_rows_json(
                self.prompt_records_table,
                [row],
                ignore_unknown_values=True,
            )
            if errors:
                logger.warning("Prompt record insert returned errors: %s", errors)
        except Exception as exc:  # pragma: no cover - defensive safeguard
            logger.warning("Prompt record insert failed: %s", exc)

    @staticmethod
    def _build_prompt_id(prompt_name: str) -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        short_id = uuid4().hex[:8]
        return f"{prompt_name}-{timestamp}-{short_id}"
