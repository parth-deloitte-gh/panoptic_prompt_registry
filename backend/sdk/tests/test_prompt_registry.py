"""Unit tests for agentos_sdk.prompt_registry.PromptRegistry.

All Vertex AI API calls are mocked — no GCP credentials required.

Run:
    cd backend/sdk
    pip install -e ".[dev]"
    pytest tests/test_prompt_registry.py -v
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from agentos_sdk.prompt_registry.prompt_management import (
    DeletePrompt,
    GetPrompt,
    PromptRegistry,
    RecordPrompt,
)


# ---------------------------------------------------------------------------
# Helpers / shared fixtures
# ---------------------------------------------------------------------------

PROJECT = "us-gcp-ame-con-3d2-npd-1"
LOCATION = "us-central1"


def _make_registry() -> PromptRegistry:
    return PromptRegistry(project_id=PROJECT, location=LOCATION)


def _fake_raw_prompt(
    prompt_id: str = "prompt-123",
    version_id: str = "1",
    prompt_name: str = "test-prompt",
    model_name: str = "gemini-2.5-flash",
    system_instruction_text: str = "You are a helpful agent.",
    prompt_data: str = "Answer: {user_query}",
) -> SimpleNamespace:
    """Build a fake Vertex AI prompt resource object."""
    part = SimpleNamespace(text=system_instruction_text)
    sys_instruction = SimpleNamespace(parts=[part])
    return SimpleNamespace(
        prompt_id=prompt_id,
        version_id=version_id,
        prompt_name=prompt_name,
        model_name=model_name,
        system_instruction=sys_instruction,
        prompt_data=prompt_data,
    )


# ---------------------------------------------------------------------------
# __init__ tests
# ---------------------------------------------------------------------------

class TestInit:
    def test_explicit_project_and_location(self):
        registry = PromptRegistry(project_id=PROJECT, location="us-east1")
        assert registry.project_id == PROJECT
        assert registry.location == "us-east1"

    def test_location_defaults_to_us_central1(self):
        registry = PromptRegistry(project_id=PROJECT)
        assert registry.location == "us-central1"

    def test_project_from_env_var_gcp_project_id(self, monkeypatch):
        monkeypatch.setenv("GCP_PROJECT_ID", "env-project")
        # empty string is falsy → falls through to env var
        registry = PromptRegistry(project_id="")
        assert registry.project_id == "env-project"

    def test_missing_project_id_raises(self, monkeypatch):
        monkeypatch.delenv("GCP_PROJECT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
        with pytest.raises(ValueError, match="project_id is required"):
            PromptRegistry(project_id="")

    def test_cache_starts_empty(self):
        registry = _make_registry()
        assert registry._cache == {}


# ---------------------------------------------------------------------------
# save_prompt tests
# ---------------------------------------------------------------------------

class TestSavePrompt:
    @patch("agentos_sdk.prompt_registry.prompt_management.PromptRegistry._ensure_init")
    def test_returns_saved_prompt(self, mock_init):
        registry = _make_registry()

        fake_resource = SimpleNamespace(
            prompt_id="prompt-abc",
            version_id="1",
            prompt_name="agent_os_test_prompt",
        )

        mock_prompts = MagicMock()
        mock_prompts.create_version.return_value = fake_resource

        mock_prompt_cls = MagicMock()
        mock_gen_config = MagicMock()

        with (
            patch.dict("sys.modules", {
                "vertexai.preview.prompts": mock_prompts,
                "vertexai.preview": MagicMock(prompts=mock_prompts),
            }),
            patch("agentos_sdk.prompt_registry.prompt_management.PromptRegistry._ensure_init"),
        ):
            # Re-import after patching
            import importlib
            import agentos_sdk.prompt_registry.prompt_management as mod
            with (
                patch.object(mod, "__builtins__", __builtins__),
                patch("builtins.__import__", side_effect=_mock_import(
                    mock_prompts, mock_prompt_cls, mock_gen_config
                )),
            ):
                result = registry.save_prompt(
                    prompt_name="agent_os_test_prompt",
                    system_instruction="You are a helpdesk agent.",
                    model_name="gemini-2.5-flash",
                    prompt_data="Answer: {user_query}",
                )

        assert isinstance(result, RecordPrompt)
        assert result.prompt_id == "prompt-abc"
        assert result.version_id == "1"
        assert result.prompt_name == "agent_os_test_prompt"
        assert result.model_name == "gemini-2.5-flash"

    def test_save_prompt_with_defaults(self):
        """save_prompt uses gemini-2.5-flash and temperature=1.0 by default."""
        registry = _make_registry()

        fake_resource = SimpleNamespace(
            prompt_id="p1", version_id="1", prompt_name="my-prompt"
        )

        captured = {}

        def fake_create_version(prompt):
            captured["prompt"] = prompt
            return fake_resource

        with _patch_vertex(fake_create_version=fake_create_version):
            result = registry.save_prompt(
                prompt_name="my-prompt",
                system_instruction="Be helpful.",
            )

        assert result.model_name == "gemini-2.5-flash"
        assert result.prompt_id == "p1"

    def test_save_prompt_custom_model(self):
        registry = _make_registry()
        fake_resource = SimpleNamespace(
            prompt_id="p2", version_id="1", prompt_name="flash-prompt"
        )

        with _patch_vertex(fake_create_version=lambda prompt: fake_resource):
            result = registry.save_prompt(
                prompt_name="flash-prompt",
                system_instruction="You are an assistant.",
                model_name="gemini-2.5-pro",
            )

        assert result.model_name == "gemini-2.5-pro"

    def test_save_prompt_with_markdown_and_template_data(self):
        """save_prompt accepts richer prompt content and returns prompt metadata."""
        registry = _make_registry()
        fake_resource = SimpleNamespace(
            prompt_id="prompt-markdown-001",
            version_id="7",
            prompt_name="triage-agent-markdown",
        )

        with _patch_vertex(fake_create_version=lambda prompt: fake_resource):
            result = registry.save_prompt(
                prompt_name="triage-agent-markdown",
                system_instruction=(
                    "# Role\n"
                    "You are a triage assistant.\n\n"
                    "## Rules\n"
                    "- Ask one clarifying question\n"
                    "- Return severity as LOW|MEDIUM|HIGH"
                ),
                prompt_data='{"ticket":"{ticket}","context":"{context}"}',
            )

        assert result.prompt_id == "prompt-markdown-001"
        assert result.version_id == "7"
        assert result.prompt_name == "triage-agent-markdown"

    def test_save_prompt_falls_back_to_input_prompt_name_when_missing_in_response(self):
        registry = _make_registry()
        fake_resource = SimpleNamespace(
            prompt_id="prompt-fallback-001",
            version_id="2",
            prompt_name=None,
        )

        with _patch_vertex(fake_create_version=lambda prompt: fake_resource):
            result = registry.save_prompt(
                prompt_name="fallback-name",
                system_instruction="Be precise.",
            )

        assert result.prompt_id == "prompt-fallback-001"
        assert result.version_id == "2"
        assert result.prompt_name == "fallback-name"


# ---------------------------------------------------------------------------
# get_prompt tests
# ---------------------------------------------------------------------------

class TestGetPrompt:
    def test_returns_loaded_prompt_fields(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(
            prompt_id="prompt-xyz",
            version_id="3",
            prompt_name="my-agent",
            model_name="gemini-2.5-flash",
            system_instruction_text="You help users.",
            prompt_data="Query: {q}",
        )

        with _patch_vertex(fake_get=lambda prompt_id: raw):
            loaded = registry.get_prompt("prompt-xyz")

        assert isinstance(loaded, GetPrompt)
        assert loaded.prompt_id == "prompt-xyz"
        assert loaded.version_id == "3"
        assert loaded.prompt_name == "my-agent"
        assert loaded.model_name == "gemini-2.5-flash"
        assert loaded.system_instruction == "You help users."
        assert loaded.prompt_data == "Query: {q}"

    def test_system_instruction_without_parts_falls_back_to_str(self):
        """When system_instruction has no .parts, falls back to str()."""
        registry = _make_registry()
        raw = _fake_raw_prompt()
        raw.system_instruction = "plain string instruction"  # no .parts attr

        with _patch_vertex(fake_get=lambda prompt_id: raw):
            loaded = registry.get_prompt("prompt-123")

        assert loaded.system_instruction == "plain string instruction"

    def test_null_prompt_data_returns_none(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(prompt_data=None)
        raw.prompt_data = None

        with _patch_vertex(fake_get=lambda prompt_id: raw):
            loaded = registry.get_prompt("prompt-123")

        assert loaded.prompt_data is None

    def test_result_is_cached_after_first_call(self):
        registry = _make_registry()
        raw = _fake_raw_prompt()
        call_count = {"n": 0}

        def counting_get(prompt_id):
            call_count["n"] += 1
            return raw

        with _patch_vertex(fake_get=counting_get):
            first = registry.get_prompt("prompt-123")
            second = registry.get_prompt("prompt-123")

        # Vertex API called exactly once; second result comes from cache
        assert call_count["n"] == 1
        assert first is second

    def test_cache_miss_calls_vertex_again(self):
        registry = _make_registry()
        raw = _fake_raw_prompt()
        call_count = {"n": 0}

        def counting_get(prompt_id):
            call_count["n"] += 1
            return _fake_raw_prompt(prompt_id=prompt_id)

        with _patch_vertex(fake_get=counting_get):
            registry.get_prompt("prompt-aaa")
            registry.get_prompt("prompt-bbb")

        assert call_count["n"] == 2

    @pytest.mark.parametrize(
        "prompt_id,prompt_name,system_instruction,prompt_data",
        [
            (
                "prompt-markdown-001",
                "triage-agent-markdown",
                "# Triage\nClassify incident severity and next step.",
                "Ticket: {ticket_id}",
            ),
            (
                "prompt-structured-002",
                "extractor-agent-json",
                "Return strict JSON with keys: intent, entities, confidence.",
                '{"utterance":"{user_query}","locale":"{locale}"}',
            ),
        ],
    )
    def test_get_prompt_by_prompt_id_for_different_prompt_types(
        self,
        prompt_id,
        prompt_name,
        system_instruction,
        prompt_data,
    ):
        registry = _make_registry()
        raw = _fake_raw_prompt(
            prompt_id=prompt_id,
            version_id="1",
            prompt_name=prompt_name,
            model_name="gemini-2.5-flash",
            system_instruction_text=system_instruction,
            prompt_data=prompt_data,
        )

        with _patch_vertex(fake_get=lambda **kwargs: raw):
            loaded = registry.get_prompt(prompt_id)

        assert loaded.prompt_id == prompt_id
        assert loaded.prompt_name == prompt_name
        assert loaded.system_instruction == system_instruction
        assert loaded.prompt_data == prompt_data

    def test_get_prompt_uses_list_fallback_when_prompt_name_missing(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(
            prompt_id="7719750578330402816",
            version_id="5",
            prompt_name=None,
        )
        list_item = SimpleNamespace(
            prompt_id="7719750578330402816",
            prompt_name="helpdesk-agent",
            model_name="gemini-2.5-flash",
        )

        with _patch_vertex(
            fake_get=lambda **kwargs: raw,
            fake_list=lambda: [list_item],
        ):
            loaded = registry.get_prompt("7719750578330402816")

        assert loaded.prompt_id == "7719750578330402816"
        assert loaded.version_id == "5"
        assert loaded.prompt_name == "helpdesk-agent"

    def test_get_prompt_defaults_version_to_1_when_missing(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(prompt_id="prompt-no-version", version_id="", prompt_name="my-agent")
        raw.version_id = None

        with _patch_vertex(fake_get=lambda **kwargs: raw):
            loaded = registry.get_prompt("prompt-no-version")

        assert loaded.prompt_id == "prompt-no-version"
        assert loaded.version_id == "1"
        assert loaded.prompt_name == "my-agent"

    def test_get_prompt_uses_list_versions_fallback_when_version_missing(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(prompt_id="prompt-ver-fallback", version_id="", prompt_name="agent")
        raw.version_id = None
        fake_versions = [
            SimpleNamespace(version_id="1"),
            SimpleNamespace(version_id="2"),
            SimpleNamespace(version_id="3"),
        ]

        with _patch_vertex(
            fake_get=lambda **kwargs: raw,
            fake_list_versions=lambda **kwargs: fake_versions,
        ):
            loaded = registry.get_prompt("prompt-ver-fallback")

        assert loaded.prompt_id == "prompt-ver-fallback"
        assert loaded.version_id == "3"
        assert loaded.prompt_name == "agent"


# ---------------------------------------------------------------------------
# list_prompts tests
# ---------------------------------------------------------------------------

class TestListPrompts:
    def test_returns_list_of_dicts(self):
        registry = _make_registry()
        fake_items = [
            SimpleNamespace(prompt_id="p1", prompt_name="agent-1", model_name="gemini-2.5-flash"),
            SimpleNamespace(prompt_id="p2", prompt_name="agent-2", model_name="gemini-2.5-pro"),
        ]

        with _patch_vertex(fake_list=lambda: fake_items):
            results = registry.list_prompts()

        assert len(results) == 2
        assert results[0] == {"prompt_id": "p1", "prompt_name": "agent-1", "model_name": "gemini-2.5-flash"}
        assert results[1] == {"prompt_id": "p2", "prompt_name": "agent-2", "model_name": "gemini-2.5-pro"}

    def test_empty_registry_returns_empty_list(self):
        registry = _make_registry()

        with _patch_vertex(fake_list=lambda: []):
            results = registry.list_prompts()

        assert results == []


# ---------------------------------------------------------------------------
# delete_prompt tests
# ---------------------------------------------------------------------------

class TestDeletePrompt:
    def test_delete_prompt_returns_deleted_prompt(self):
        registry = _make_registry()
        delete_called = {"count": 0}

        def fake_delete(prompt_id):
            delete_called["count"] += 1

        with _patch_vertex(fake_delete=fake_delete):
            result = registry.delete_prompt("prompt-123")

        assert isinstance(result, DeletePrompt)
        assert result.prompt_id == "prompt-123"
        assert delete_called["count"] == 1

    def test_delete_prompt_clears_cache(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(prompt_id="prompt-xyz")

        # First, load a prompt into cache
        with _patch_vertex(fake_get=lambda prompt_id: raw):
            registry.get_prompt("prompt-xyz")

        assert "prompt-xyz" in registry._cache

        # Then delete it
        with _patch_vertex(fake_delete=lambda prompt_id: None):
            registry.delete_prompt("prompt-xyz")

        # Cache should be cleared
        assert "prompt-xyz" not in registry._cache


# ---------------------------------------------------------------------------
# delete_version tests
# ---------------------------------------------------------------------------

class TestDeleteVersion:
    def test_delete_version_returns_deleted_prompt(self):
        registry = _make_registry()
        delete_version_called = {"count": 0}

        def fake_delete_version(prompt_id, version_id):
            delete_version_called["count"] += 1

        with _patch_vertex(fake_delete_version=fake_delete_version):
            result = registry.delete_version("prompt-456", "version-2")

        assert isinstance(result, DeletePrompt)
        assert result.prompt_id == "prompt-456"
        assert delete_version_called["count"] == 1

    def test_delete_version_clears_cache(self):
        registry = _make_registry()
        raw = _fake_raw_prompt(prompt_id="prompt-xyz", version_id="1")

        # First, load a prompt into cache
        with _patch_vertex(fake_get=lambda prompt_id: raw):
            registry.get_prompt("prompt-xyz")

        assert "prompt-xyz" in registry._cache

        # Then delete a version
        with _patch_vertex(fake_delete_version=lambda prompt_id, version_id: None):
            registry.delete_version("prompt-xyz", "1")

        # Cache should be cleared
        assert "prompt-xyz" not in registry._cache



from contextlib import contextmanager


@contextmanager
def _patch_vertex(
    fake_create_version=None,
    fake_get=None,
    fake_list=None,
    fake_list_versions=None,
    fake_delete=None,
    fake_delete_version=None,
):
    """Context manager that patches all Vertex AI surface calls.

    Uses ``sys.modules`` injection so the lazy imports inside
    PromptRegistry resolve to our fakes without needing vertexai installed.
    """
    mock_prompts_module = MagicMock()

    if fake_create_version:
        mock_prompts_module.create_version.side_effect = fake_create_version
    if fake_get:
        mock_prompts_module.get.side_effect = fake_get
    if fake_list:
        mock_prompts_module.list.side_effect = fake_list
    if fake_list_versions:
        mock_prompts_module.list_versions.side_effect = fake_list_versions
    if fake_delete:
        mock_prompts_module.delete.side_effect = fake_delete
    if fake_delete_version:
        mock_prompts_module.delete_version.side_effect = fake_delete_version

    mock_vertexai = MagicMock()
    mock_gen_config = MagicMock(return_value=MagicMock())
    mock_prompt_cls = MagicMock(return_value=MagicMock())

    modules = {
        "vertexai": mock_vertexai,
        "vertexai.init": mock_vertexai.init,
        "vertexai.preview": MagicMock(prompts=mock_prompts_module),
        "vertexai.preview.prompts": mock_prompts_module,
        "vertexai.generative_models": MagicMock(
            GenerationConfig=mock_gen_config
        ),
    }
    # Patch Prompt class on the module as well
    mock_prompts_module.Prompt = mock_prompt_cls

    with patch.dict("sys.modules", modules):
        # Reset _initialised so _ensure_init runs through our mocked vertexai
        yield


def _mock_import(mock_prompts, mock_prompt_cls, mock_gen_config):
    """Fallback import side-effect — not used in the clean _patch_vertex path."""
    real_import = __builtins__.__import__ if hasattr(__builtins__, "__import__") else __import__

    def _import(name, *args, **kwargs):
        if name == "vertexai.preview.prompts":
            return mock_prompts
        if name == "vertexai.generative_models":
            m = MagicMock()
            m.GenerationConfig = mock_gen_config
            return m
        return real_import(name, *args, **kwargs)

    return _import
