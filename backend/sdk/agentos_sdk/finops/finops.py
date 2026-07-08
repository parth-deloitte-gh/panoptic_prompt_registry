"""[S7] BigQuery Streaming Cost Tracker Wrapper.

Streams per-invocation cost events to BigQuery for real-time
FinOps dashboards and budget alerting.
"""

import os
import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


class CostTracker:
    """Streams agent cost events to BigQuery for FinOps tracking."""

    DATASET = "agentos_finops"
    TABLE = "invocation_costs"

    def __init__(self, project_id: str | None = None):
        self.project_id = project_id or os.environ.get("GCP_PROJECT_ID")
        self._client = None

    @property
    def client(self):
        """Lazy-initialize BigQuery client."""
        if self._client is None:
            from google.cloud import bigquery
            self._client = bigquery.Client(project=self.project_id)
        return self._client

    def track_invocation(
        self,
        agent_id: str,
        input_tokens: int,
        output_tokens: int,
        model: str = "gemini-2.5-pro",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Stream a cost event to BigQuery."""
        cost = self._estimate_cost(model, input_tokens, output_tokens)
        row = {
            "agent_id": agent_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_usd": cost,
            "project_id": self.project_id,
            "metadata": metadata or {},
        }

        table_ref = f"{self.project_id}.{self.DATASET}.{self.TABLE}"
        try:
            errors = self.client.insert_rows_json(table_ref, [row])
            if errors:
                logger.error("BigQuery insert errors: %s", errors)
        except Exception as e:
            logger.error("Failed to stream cost event: %s", e)

    def get_agent_cost(self, agent_id: str, days: int = 7) -> float:
        """Query total cost for an agent over the past N days."""
        query = f"""
            SELECT COALESCE(SUM(estimated_cost_usd), 0) as total
            FROM `{self.project_id}.{self.DATASET}.{self.TABLE}`
            WHERE agent_id = @agent_id
            AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
        """
        from google.cloud.bigquery import QueryJobConfig, ScalarQueryParameter
        job_config = QueryJobConfig(
            query_parameters=[
                ScalarQueryParameter("agent_id", "STRING", agent_id),
            ]
        )
        try:
            result = self.client.query(query, job_config=job_config).result()
            row = next(iter(result), None)
            return float(row.total) if row else 0.0
        except Exception as e:
            logger.error("Cost query failed: %s", e)
            return 0.0

    def _estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost based on model pricing (approximate)."""
        # Pricing per 1K tokens (approximate Gemini 2.5 Pro pricing)
        pricing = {
            "gemini-2.5-pro": {"input": 0.00125, "output": 0.005},
            "gemini-2.5-flash": {"input": 0.000075, "output": 0.0003},
        }
        rates = pricing.get(model, pricing["gemini-2.5-pro"])
        return (input_tokens / 1000 * rates["input"]) + (output_tokens / 1000 * rates["output"])
