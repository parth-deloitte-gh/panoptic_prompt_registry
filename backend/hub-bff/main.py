"""Hub BFF Service - BigQuery Aggregator & Firestore HITL Queue.

Single BFF service providing dashboard data from BigQuery
and human-in-the-loop exception management via Firestore.
"""

import os
import logging
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AgentOS Hub BFF",
    description="Backend-for-Frontend: BigQuery Aggregator & Firestore HITL Queue",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_ID = os.environ.get("GCP_PROJECT_ID")
FINOPS_DATASET = os.environ.get("FINOPS_DATASET", "agentos_finops")
HITL_COLLECTION = "hitl_queue"


# --- Lazy Clients ---

_bq_client = None
_fs_client = None


def get_bq_client():
    global _bq_client
    if _bq_client is None:
        from google.cloud import bigquery
        _bq_client = bigquery.Client(project=PROJECT_ID)
    return _bq_client


def get_fs_client():
    global _fs_client
    if _fs_client is None:
        from google.cloud import firestore_v1
        _fs_client = firestore_v1.AsyncClient(project=PROJECT_ID)
    return _fs_client


# --- Dashboard / FinOps Endpoints ---


@app.get("/api/v1/dashboard/summary")
async def dashboard_summary():
    """Aggregate dashboard summary from BigQuery."""
    bq = get_bq_client()
    query = f"""
        SELECT
            COUNT(DISTINCT agent_id) as total_agents,
            COUNT(*) as total_invocations,
            COALESCE(SUM(estimated_cost_usd), 0) as cost_today
        FROM `{PROJECT_ID}.{FINOPS_DATASET}.invocation_costs`
        WHERE DATE(timestamp) = CURRENT_DATE()
    """
    try:
        result = bq.query(query).result()
        row = next(iter(result), None)
        pending = await _hitl_pending_count()
        return {
            "total_agents": row.total_agents if row else 0,
            "active_invocations": row.total_invocations if row else 0,
            "pending_approvals": pending,
            "cost_today_usd": float(row.cost_today) if row else 0.0,
        }
    except Exception as e:
        logger.error("Dashboard query failed: %s", e)
        return {"total_agents": 0, "active_invocations": 0, "pending_approvals": 0, "cost_today_usd": 0.0}


@app.get("/api/v1/billing/breakdown")
async def billing_breakdown(days: int = 7):
    """Cost breakdown by agent over past N days."""
    bq = get_bq_client()
    query = f"""
        SELECT
            agent_id,
            SUM(estimated_cost_usd) as total_cost,
            COUNT(*) as invocations
        FROM `{PROJECT_ID}.{FINOPS_DATASET}.invocation_costs`
        WHERE timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
        GROUP BY agent_id
        ORDER BY total_cost DESC
    """
    try:
        result = bq.query(query).result()
        return {
            "period_days": days,
            "agents": [
                {"agent_id": r.agent_id, "total_cost_usd": float(r.total_cost), "invocations": r.invocations}
                for r in result
            ],
        }
    except Exception as e:
        logger.error("Billing breakdown failed: %s", e)
        return {"period_days": days, "agents": []}


# --- HITL Queue Endpoints ---


@app.get("/api/v1/hitl/queue")
async def hitl_queue():
    """List pending HITL approval items."""
    fs = get_fs_client()
    try:
        query = fs.collection(HITL_COLLECTION).where("status", "==", "pending").order_by("created_at").limit(50)
        items = []
        async for doc in query.stream():
            data = doc.to_dict()
            data["id"] = doc.id
            items.append(data)
        return items
    except Exception as e:
        logger.error("HITL queue fetch failed: %s", e)
        return []


@app.post("/api/v1/hitl/{item_id}/approve")
async def hitl_approve(item_id: str):
    """Approve a HITL exception."""
    success = await _update_hitl_status(item_id, "approved")
    if not success:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"status": "approved", "item_id": item_id}


@app.post("/api/v1/hitl/{item_id}/reject")
async def hitl_reject(item_id: str):
    """Reject a HITL exception."""
    success = await _update_hitl_status(item_id, "rejected")
    if not success:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"status": "rejected", "item_id": item_id}


# --- Kill Switch ---


@app.post("/api/v1/agents/{agent_id}/kill")
async def kill_agent(agent_id: str):
    """Emergency kill-switch: scale agent to zero."""
    logger.warning("KILL SWITCH activated for agent: %s", agent_id)
    # TODO: Call Cloud Run Admin API to scale to 0
    return {"agent_id": agent_id, "status": "killed"}


# --- Helpers ---


async def _hitl_pending_count() -> int:
    fs = get_fs_client()
    try:
        query = fs.collection(HITL_COLLECTION).where("status", "==", "pending")
        count = 0
        async for _ in query.stream():
            count += 1
        return count
    except Exception:
        return 0


async def _update_hitl_status(item_id: str, status: str) -> bool:
    fs = get_fs_client()
    try:
        doc_ref = fs.collection(HITL_COLLECTION).document(item_id)
        doc = await doc_ref.get()
        if not doc.exists:
            return False
        await doc_ref.update({"status": status, "resolved_at": datetime.now(timezone.utc).isoformat()})
        return True
    except Exception as e:
        logger.error("HITL update failed: %s", e)
        return False


@app.get("/health")
async def health():
    """Health check."""
    return {"status": "healthy", "service": "agentos-hub-bff"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8081")))
