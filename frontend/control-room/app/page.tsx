"use client";

import { useState, useEffect } from "react";

interface AgentMetric {
  agentId: string;
  status: string;
  invocations: number;
  costUsd: number;
}

interface DashboardSummary {
  total_agents: number;
  active_invocations: number;
  pending_approvals: number;
  cost_today_usd: number;
}

const BFF_URL = process.env.NEXT_PUBLIC_BFF_URL || "http://localhost:8081";

export default function ControlRoomPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [agents, setAgents] = useState<AgentMetric[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function fetchDashboard() {
      try {
        const res = await fetch(`${BFF_URL}/api/v1/dashboard/summary`);
        const data = await res.json();
        setSummary(data);
      } catch (err) {
        console.error("Failed to fetch dashboard:", err);
      } finally {
        setLoading(false);
      }
    }
    fetchDashboard();
  }, []);

  async function killAgent(agentId: string) {
    if (!confirm(`Kill agent "${agentId}"? This scales it to zero immediately.`)) return;
    try {
      await fetch(`${BFF_URL}/api/v1/agents/${agentId}/kill`, { method: "POST" });
      setAgents((prev) =>
        prev.map((a) => (a.agentId === agentId ? { ...a, status: "killed" } : a))
      );
    } catch (err) {
      console.error("Kill failed:", err);
    }
  }

  if (loading) {
    return <div className="p-8 text-center">Loading Control Room...</div>;
  }

  return (
    <main className="min-h-screen bg-gray-950 text-white p-8">
      <h1 className="text-3xl font-bold mb-8">AgentOS Control Room</h1>

      {/* Summary Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
        <MetricCard label="Total Agents" value={summary?.total_agents ?? 0} />
        <MetricCard label="Active Invocations" value={summary?.active_invocations ?? 0} />
        <MetricCard label="Pending Approvals" value={summary?.pending_approvals ?? 0} color="yellow" />
        <MetricCard label="Cost Today (USD)" value={`$${(summary?.cost_today_usd ?? 0).toFixed(2)}`} color="green" />
      </div>

      {/* Agent Grid */}
      <section>
        <h2 className="text-xl font-semibold mb-4">Agent Registry</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-gray-700">
                <th className="p-3">Agent ID</th>
                <th className="p-3">Status</th>
                <th className="p-3">Invocations</th>
                <th className="p-3">Cost (USD)</th>
                <th className="p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {agents.length === 0 ? (
                <tr>
                  <td colSpan={5} className="p-3 text-gray-500 text-center">
                    No agents registered yet.
                  </td>
                </tr>
              ) : (
                agents.map((agent) => (
                  <tr key={agent.agentId} className="border-b border-gray-800">
                    <td className="p-3 font-mono">{agent.agentId}</td>
                    <td className="p-3">
                      <StatusBadge status={agent.status} />
                    </td>
                    <td className="p-3">{agent.invocations}</td>
                    <td className="p-3">${agent.costUsd.toFixed(2)}</td>
                    <td className="p-3">
                      <button
                        onClick={() => killAgent(agent.agentId)}
                        className="px-3 py-1 bg-red-600 rounded text-sm hover:bg-red-700"
                      >
                        Kill
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

function MetricCard({ label, value, color = "blue" }: { label: string; value: string | number; color?: string }) {
  const colorMap: Record<string, string> = {
    blue: "border-blue-500",
    green: "border-green-500",
    yellow: "border-yellow-500",
    red: "border-red-500",
  };
  return (
    <div className={`bg-gray-900 border-l-4 ${colorMap[color]} rounded-lg p-4`}>
      <p className="text-sm text-gray-400">{label}</p>
      <p className="text-2xl font-bold mt-1">{value}</p>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    active: "bg-green-700 text-green-200",
    paused: "bg-yellow-700 text-yellow-200",
    error: "bg-red-700 text-red-200",
  };
  return (
    <span className={`px-2 py-1 rounded text-xs ${styles[status] || "bg-gray-700 text-gray-300"}`}>
      {status}
    </span>
  );
}
