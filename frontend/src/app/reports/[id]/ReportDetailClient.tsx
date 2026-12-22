"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Download, FilePlus2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  reportExportUrl,
  type AnalystReportDetail,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

export function ReportDetailClient() {
  const params = useParams();
  const router = useRouter();
  const id = Number(params.id);
  const token = useAuthStore((s) => s.token);
  const [report, setReport] = useState<AnalystReportDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [amendText, setAmendText] = useState("");
  const [saving, setSaving] = useState(false);

  async function load() {
    setError(null);
    const res = await apiRequest<AnalystReportDetail>(
      `/analytics/reports/${id}/`,
      { token },
    );
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setReport(res.data);
  }

  useEffect(() => {
    if (Number.isFinite(id)) void load();
  }, [id, token]);

  const toc = useMemo(() => {
    return (report?.sections || []).map((s) => s.title);
  }, [report]);

  function download(format: "pdf" | "xlsx" | "csv") {
    if (!token || !report) return;
    void fetch(reportExportUrl(report.id, format), {
      headers: { Authorization: `Token ${token}` },
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Download failed");
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `report-${report.id}.${format === "xlsx" ? "xlsx" : format}`;
        a.click();
        URL.revokeObjectURL(url);
      })
      .catch(() => setError("Download failed."));
  }

  async function amend() {
    if (!report || !amendText.trim()) return;
    setSaving(true);
    const res = await apiRequest<AnalystReportDetail>(
      `/analytics/reports/${report.id}/`,
      {
        token,
        method: "PATCH",
        body: JSON.stringify({
          create_version: true,
          additional_markdown: amendText.trim(),
          additional_section_title: "Amendment",
        }),
      },
    );
    setSaving(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setAmendText("");
    router.push(`/reports/${res.data.id}`);
  }

  const markdown =
    (report?.report_content?.markdown as string | undefined) ||
    report?.sections?.[0]?.content?.markdown;

  return (
    <AppShell
      title={report?.title || "Report"}
      subtitle={
        report
          ? `${report.report_type} · v${report.version} · ${report.status}`
          : "Loading"
      }
      wide
      actions={
        report ? (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => download("pdf")}
              className="inline-flex items-center gap-1 border border-[var(--border)] px-3 py-1.5 text-xs text-[var(--fg)]"
            >
              <Download className="h-3.5 w-3.5" /> PDF
            </button>
            <button
              type="button"
              onClick={() => download("xlsx")}
              className="border border-[var(--border)] px-3 py-1.5 text-xs text-[var(--fg)]"
            >
              Excel
            </button>
            <button
              type="button"
              onClick={() => download("csv")}
              className="border border-[var(--border)] px-3 py-1.5 text-xs text-[var(--fg)]"
            >
              CSV
            </button>
          </div>
        ) : null
      }
    >
      <Link
        href="/reports"
        className="mb-4 inline-flex items-center gap-1 text-xs text-[var(--muted)] hover:text-[var(--fg)]"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> All reports
      </Link>

      {error ? <p className="mb-3 text-sm text-amber-600">{error}</p> : null}
      {!report ? (
        <p className="text-sm text-[var(--muted)]">Loading report…</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[200px_minmax(0,1fr)]">
          <nav className="border border-[var(--border)] bg-[var(--surface)] p-3 text-sm">
            <p className="mb-2 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">
              Contents
            </p>
            <ul className="space-y-1 text-xs">
              <li>
                <a href="#executive" className="text-[var(--fg)] hover:text-[var(--accent)]">
                  Executive summary
                </a>
              </li>
              {toc.map((title) => (
                <li key={title}>
                  <a
                    href={`#section-${encodeURIComponent(title)}`}
                    className="text-[var(--muted)] hover:text-[var(--fg)]"
                  >
                    {title}
                  </a>
                </li>
              ))}
              <li>
                <a href="#evidence" className="text-[var(--muted)] hover:text-[var(--fg)]">
                  Sources & evidence
                </a>
              </li>
            </ul>
            {report.versions?.length ? (
              <div className="mt-4 border-t border-[var(--border)] pt-3">
                <p className="mb-2 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">
                  Versions
                </p>
                <ul className="space-y-1 text-xs">
                  {report.versions.map((v) => (
                    <li key={v.id}>
                      <Link
                        href={`/reports/${v.id}`}
                        className={
                          v.id === report.id
                            ? "text-[var(--accent)]"
                            : "text-[var(--muted)] hover:text-[var(--fg)]"
                        }
                      >
                        v{v.version} · {v.status}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </nav>

          <article className="border border-[var(--border)] bg-[var(--surface)] p-6 shadow-sm">
            <header className="mb-6 border-b border-[var(--border)] pb-4">
              <h1 className="text-2xl font-semibold tracking-tight text-[var(--fg)]">
                {report.title}
              </h1>
              <p className="mt-2 text-sm text-[var(--muted)]">
                Generated {new Date(report.generated_at).toLocaleString()}
                {report.report_period_start
                  ? ` · Period ${report.report_period_start} → ${report.report_period_end || ""}`
                  : ""}
              </p>
            </header>

            <section id="executive" className="mb-8">
              <h2 className="mb-3 text-sm font-semibold uppercase tracking-[0.12em] text-[var(--muted)]">
                Executive summary
              </h2>
              <div className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--fg)]">
                {typeof markdown === "string"
                  ? markdown.split("\n\n").slice(0, 2).join("\n\n")
                  : "No executive summary content."}
              </div>
            </section>

            {(report.sections || []).map((section) => (
              <section
                key={section.id}
                id={`section-${encodeURIComponent(section.title)}`}
                className="mb-8"
              >
                <h2 className="mb-3 text-lg font-medium text-[var(--fg)]">
                  {section.title}
                </h2>
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--fg)]">
                  {(section.content?.markdown as string) ||
                    JSON.stringify(section.content, null, 2)}
                </div>
              </section>
            ))}

            {!report.sections?.length && typeof markdown === "string" ? (
              <section className="mb-8">
                <h2 className="mb-3 text-lg font-medium text-[var(--fg)]">
                  Full report
                </h2>
                <div className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--fg)]">
                  {markdown}
                </div>
              </section>
            ) : null}

            <section id="evidence" className="mb-8">
              <h2 className="mb-3 text-lg font-medium text-[var(--fg)]">
                Sources & evidence
              </h2>
              {!report.evidence?.length ? (
                <p className="text-sm text-[var(--muted)]">No linked evidence rows.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {report.evidence.map((e) => (
                    <li
                      key={e.id}
                      className="border border-[var(--border)] bg-[var(--bg)] px-3 py-2"
                    >
                      <p className="text-xs uppercase tracking-[0.12em] text-[var(--muted)]">
                        {e.source_type}
                      </p>
                      <p className="text-[var(--fg)]">
                        {e.external_source_title ||
                          e.query_summary ||
                          e.metric_definition ||
                          "Evidence item"}
                      </p>
                      {e.external_source_url ? (
                        <a
                          href={e.external_source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-xs text-[var(--accent)]"
                        >
                          {e.external_source_url}
                        </a>
                      ) : null}
                      <p className="text-xs text-[var(--muted)]">
                        {e.publication_date
                          ? `Published ${e.publication_date}. `
                          : ""}
                        {e.retrieval_timestamp
                          ? `Retrieved ${new Date(e.retrieval_timestamp).toLocaleString()}.`
                          : ""}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="border-t border-[var(--border)] pt-4">
              <h2 className="mb-2 flex items-center gap-2 text-sm font-medium text-[var(--fg)]">
                <FilePlus2 className="h-4 w-4" />
                Amend report (creates new version)
              </h2>
              <textarea
                value={amendText}
                onChange={(e) => setAmendText(e.target.value)}
                rows={4}
                className="w-full border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--fg)]"
                placeholder="Add inventory analysis, update recommendations, etc."
              />
              <button
                type="button"
                disabled={saving || !amendText.trim()}
                onClick={() => void amend()}
                className="mt-2 bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-fg)] disabled:opacity-50"
              >
                {saving ? "Saving…" : "Save as new version"}
              </button>
            </section>
          </article>
        </div>
      )}
    </AppShell>
  );
}
