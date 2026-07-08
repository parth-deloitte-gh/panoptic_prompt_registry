"""Human-in-the-Loop (HITL) queue backed by Firestore."""

import os
import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


class HITLQueue:
    """Manages HITL exception approval queue via Firestore."""

    COLLECTION = "hitl_queue"

    def __init__(self):
        self.project_id = os.environ.get("GCP_PROJECT_ID")
        self._client = None

    @property
    def client(self):
        """Lazy-initialize Firestore client."""
        if self._client is None:
            from google.cloud import firestore
            self._client = firestore.AsyncClient(project=self.project_id)
        return self._client

    async def pending_count(self) -> int:
        """Count pending approval items."""
        try:
            query = self.client.collection(self.COLLECTION).where("status", "==", "pending")
            docs = query.stream()
            count = 0
            async for _ in docs:
                count += 1
            return count
        except Exception as e:
            logger.error("Failed to count pending items: %s", e)
            return 0

    async def list_pending(self) -> list[dict[str, Any]]:
        """List all pending HITL items."""
        try:
            query = (
                self.client.collection(self.COLLECTION)
                .where("status", "==", "pending")
                .order_by("created_at")
                .limit(50)
            )
            items = []
            async for doc in query.stream():
                data = doc.to_dict()
                data["id"] = doc.id
                items.append(data)
            return items
        except Exception as e:
            logger.error("Failed to list pending items: %s", e)
            return []

    async def approve(self, item_id: str) -> bool:
        """Approve a HITL item and resume agent execution."""
        return await self._update_status(item_id, "approved")

    async def reject(self, item_id: str) -> bool:
        """Reject a HITL item and cancel agent execution."""
        return await self._update_status(item_id, "rejected")

    async def _update_status(self, item_id: str, status: str) -> bool:
        """Update item status in Firestore."""
        try:
            doc_ref = self.client.collection(self.COLLECTION).document(item_id)
            doc = await doc_ref.get()
            if not doc.exists:
                return False
            await doc_ref.update({
                "status": status,
                "resolved_at": datetime.now(timezone.utc).isoformat(),
            })
            logger.info("HITL item %s -> %s", item_id, status)
            return True
        except Exception as e:
            logger.error("Failed to update item %s: %s", item_id, e)
            return False
