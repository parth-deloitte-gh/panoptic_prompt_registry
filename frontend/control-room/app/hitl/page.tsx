"use client";

import { useState, useEffect } from "react";

interface HITLItem {
  id: string;
  agent_id: string;
  action: string;
  reason: string;
  created_at: string;
  status: string;
}

const BFF_URL = process.env.NEXT_PUBLIC_BFF_URL || "http://localhost:8081";

export default function HITLPage() {
  const [items, setItems] = useState<HITLItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchQueue();
  }, []);

  async function fetchQueue() {
    try {
      const res = await fetch(`${BFF_URL}/api/v1/hitl/queue`);
      const data = await res.json();
      setItems(data);
    } catch (err) {
      console.error("Failed to fetch HITL queue:", err);
    } finally {
      setLoading(false);
    }
  }

  async function handleAction(itemId: string, action: "approve" | "reject") {
    try {
      await fetch(`${BFF_URL}/api/v1/hitl/${itemId}/${action}`, { method: "POST" });
      setItems((prev) => prev.filter((item) => item.id !== itemId));
    } catch (err) {
      console.error(`Failed to ${action} item:`, err);
    }
  }

  if (loading) {
    return <div className="p-8 text-center">Loading HITL Queue...</div>;
  }

  return (
    <main className="min-h-screen bg-gray-950 text-white p-8">
      <h1 className="text-3xl font-bold mb-2">Human-in-the-Loop Approvals</h1>
      <p className="text-gray-400 mb-8">
        Review and approve or reject agent actions that require human oversight.
      </p>

      {items.length === 0 ? (
        <div className="bg-gray-900 rounded-lg p-8 text-center text-gray-500">
          No pending approvals. All clear!
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <div key={item.id} className="bg-gray-900 rounded-lg p-6 border border-gray-800">
              <div className="flex justify-between items-start">
                <div>
                  <h3 className="font-semibold text-lg">
                    <span className="text-blue-400">{item.agent_id}</span> → {item.action}
                  </h3>
                  <p className="text-gray-400 mt-1">{item.reason}</p>
                  <p className="text-xs text-gray-600 mt-2">
                    Created: {new Date(item.created_at).toLocaleString()}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => handleAction(item.id, "approve")}
                    className="px-4 py-2 bg-green-600 rounded hover:bg-green-700 text-sm font-medium"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => handleAction(item.id, "reject")}
                    className="px-4 py-2 bg-red-600 rounded hover:bg-red-700 text-sm font-medium"
                  >
                    Reject
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
