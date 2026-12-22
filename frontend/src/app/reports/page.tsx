"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Download, Search, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  reportExportUrl,
  type AnalystReportListItem,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

export default function ReportsPage() {
  const token = useAuthStore((s) => s.token);
  const [reports, setReports] = useState<AnalystReportListItem[]>([]);
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (type) params.set("type", type);
    const res = await apiRequest<{ reports: AnalystReportListItem[] }>(
      `/analytics/reports/?${params.toString()}`,
      { token },
    );
    if (!res.ok) {
      setError(res.error);
      setLoading(false);
      return;
    }
    setReports(res.data.reports || []);
    setLoading(false);
  }

  useEffect(() => {
    void load();
  }, [token]);

  const types = useMemo(() => {
    const set = new Set(reports.map((r) => r.report_type).filter(Boolean));
    return Array.from(set);
  }, [reports]);

  async function remove(id: number, title: string) {
    if (!window.confirm(`Delete report “${title}”? This cannot be undone.`)) {
      return;
    }
    const res = await apiRequest(`/analytics/reports/${id}/`, {
      token,
      method: "DELETE",
    });
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setReports((prev) => prev.filter((r) => r.id !== id));
  }

  function download(id: number, format: "pdf" | "xlsx" | "csv") {
    if (!token) return;
    void fetch(reportExportUrl(id, format), {
      headers: { Authorization: `Token ${token}` },
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Download failed");
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `report-${id}.${format === "xlsx" ? "xlsx" : format}`;
        a.click();
        URL.revokeObjectURL(url);
      })
      .catch(() => setError("Download failed."));
  }

  return (
    <AppShell
      title="Reports"
      subtitle="Saved AI Business Analyst deliverables"
      wide
    >
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="flex min-w-[14rem] flex-1 flex-col gap-1 text-xs text-[var(--muted)]">
          Search
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-[var(--muted)]" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="w-full border border-[var(--border)] bg-[var(--bg)] py-2 pl-8 pr-3 text-sm text-[var(--fg)]"
              placeholder="Report title"
            />
          </div>
        </label>
        <label className="flex flex-col gap-1 text-xs text-[var(--muted)]">
          Type
          <select
            value={type}
            onChange={(e) => setType(e.target.value)}
            className="border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--fg)]"
          >
            <option value="">All</option>
            {types.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={() => void load()}
          className="border border-[var(--border)] px-4 py-2 text-sm text-[var(--fg)] hover:bg-[var(--surface)]"
        >
          Apply
        </button>
      </div>

      {error ? <p className="mb-3 text-sm text-amber-600">{error}</p> : null}
      {loading ? (
        <p className="text-sm text-[var(--muted)]">Loading reports…</p>
      ) : (
        <div className="overflow-auto border border-[var(--border)]">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--border)] bg-[var(--surface)] text-xs text-[var(--muted)]">
              <tr>
                <th className="px-3 py-2 font-medium">Title</th>
                <th className="px-3 py-2 font-medium">Type</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Version</th>
                <th className="px-3 py-2 font-medium">Generated</th>
                <th className="px-3 py-2 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((r) => (
                <tr key={r.id} className="border-b border-[var(--border)]/70">
                  <td className="px-3 py-2">
                    <Link
                      href={`/reports/${r.id}`}
                      className="text-[var(--fg)] hover:text-[var(--accent)]"
                    >
                      {r.title}
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-[var(--muted)]">{r.report_type}</td>
                  <td className="px-3 py-2 text-[var(--muted)]">{r.status}</td>
                  <td className="px-3 py-2 text-[var(--muted)]">v{r.version}</td>
                  <td className="px-3 py-2 text-[var(--muted)]">
                    {new Date(r.generated_at).toLocaleString()}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => download(r.id, "pdf")}
                        className="inline-flex items-center gap-1 text-xs text-[var(--muted)] hover:text-[var(--fg)]"
                      >
                        <Download className="h-3.5 w-3.5" /> PDF
                      </button>
                      <button
                        type="button"
                        onClick={() => download(r.id, "xlsx")}
                        className="text-xs text-[var(--muted)] hover:text-[var(--fg)]"
                      >
                        Excel
                      </button>
                      <button
                        type="button"
                        onClick={() => void remove(r.id, r.title)}
                        className="inline-flex items-center gap-1 text-xs text-red-600/80 hover:text-red-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {!reports.length ? (
                <tr>
                  <td colSpan={6} className="px-3 py-8 text-center text-[var(--muted)]">
                    No reports yet. Ask the AI Analyst to prepare one.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      )}
    </AppShell>
  );
}
