"""[S5] Vertex Extensions / Cloud Functions Wrapper.

Manages the registry of tools available to agents, including
OpenAPI-based extensions and Cloud Function tool bindings.
"""

import os
import logging
from typing import Any

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Manages agent tool discovery and invocation via Vertex Extensions."""

    def __init__(self, project_id: str | None = None, location: str = "us-central1"):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self.location = location
        self._registered_tools: dict[str, dict[str, Any]] = {}

    def register_openapi_tool(
        self,
        tool_id: str,
        openapi_spec_uri: str,
        auth_config: dict[str, Any] | None = None,
    ) -> None:
        """Register an OpenAPI-based tool extension."""
        self._registered_tools[tool_id] = {
            "type": "openapi",
            "spec_uri": openapi_spec_uri,
            "auth_config": auth_config or {},
        }
        logger.info("Registered OpenAPI tool: %s", tool_id)

    def register_function_tool(
        self,
        tool_id: str,
        function_uri: str,
        input_schema: dict[str, Any] | None = None,
    ) -> None:
        """Register a Cloud Function as a tool."""
        self._registered_tools[tool_id] = {
            "type": "function",
            "function_uri": function_uri,
            "input_schema": input_schema or {},
        }
        logger.info("Registered function tool: %s", tool_id)

    def get_tool(self, tool_id: str) -> dict[str, Any] | None:
        """Retrieve a registered tool by ID."""
        return self._registered_tools.get(tool_id)

    def list_tools(self, tool_type: str | None = None) -> list[dict[str, Any]]:
        """List all registered tools, optionally filtered by type."""
        tools = []
        for tid, config in self._registered_tools.items():
            if tool_type and config["type"] != tool_type:
                continue
            tools.append({"tool_id": tid, **config})
        return tools

    def invoke_tool(self, tool_id: str, parameters: dict[str, Any]) -> dict[str, Any]:
        """Invoke a registered tool with given parameters."""
        tool = self.get_tool(tool_id)
        if not tool:
            raise ValueError(f"Tool '{tool_id}' not found in registry")

        # TODO: Implement Vertex Extensions invocation
        logger.info("Invoking tool %s with params: %s", tool_id, parameters)
        raise NotImplementedError("Tool invocation pending Vertex Extensions integration")
