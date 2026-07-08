"""[S2] Vertex AI Prompt Registry wrapper.

High-level API for creating and retrieving versioned system prompts stored
in Vertex AI Prompt Management. Callers never need to import vertexai directly.

Quickstart::

    from agentos_sdk import PromptRegistry

    registry = PromptRegistry(
        project_id="my-gcp-project",   # required
        location="us-central1",         # required (defaults to us-central1)
    )

    # 1. Save a prompt (run once; store the returned prompt_id in .env)
    saved = registry.save_prompt(
        prompt_name="helpdesk-agent-v1",
        system_instruction="You are a helpful helpdesk agent...",
        model_name="gemini-2.5-flash",
        prompt_data="Answer the user: {user_query}",
    )
    print(saved.prompt_id)   # → add to .env as MY_AGENT_PROMPT_ID

    # 2. Retrieve a prompt (in your agent code)
    prompt = registry.get_prompt(prompt_id=os.getenv("MY_AGENT_PROMPT_ID"))
    agent = Agent(model=prompt.model_name, instruction=prompt.system_instruction)
"""

import logging
import os
import re
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Return types
# ---------------------------------------------------------------------------

@dataclass
class RecordPrompt:
    """Returned by :meth:`PromptRegistry.save_prompt` after a successful save.

    Store ``prompt_id`` in your ``.env`` file so agents can retrieve the prompt
    without re-creating it on every startup.
    """
    prompt_id: str
    version_id: str
    prompt_name: str
    model_name: str


@dataclass
class GetPrompt:
    """Returned by :meth:`PromptRegistry.get_prompt`.

    Pass ``system_instruction`` and ``model_name`` directly to an ADK ``Agent``.
    """
    prompt_id: str
    version_id: str
    prompt_name: str
    model_name: str
    system_instruction: str
    prompt_data: str | None


@dataclass
class DeletePrompt:
    """Returned by :meth:`PromptRegistry.delete_prompt` or
    :meth:`PromptRegistry.delete_version` after successful deletion.

    Confirms which prompt was deleted.
    """
    prompt_id: str


# ---------------------------------------------------------------------------
# Registry class
# ---------------------------------------------------------------------------

class PromptRegistry:
    """High-level wrapper around Vertex AI Prompt Management.

    All ``vertexai`` imports are deferred so the SDK can be imported in
    environments without GCP credentials (e.g. unit tests).

    Args:
        project_id: **Required.** GCP project ID where the Vertex AI Prompt
            Registry lives. Falls back to the ``GCP_PROJECT_ID`` or
            ``GOOGLE_CLOUD_PROJECT`` environment variable.
        location: **Required.** GCP region (e.g. ``"us-central1"``). Falls
            back to the ``GOOGLE_CLOUD_LOCATION`` environment variable.
            Defaults to ``"us-central1"`` if neither is set.

    Raises:
        ValueError: If ``project_id`` cannot be resolved from the argument
            or environment variables.
    """

    def __init__(
        self,
        project_id: str,
        location: str = "us-central1",
    ) -> None:
        resolved_project = (
            project_id
            or os.environ.get("GCP_PROJECT_ID")
            or os.environ.get("GOOGLE_CLOUD_PROJECT")
        )
        if not resolved_project:
            raise ValueError(
                "project_id is required. Pass it explicitly or set the "
                "GCP_PROJECT_ID (or GOOGLE_CLOUD_PROJECT) environment variable."
            )

        self.project_id: str = resolved_project
        self.location: str = location or os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
        self._initialised = False
        self._cache: dict[str, GetPrompt] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def save_prompt(
        self,
        prompt_name: str,
        system_instruction: str,
        model_name: str = "gemini-2.5-flash",
        prompt_data: str | None = None,
        temperature: float = 1.0,
        max_output_tokens: int = 8192,
        top_p: float = 0.95,
    ) -> RecordPrompt:
        """Create a new versioned prompt in Vertex AI Prompt Registry.

        Args:
            prompt_name: Display name stored in the registry.
            system_instruction: Full system instruction text for the agent.
            model_name: Gemini model identifier (default: ``gemini-2.5-flash``).
            prompt_data: Optional user-turn template; supports ``{variable}``
                         placeholders (e.g. ``"Answer: {user_query}"``).
            temperature: Sampling temperature (default ``1.0``).
            max_output_tokens: Max tokens in model response (default ``8192``).
            top_p: Top-p sampling parameter (default ``0.95``).

        Returns:
            :class:`RecordPrompt` – store ``prompt_id`` in your ``.env`` so
            agents can retrieve it with :meth:`get_prompt`.
        """
        self._ensure_init()

        from vertexai.generative_models import GenerationConfig
        from vertexai.preview import prompts
        from vertexai.preview.prompts import Prompt

        vertex_prompt = Prompt(
            prompt_name=prompt_name,
            model_name=model_name,
            system_instruction=system_instruction,
            prompt_data=prompt_data or "",
            generation_config=GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                top_p=top_p,
            ),
        )

        resource = prompts.create_version(prompt=vertex_prompt)

        resolved_prompt_id = self._extract_prompt_id(resource)
        resolved_version_id = self._extract_version_id(resource)
        resolved_prompt_name = self._extract_prompt_name(resource, fallback=prompt_name)

        logger.info(
            "Prompt saved: name=%r  prompt_id=%s  version_id=%s",
            resolved_prompt_name,
            resolved_prompt_id,
            resolved_version_id,
        )

        return RecordPrompt(
            prompt_id=resolved_prompt_id,
            version_id=resolved_version_id,
            prompt_name=resolved_prompt_name,
            model_name=model_name,
        )

    def get_prompt(self, prompt_id: str) -> GetPrompt:
        """Retrieve a prompt from Vertex AI Prompt Registry by ID.

        Results are cached in-process so repeated calls within the same
        runtime do not hit the API more than once.

        Args:
            prompt_id: The ID returned by :meth:`save_prompt`, or the value
                       of your ``MY_AGENT_PROMPT_ID`` env variable.

        Returns:
            :class:`GetPrompt` – use ``system_instruction`` and
            ``model_name`` to initialise an ADK ``Agent``.
        """
        if prompt_id in self._cache:
            return self._cache[prompt_id]

        self._ensure_init()

        from vertexai.preview import prompts

        raw = prompts.get(prompt_id=prompt_id)
        resolved_prompt_id = self._extract_prompt_id(raw) or prompt_id
        resolved_version_id = self._extract_version_id(raw)
        resolved_prompt_name = self._extract_prompt_name(raw)

        if not resolved_prompt_name:
            resolved_prompt_name = self._lookup_prompt_name(prompts_module=prompts, prompt_id=resolved_prompt_id)

        if not resolved_version_id:
            resolved_version_id = self._lookup_version_id(prompts_module=prompts, prompt_id=resolved_prompt_id)

        if not resolved_version_id:
            resolved_version_id = "1"

        # Extract system instruction text from the Vertex Content object
        system_instruction = ""
        raw_sys = getattr(raw, "system_instruction", None)
        if raw_sys is not None:
            if hasattr(raw_sys, "parts") and raw_sys.parts:
                system_instruction = raw_sys.parts[0].text
            else:
                system_instruction = str(raw_sys)

        raw_data = getattr(raw, "prompt_data", None)
        prompt_data = str(raw_data) if raw_data else None

        loaded = GetPrompt(
            prompt_id=resolved_prompt_id,
            version_id=resolved_version_id,
            prompt_name=resolved_prompt_name,
            model_name=getattr(raw, "model_name", "") or "",
            system_instruction=system_instruction,
            prompt_data=prompt_data,
        )

        self._cache[prompt_id] = loaded
        logger.info(
            "Prompt loaded: name=%r  version=%s",
            loaded.prompt_name,
            loaded.version_id,
        )
        return loaded

    def list_prompts(self) -> list[dict[str, Any]]:
        """List all prompts in Vertex AI Prompt Registry.

        Returns:
            List of dicts, each with ``prompt_id``, ``prompt_name``, and
            ``model_name``.
        """
        self._ensure_init()

        from vertexai.preview import prompts

        results = []
        for raw in prompts.list():
            results.append(
                {
                    "prompt_id": getattr(raw, "prompt_id", ""),
                    "prompt_name": getattr(raw, "prompt_name", ""),
                    "model_name": getattr(raw, "model_name", ""),
                }
            )
        return results

    def delete_prompt(self, prompt_id: str) -> DeletePrompt:
        """Delete a prompt and all of its versions from Vertex AI Prompt Registry.

        **Important:** This operation is irreversible. Once a prompt is deleted,
        it cannot be restored.

        Args:
            prompt_id: The ID of the prompt to delete. All versions associated
                       with this prompt will be deleted.

        Returns:
            :class:`DeletePrompt` – confirms the prompt was deleted.
        """
        self._ensure_init()

        from vertexai.preview import prompts

        prompts.delete(prompt_id=prompt_id)

        logger.info(
            "Prompt deleted: prompt_id=%s",
            prompt_id,
        )

        # Remove from cache if present
        if prompt_id in self._cache:
            del self._cache[prompt_id]

        return DeletePrompt(
            prompt_id=prompt_id,
        )

    def delete_version(self, prompt_id: str, version_id: str) -> DeletePrompt:
        """Delete a specific version of a prompt from Vertex AI Prompt Registry.

        Other versions of the same prompt remain unaffected.

        Args:
            prompt_id: The ID of the prompt.
            version_id: The version ID of the prompt version to delete.

        Returns:
            :class:`DeletePrompt` – confirms the version was deleted.
        """
        self._ensure_init()

        from vertexai.preview import prompts

        prompts.delete_version(prompt_id=prompt_id, version_id=version_id)

        logger.info(
            "Prompt version deleted: prompt_id=%s  version_id=%s",
            prompt_id,
            version_id,
        )

        # Remove from cache if present
        if prompt_id in self._cache:
            del self._cache[prompt_id]

        return DeletePrompt(
            prompt_id=prompt_id,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_init(self) -> None:
        """Lazily initialise Vertex AI (called before first API request)."""
        if not self._initialised:
            import vertexai
            vertexai.init(project=self.project_id, location=self.location)
            self._initialised = True

    @staticmethod
    def _extract_prompt_id(raw: Any) -> str:
        """Extract prompt_id across different Vertex response shapes."""
        direct = getattr(raw, "prompt_id", None) or getattr(raw, "id", None)
        if direct:
            return str(direct)

        resource_name = str(getattr(raw, "name", "") or "")
        match = re.search(r"/prompts/([^/]+)", resource_name)
        return match.group(1) if match else ""

    @staticmethod
    def _extract_version_id(raw: Any) -> str:
        """Extract version_id across different Vertex response shapes."""
        direct = (
            getattr(raw, "version_id", None)
            or getattr(raw, "prompt_version_id", None)
            or getattr(raw, "version", None)
        )
        if direct:
            return str(direct)

        resource_name = str(getattr(raw, "name", "") or "")
        match = re.search(r"/versions/([^/]+)", resource_name)
        return match.group(1) if match else ""

    @staticmethod
    def _extract_prompt_name(raw: Any, fallback: str = "") -> str:
        """Extract prompt_name across different Vertex response shapes."""
        name = (
            getattr(raw, "prompt_name", None)
            or getattr(raw, "display_name", None)
            or getattr(raw, "title", None)
        )
        if name:
            return str(name)
        return fallback

    @staticmethod
    def _lookup_prompt_name(prompts_module: Any, prompt_id: str) -> str:
        """Resolve prompt_name from list endpoint when get() omits it."""
        try:
            for item in prompts_module.list():
                candidate_id = PromptRegistry._extract_prompt_id(item)
                if candidate_id == prompt_id:
                    return PromptRegistry._extract_prompt_name(item)
        except Exception:  # pragma: no cover - defensive fallback for live API variance
            return ""
        return ""

    @staticmethod
    def _lookup_version_id(prompts_module: Any, prompt_id: str) -> str:
        """Resolve version_id from list_versions endpoint when get() omits it."""
        list_versions = getattr(prompts_module, "list_versions", None)
        if not callable(list_versions):
            return ""

        try:
            versions = list_versions(prompt_id=prompt_id)
        except Exception:  # pragma: no cover - defensive fallback for live API variance
            return ""

        numeric_candidates: list[tuple[int, str]] = []
        fallback_candidates: list[str] = []

        for item in versions:
            raw_version = PromptRegistry._extract_version_id(item)
            if not raw_version:
                continue

            version_text = str(raw_version)
            match = re.search(r"(\d+)$", version_text)
            if match:
                numeric_candidates.append((int(match.group(1)), match.group(1)))
            else:
                fallback_candidates.append(version_text)

        if numeric_candidates:
            numeric_candidates.sort(key=lambda t: t[0])
            return numeric_candidates[-1][1]

        return fallback_candidates[-1] if fallback_candidates else ""
