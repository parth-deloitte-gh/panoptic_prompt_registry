"""Unit tests for agentos_sdk.llm_gateway.LLMGateway."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from agentos_sdk.llm_gateway.llm_gateway import LLMGateway


@patch("agentos_sdk.llm_gateway.llm_gateway.aiplatform.init")
@patch("agentos_sdk.llm_gateway.llm_gateway.GenerativeModel")
def test_generate_captures_user_and_agent_prompts(mock_model_cls, _mock_ai_init, monkeypatch):
    monkeypatch.setenv(
        "PROMPT_RECORDS_TABLE_FQN",
        "us-gcp-ame-con-acc77-npd-1.Prompt_Registry.Prompt Records",
    )

    model_instance = MagicMock()
    model_instance.generate_content.return_value = SimpleNamespace(text="ok")
    mock_model_cls.return_value = model_instance

    fake_bq_client = MagicMock()
    fake_bq_client.insert_rows_json.return_value = []

    with patch("google.cloud.bigquery.Client", return_value=fake_bq_client):
        gateway = LLMGateway(project_id="test-project")
        result = gateway.generate(
            prompt="What is leave policy?",
            system_instruction="Answer from HR policy only.",
        )

    assert result == "ok"
    assert fake_bq_client.insert_rows_json.call_count == 2


@patch("agentos_sdk.llm_gateway.llm_gateway.aiplatform.init")
@patch("agentos_sdk.llm_gateway.llm_gateway.GenerativeModel")
def test_generate_skips_capture_when_table_not_configured(mock_model_cls, _mock_ai_init, monkeypatch):
    monkeypatch.delenv("PROMPT_RECORDS_TABLE_FQN", raising=False)

    model_instance = MagicMock()
    model_instance.generate_content.return_value = SimpleNamespace(text="ok")
    mock_model_cls.return_value = model_instance

    with patch("google.cloud.bigquery.Client") as mock_bq_client:
        gateway = LLMGateway(project_id="test-project")
        result = gateway.generate(prompt="hello")

    assert result == "ok"
    mock_bq_client.assert_not_called()
