"""Billing aggregation service using BigQuery."""

import os
import logging
from typing import Any

logger = logging.getLogger(__name__)


class BillingAggregator:
    """Aggregates agent costs from BigQuery billing export."""

    def __init__(self):
        self.project_id = os.environ.get("GCP_PROJECT_ID")
        self.dataset = os.environ.get("BILLING_DATASET", "billing_export")
        self._client = None

    @property
    def client(self):
        """Lazy-initialize BigQuery client."""
        if self._client is None:
            from google.cloud import bigquery
            self._client = bigquery.Client(project=self.project_id)
        return self._client

    async def cost_today(self) -> float:
        """Get total agent cost for today in USD."""
        query = f"""
            SELECT COALESCE(SUM(cost), 0) as total_cost
            FROM `{self.project_id}.{self.dataset}.gcp_billing_export`
            WHERE DATE(usage_start_time) = CURRENT_DATE()
            AND labels.key = 'managed_by' AND labels.value = 'agentos'
        """
        try:
            result = self.client.query(query).result()
            row = next(iter(result), None)
            return float(row.total_cost) if row else 0.0
        except Exception as e:
            logger.error("Failed to query billing: %s", e)
            return 0.0

    async def get_breakdown(self, days: int = 7) -> dict[str, Any]:
        """Get cost breakdown by agent and team for the past N days."""
        query = f"""
            SELECT
                labels.value as agent_id,
                SUM(cost) as total_cost,
                COUNT(*) as invocation_count
            FROM `{self.project_id}.{self.dataset}.gcp_billing_export`
            WHERE DATE(usage_start_time) >= DATE_SUB(CURRENT_DATE(), INTERVAL {days} DAY)
            AND labels.key = 'agent_id'
            GROUP BY agent_id
            ORDER BY total_cost DESC
        """
        try:
            result = self.client.query(query).result()
            return {
                "period_days": days,
                "agents": [
                    {
                        "agent_id": row.agent_id,
                        "total_cost_usd": float(row.total_cost),
                        "invocations": row.invocation_count,
                    }
                    for row in result
                ],
            }
        except Exception as e:
            logger.error("Failed to query billing breakdown: %s", e)
            return {"period_days": days, "agents": []}
