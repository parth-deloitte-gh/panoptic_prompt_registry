"""[S6] Cloud Firestore Configuration Wrapper.

Provides dynamic agent configuration management backed by
Cloud Firestore with real-time update listeners.
"""

import os
import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)


def _first_non_none(*values: Any) -> Any:
    """Return the first non-None value from a sequence."""
    for value in values:
        if value is not None:
            return value
    return None


class AgentConfig:
    """Dynamic agent configuration from Cloud Firestore."""

    COLLECTION = "agent_configs"

    def __init__(self, project_id: str | None = None):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self._client = None
        self._cache: dict[str, dict[str, Any]] = {}
        self._watchers: list[Any] = []

    @property
    def client(self):
        """Lazy-initialize Firestore client."""
        if self._client is None:
            from google.cloud import firestore
            self._client = firestore.Client(project=self.project_id)
        return self._client

    def get(self, agent_id: str) -> dict[str, Any]:
        """Get the full configuration for an agent."""
        if agent_id in self._cache:
            return self._cache[agent_id]

        doc = self.client.collection(self.COLLECTION).document(agent_id).get()
        if not doc.exists:
            raise ConfigNotFoundError(f"Config not found for agent: {agent_id}")

        config = doc.to_dict()
        self._cache[agent_id] = config
        return config

    def get_value(self, agent_id: str, key: str, default: Any = None) -> Any:
        """Get a single config value for an agent."""
        config = self.get(agent_id)
        return config.get(key, default)

    def get_agent_model_metadata(self, agent_id: str) -> dict[str, Any]:
        """Get model version, temperature, and related metadata for an agent.

        This normalizes common config layouts so callers can rely on a stable
        output shape even if the stored Firestore document uses different key
        names.
        """
        config = self.get(agent_id)

        llm_config = config.get("llm", {})
        if not isinstance(llm_config, dict):
            llm_config = {}

        generation_config = config.get("generation", {})
        if not isinstance(generation_config, dict):
            generation_config = {}

        metadata = config.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}

        model_name = _first_non_none(
            llm_config.get("model_name"),
            llm_config.get("model"),
            config.get("model_name"),
            config.get("model"),
        )
        model_version = _first_non_none(
            llm_config.get("model_version"),
            llm_config.get("version"),
            config.get("model_version"),
            config.get("version"),
        )
        temperature = _first_non_none(
            generation_config.get("temperature"),
            llm_config.get("temperature"),
            config.get("temperature"),
        )

        return {
            "agent_id": agent_id,
            "model_name": model_name,
            "model_version": model_version,
            "temperature": temperature,
            "top_p": _first_non_none(
                generation_config.get("top_p"),
                llm_config.get("top_p"),
                config.get("top_p"),
            ),
            "top_k": _first_non_none(
                generation_config.get("top_k"),
                llm_config.get("top_k"),
                config.get("top_k"),
            ),
            "max_output_tokens": _first_non_none(
                generation_config.get("max_output_tokens"),
                llm_config.get("max_output_tokens"),
                config.get("max_output_tokens"),
            ),
            "metadata": metadata,
        }

    def set(self, agent_id: str, config: dict[str, Any]) -> None:
        """Set or update agent configuration."""
        self.client.collection(self.COLLECTION).document(agent_id).set(
            config, merge=True
        )
        self._cache[agent_id] = config
        logger.info("Updated config for agent: %s", agent_id)

    def watch(self, agent_id: str, callback: Callable[[dict[str, Any]], None]) -> None:
        """Watch for real-time config changes."""
        doc_ref = self.client.collection(self.COLLECTION).document(agent_id)

        def on_snapshot(doc_snapshot, changes, read_time):
            for doc in doc_snapshot:
                data = doc.to_dict()
                self._cache[agent_id] = data
                callback(data)

        watcher = doc_ref.on_snapshot(on_snapshot)
        self._watchers.append(watcher)

    def invalidate_cache(self, agent_id: str | None = None) -> None:
        """Invalidate cached config."""
        if agent_id:
            self._cache.pop(agent_id, None)
        else:
            self._cache.clear()


class ConfigNotFoundError(Exception):
    """Raised when agent config is not found in Firestore."""
    pass
