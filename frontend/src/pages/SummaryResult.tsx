import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { summariesApi } from "../api/summaries";
import type { SummaryWithDocument } from "../types";

function TypeBadge({ type }: { type: string }) {
  const colors: Record<string, string> = {
    short: "bg-green-100 text-green-700",
    medium: "bg-blue-100 text-blue-700",
    detailed: "bg-purple-100 text-purple-700",
  };
  return (
    <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${colors[type] ?? "bg-gray-100 text-gray-600"}`}>
      {type.charAt(0).toUpperCase() + type.slice(1)}
    </span>
  );
}

export default function SummaryResult() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [summary, setSummary] = useState<SummaryWithDocument | null>(null);
  const [loading, setLoading] = useState(true);
  const [deleting, setDeleting] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    summariesApi
      .getById(Number(id))
      .then(setSummary)
      .catch(() => setError("Summary not found."))
      .finally(() => setLoading(false));
  }, [id]);

  const handleCopy = () => {
    if (!summary) return;
    navigator.clipboard.writeText(summary.summary_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    if (!summary) return;
    const blob = new Blob([summary.summary_text], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `summary-${summary.id}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDelete = async () => {
    if (!summary || !confirm("Delete this summary?")) return;
    setDeleting(true);
    try {
      await summariesApi.delete(summary.id);
      navigate("/history");
    } catch {
      setError("Delete failed.");
      setDeleting(false);
    }
  };

  if (loading) return <div className="flex justify-center py-20 text-gray-400">Loading…</div>;
  if (error || !summary) return (
    <div className="text-center py-20">
      <p className="text-red-500 mb-4">{error || "Not found"}</p>
      <Link to="/history" className="text-brand-600 hover:underline text-sm">Back to history</Link>
    </div>
  );

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* Breadcrumb */}
      <nav className="flex items-center gap-2 text-sm text-gray-400">
        <Link to="/dashboard" className="hover:text-gray-600">Dashboard</Link>
        <span>›</span>
        <Link to="/history" className="hover:text-gray-600">History</Link>
        <span>›</span>
        <span className="text-gray-700">Summary #{summary.id}</span>
      </nav>

      {/* Header */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <TypeBadge type={summary.summary_type} />
              <span className="text-xs text-gray-400">
                {new Date(summary.created_at).toLocaleString()}
              </span>
            </div>
            <h2 className="text-lg font-semibold text-gray-900">{summary.document_name}</h2>
            <p className="text-xs text-gray-400 mt-0.5">
              {summary.document_file_type.toUpperCase()}
              {summary.processing_time_ms && ` · ${(summary.processing_time_ms / 1000).toFixed(1)}s`}
              {summary.model_used && ` · ${summary.model_used}`}
            </p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={handleCopy}
              className="text-sm border border-gray-300 hover:bg-gray-50 px-3 py-1.5 rounded-lg transition-colors"
            >
              {copied ? "Copied!" : "Copy"}
            </button>
            <button
              onClick={handleDownload}
              className="text-sm border border-gray-300 hover:bg-gray-50 px-3 py-1.5 rounded-lg transition-colors"
            >
              Download
            </button>
            <button
              onClick={handleDelete}
              disabled={deleting}
              className="text-sm border border-red-200 text-red-600 hover:bg-red-50 px-3 py-1.5 rounded-lg transition-colors disabled:opacity-50"
            >
              {deleting ? "Deleting…" : "Delete"}
            </button>
          </div>
        </div>
      </div>

      {/* Summary text */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <h3 className="text-sm font-medium text-gray-500 uppercase tracking-wide mb-4">
          Summary
        </h3>
        <p className="text-gray-800 leading-relaxed whitespace-pre-wrap text-[15px]">
          {summary.summary_text}
        </p>
      </div>

      {/* Actions */}
      <div className="flex gap-3">
        <Link
          to="/upload"
          className="bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          Summarise another
        </Link>
        <Link
          to="/history"
          className="border border-gray-300 text-gray-700 text-sm font-medium px-4 py-2 rounded-lg hover:bg-gray-50 transition-colors"
        >
          View history
        </Link>
      </div>
    </div>
  );
}
