import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { summariesApi } from "../api/summaries";
import { documentsApi } from "../api/documents";
import { useAuth } from "../context/AuthContext";
import type { SummaryStatsResponse, SummaryWithDocument, Document } from "../types";

function StatCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <p className="text-sm text-gray-500">{label}</p>
      <p className="text-3xl font-bold text-gray-900 mt-1">{value}</p>
    </div>
  );
}

function TypeBadge({ type }: { type: string }) {
  const colors: Record<string, string> = {
    short: "bg-green-100 text-green-700",
    medium: "bg-blue-100 text-blue-700",
    detailed: "bg-purple-100 text-purple-700",
  };
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${colors[type] ?? "bg-gray-100 text-gray-600"}`}>
      {type}
    </span>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState<SummaryStatsResponse | null>(null);
  const [recent, setRecent] = useState<SummaryWithDocument[]>([]);
  const [docs, setDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      summariesApi.stats(),
      summariesApi.history(1, 5),
      documentsApi.list(1, 5),
    ])
      .then(([s, h, d]) => {
        setStats(s);
        setRecent(h.items);
        setDocs(d.items);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64 text-gray-400">Loading…</div>
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-xl font-semibold text-gray-900">
          Welcome back, {user?.username}
        </h2>
        <p className="text-gray-500 text-sm mt-0.5">Here's your activity overview.</p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Total summaries" value={stats?.total_summaries ?? 0} />
        <StatCard label="Documents summarised" value={stats?.total_documents_summarised ?? 0} />
        <StatCard label="Short" value={stats?.by_type.short ?? 0} />
        <StatCard label="Detailed" value={stats?.by_type.detailed ?? 0} />
      </div>

      <div className="grid md:grid-cols-2 gap-6">
        {/* Recent summaries */}
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-medium text-gray-900">Recent summaries</h3>
            <Link to="/history" className="text-sm text-brand-600 hover:underline">
              View all
            </Link>
          </div>
          {recent.length === 0 ? (
            <p className="text-sm text-gray-400">No summaries yet.</p>
          ) : (
            <ul className="space-y-3">
              {recent.map((s) => (
                <li key={s.id}>
                  <Link
                    to={`/summary/${s.id}`}
                    className="block hover:bg-gray-50 rounded-lg p-2 -mx-2 transition-colors"
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <TypeBadge type={s.summary_type} />
                      <span className="text-xs text-gray-400">
                        {new Date(s.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    <p className="text-sm text-gray-700 line-clamp-2">{s.summary_text}</p>
                    <p className="text-xs text-gray-400 mt-0.5">{s.document_name}</p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Recent documents */}
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-medium text-gray-900">Recent documents</h3>
            <Link to="/upload" className="text-sm text-brand-600 hover:underline">
              Upload new
            </Link>
          </div>
          {docs.length === 0 ? (
            <p className="text-sm text-gray-400">No documents uploaded yet.</p>
          ) : (
            <ul className="space-y-2">
              {docs.map((doc) => (
                <li
                  key={doc.id}
                  className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0"
                >
                  <div>
                    <p className="text-sm font-medium text-gray-800 truncate max-w-[200px]">
                      {doc.original_name}
                    </p>
                    <p className="text-xs text-gray-400">
                      {doc.file_type.toUpperCase()} ·{" "}
                      {doc.word_count ? `${doc.word_count.toLocaleString()} words` : "—"}
                    </p>
                  </div>
                  <span
                    className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                      doc.status === "done"
                        ? "bg-green-100 text-green-700"
                        : doc.status === "failed"
                        ? "bg-red-100 text-red-700"
                        : "bg-yellow-100 text-yellow-700"
                    }`}
                  >
                    {doc.status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Quick actions */}
      <div className="flex gap-3">
        <Link
          to="/upload"
          className="bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          Upload document
        </Link>
        <Link
          to="/history"
          className="border border-gray-300 hover:border-gray-400 text-gray-700 text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          View history
        </Link>
      </div>
    </div>
  );
}
