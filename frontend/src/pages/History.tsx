import { useEffect, useState, useCallback } from "react";
import { Link } from "react-router-dom";
import { summariesApi } from "../api/summaries";
import type { SummaryWithDocument, SummaryType } from "../types";

const TYPE_OPTIONS: { value: SummaryType | ""; label: string }[] = [
  { value: "", label: "All types" },
  { value: "short", label: "Short" },
  { value: "medium", label: "Medium" },
  { value: "detailed", label: "Detailed" },
];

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

export default function History() {
  const [items, setItems] = useState<SummaryWithDocument[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [typeFilter, setTypeFilter] = useState<SummaryType | "">("");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    try {
      if (searchQuery.trim().length >= 2) {
        const res = await summariesApi.search(
          searchQuery.trim(),
          typeFilter || undefined
        );
        setItems(res.items);
        setTotal(res.total);
        setPages(1);
      } else {
        const res = await summariesApi.history(
          page,
          10,
          typeFilter || undefined
        );
        setItems(res.items);
        setTotal(res.total);
        setPages(res.pages);
      }
    } finally {
      setLoading(false);
    }
  }, [page, typeFilter, searchQuery]);

  useEffect(() => { loadHistory(); }, [loadHistory]);

  // Reset to page 1 when filter/search changes
  useEffect(() => { setPage(1); }, [typeFilter, searchQuery]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchQuery(searchInput);
  };

  const handleDelete = async (id: number) => {
    if (!confirm("Delete this summary?")) return;
    setDeletingId(id);
    try {
      await summariesApi.delete(id);
      setItems((prev) => prev.filter((s) => s.id !== id));
      setTotal((t) => t - 1);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-semibold text-gray-900">History</h2>
          <p className="text-sm text-gray-500 mt-0.5">{total} summaries</p>
        </div>
        <Link
          to="/upload"
          className="bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          New summary
        </Link>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <form onSubmit={handleSearch} className="flex gap-2">
          <input
            type="text"
            value={searchInput}
            onChange={(e) => {
              setSearchInput(e.target.value);
              if (e.target.value === "") setSearchQuery("");
            }}
            placeholder="Search summaries…"
            className="border border-gray-300 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500 w-52"
          />
          <button
            type="submit"
            className="border border-gray-300 px-3 py-1.5 rounded-lg text-sm hover:bg-gray-50 transition-colors"
          >
            Search
          </button>
        </form>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value as SummaryType | "")}
          className="border border-gray-300 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
        >
          {TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </div>

      {/* Table */}
      {loading ? (
        <div className="flex justify-center py-16 text-gray-400">Loading…</div>
      ) : items.length === 0 ? (
        <div className="text-center py-16">
          <p className="text-gray-400 mb-3">No summaries found.</p>
          <Link to="/upload" className="text-brand-600 hover:underline text-sm">
            Upload your first document
          </Link>
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Document</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Type</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 hidden md:table-cell">Preview</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600 hidden sm:table-cell">Date</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {items.map((s) => (
                <tr key={s.id} className="hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3">
                    <p className="font-medium text-gray-800 truncate max-w-[180px]">
                      {s.document_name}
                    </p>
                    <p className="text-xs text-gray-400">
                      {s.document_file_type.toUpperCase()}
                    </p>
                  </td>
                  <td className="px-4 py-3">
                    <TypeBadge type={s.summary_type} />
                  </td>
                  <td className="px-4 py-3 hidden md:table-cell">
                    <p className="text-gray-600 truncate max-w-[260px]">{s.summary_text}</p>
                  </td>
                  <td className="px-4 py-3 text-gray-400 hidden sm:table-cell whitespace-nowrap">
                    {new Date(s.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2 justify-end">
                      <Link
                        to={`/summary/${s.id}`}
                        className="text-brand-600 hover:underline text-xs font-medium"
                      >
                        View
                      </Link>
                      <button
                        onClick={() => handleDelete(s.id)}
                        disabled={deletingId === s.id}
                        className="text-red-500 hover:text-red-700 text-xs disabled:opacity-40"
                      >
                        {deletingId === s.id ? "…" : "Delete"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {!searchQuery && pages > 1 && (
        <div className="flex items-center justify-center gap-2">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="border border-gray-300 px-3 py-1.5 rounded-lg text-sm hover:bg-gray-50 disabled:opacity-40 transition-colors"
          >
            ← Prev
          </button>
          <span className="text-sm text-gray-500">
            {page} / {pages}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(pages, p + 1))}
            disabled={page === pages}
            className="border border-gray-300 px-3 py-1.5 rounded-lg text-sm hover:bg-gray-50 disabled:opacity-40 transition-colors"
          >
            Next →
          </button>
        </div>
      )}
    </div>
  );
}
