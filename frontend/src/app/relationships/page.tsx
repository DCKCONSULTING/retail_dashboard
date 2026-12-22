"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import { ChevronDown, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { RelationshipEditor } from "@/components/RelationshipEditor";
import {
  apiRequest,
  type DatasetRelationship,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatColumnName, formatDatasetName } from "@/lib/display-names";

function statusLabel(status: string) {
  const map: Record<string, string> = {
    suggested: "Suggested",
    inferred: "Suggested",
    confirmed: "Confirmed",
    rejected: "Rejected",
    manually_created: "Manually Created",
    disabled: "Disabled",
  };
  return map[status] || status;
}

function pct(value?: number) {
  if (typeof value !== "number") return "—";
  return `${(value * 100).toFixed(1)}%`;
}

export default function RelationshipsPage() {
  const token = useAuthStore((s) => s.token);
  const [items, setItems] = useState<DatasetRelationship[]>([]);
  const [loading, setLoading] = useState(true);
  const [revalidating, setRevalidating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<string | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<DatasetRelationship | null>(null);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const load = useCallback(async () => {
    const result = await apiRequest<DatasetRelationship[]>(
      "/analytics/relationships/",
      { token },
    );
    if (!result.ok) {
      setError(result.error);
      setLoading(false);
      return;
    }
    setItems(result.data);
    setLoading(false);
    setError(null);
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  async function validate(id: number, action: "confirm" | "reject" | "disable") {
    const result = await apiRequest(`/analytics/relationships/${id}/validate/`, {
      method: "POST",
      token,
      body: JSON.stringify({ action }),
    });
    if (!result.ok) {
      setError(result.error);
      return;
    }
    await load();
  }

  async function revalidateAll() {
    setRevalidating(true);
    setError(null);
    const result = await apiRequest<{
      summary: {
        processed: number;
        auto_confirmed: number;
        kept_suggested: number;
        auto_rejected: number;
        skipped_manual: number;
      };
      relationships: DatasetRelationship[];
    }>("/analytics/relationships/revalidate/", {
      method: "POST",
      token,
      body: JSON.stringify({ only_suggested: true }),
    });
    setRevalidating(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setItems(result.data.relationships);
    const s = result.data.summary;
    setSummary(
      `Validated ${s.processed}: ${s.auto_confirmed} auto-confirmed, ${s.kept_suggested} still suggested, ${s.auto_rejected} rejected, ${s.skipped_manual} manual preserved.`,
    );
  }

  return (
    <AppShell
      title="Relationships"
      subtitle="Evidence-based validation against imported data. Ambiguous links stay Suggested; strong identifier links can auto-confirm."
      actions={
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void revalidateAll()}
            disabled={revalidating}
            className="inline-flex items-center gap-2 border border-white/15 px-4 py-2.5 text-xs font-semibold uppercase tracking-[0.16em] text-stone-200 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${revalidating ? "animate-spin" : ""}`} />
            Revalidate
          </button>
          <button
            type="button"
            onClick={() => {
              setEditing(null);
              setEditorOpen(true);
            }}
            className="inline-flex items-center gap-2 bg-teal-300 px-4 py-2.5 text-xs font-bold uppercase tracking-[0.16em] text-slate-950"
          >
            <Plus className="h-3.5 w-3.5" />
            New relationship
          </button>
        </div>
      }
    >
      {summary ? <p className="mb-4 text-sm text-teal-200">{summary}</p> : null}
      {loading ? (
        <p className="animate-pulse text-sm uppercase tracking-[0.2em] text-teal-200">
          Loading relationships…
        </p>
      ) : error ? (
        <p className="text-amber-300">{error}</p>
      ) : items.length === 0 ? (
        <div className="border border-white/10 p-8 text-stone-400">
          No relationships discovered yet. Upload related datasets or create one
          manually.
        </div>
      ) : (
        <div className="w-full overflow-x-auto border border-white/10">
          <table className="min-w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-white/10 text-xs uppercase tracking-[0.14em] text-stone-500">
                <th className="px-3 py-3">Source</th>
                <th className="px-3 py-3">Target</th>
                <th className="px-3 py-3">Cardinality</th>
                <th className="px-3 py-3">Join</th>
                <th className="px-3 py-3">Confidence</th>
                <th className="px-3 py-3">Validation</th>
                <th className="px-3 py-3">Status</th>
                <th className="px-3 py-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((rel) => {
                const details = rel.validation_details || {};
                const expanded = expandedId === rel.id;
                return (
                  <Fragment key={rel.id}>
                    <tr className="border-b border-white/5 text-stone-300">
                      <td className="px-3 py-3">
                        <p className="text-stone-100">
                          {formatDatasetName(rel.source_dataset_name)}
                        </p>
                        <p
                          className="text-xs text-stone-500"
                          title={rel.source_column}
                        >
                          {formatColumnName(rel.source_column)}
                        </p>
                      </td>
                      <td className="px-3 py-3">
                        <p className="text-stone-100">
                          {formatDatasetName(rel.target_dataset_name)}
                        </p>
                        <p
                          className="text-xs text-stone-500"
                          title={rel.target_column}
                        >
                          {formatColumnName(rel.target_column)}
                        </p>
                      </td>
                      <td className="px-3 py-3">
                        {rel.cardinality.replaceAll("_", "-")}
                        <p className="text-xs text-stone-500">
                          {rel.relationship_type}
                        </p>
                      </td>
                      <td className="px-3 py-3">{rel.join_type}</td>
                      <td className="px-3 py-3">
                        {(rel.confidence * 100).toFixed(0)}%
                        {rel.validation_score ? (
                          <p className="text-xs text-stone-500">
                            score {(rel.validation_score * 100).toFixed(0)}%
                          </p>
                        ) : null}
                      </td>
                      <td className="px-3 py-3">
                        <p className="text-stone-200">
                          {rel.validation_method || rel.discovery_method || "—"}
                        </p>
                        {rel.auto_confirmed ? (
                          <p className="mt-1 inline-flex items-center gap-1 text-xs text-teal-200">
                            <ShieldCheck className="h-3.5 w-3.5" />
                            {rel.confirmation_source === "exact_column_name_match" ||
                            rel.discovery_method === "exact_name_match" ||
                            rel.validation_method === "exact_name_match"
                              ? "Auto-confirmed · Exact column name match"
                              : "Auto-confirmed · Validated against data"}
                          </p>
                        ) : null}
                        {rel.validation_status === "suggested" ||
                        rel.validation_status === "inferred" ? (
                          <p className="mt-1 max-w-[280px] text-xs text-amber-200">
                            {rel.review_reason ||
                              "Needs review: validation evidence is incomplete."}
                          </p>
                        ) : null}
                      </td>
                      <td className="px-3 py-3">
                        {statusLabel(rel.validation_status)}
                        {!rel.enabled ? " · off" : ""}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedId((id) => (id === rel.id ? null : rel.id))
                            }
                            className="inline-flex items-center gap-1 border border-white/15 px-2 py-1 text-[11px] uppercase tracking-[0.12em]"
                          >
                            <ChevronDown
                              className={`h-3 w-3 transition ${expanded ? "rotate-180" : ""}`}
                            />
                            Details
                          </button>
                          {(rel.validation_status === "suggested" ||
                            rel.validation_status === "inferred") && (
                            <>
                              <button
                                type="button"
                                onClick={() => void validate(rel.id, "confirm")}
                                className="bg-teal-300 px-2 py-1 text-[11px] font-bold uppercase tracking-[0.12em] text-slate-950"
                              >
                                Confirm
                              </button>
                              <button
                                type="button"
                                onClick={() => void validate(rel.id, "reject")}
                                className="border border-white/15 px-2 py-1 text-[11px] uppercase tracking-[0.12em]"
                              >
                                Reject
                              </button>
                            </>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setEditing(rel);
                              setEditorOpen(true);
                            }}
                            className="border border-white/15 px-2 py-1 text-[11px] uppercase tracking-[0.12em]"
                          >
                            Edit
                          </button>
                          {rel.validation_status !== "disabled" &&
                          rel.validation_status !== "rejected" ? (
                            <button
                              type="button"
                              onClick={() => void validate(rel.id, "disable")}
                              className="border border-amber-300/30 px-2 py-1 text-[11px] uppercase tracking-[0.12em] text-amber-200"
                            >
                              Disable
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                    {expanded ? (
                      <tr className="border-b border-white/10 bg-white/[0.02]">
                        <td colSpan={8} className="px-4 py-4 text-sm text-stone-300">
                          <div className="grid w-full gap-4 md:grid-cols-3">
                            <div>
                              <p className="text-xs uppercase tracking-[0.16em] text-stone-500">
                                Source
                              </p>
                              <p>Distinct: {details.source?.distinct_count ?? "—"}</p>
                              <p>Unique ratio: {pct(details.source?.unique_ratio)}</p>
                              <p>Duplicates: {details.source?.duplicate_count ?? "—"}</p>
                              <p>Unique key: {details.source?.is_unique ? "yes" : "no"}</p>
                            </div>
                            <div>
                              <p className="text-xs uppercase tracking-[0.16em] text-stone-500">
                                Target
                              </p>
                              <p>Distinct: {details.target?.distinct_count ?? "—"}</p>
                              <p>Unique ratio: {pct(details.target?.unique_ratio)}</p>
                              <p>Duplicates: {details.target?.duplicate_count ?? "—"}</p>
                              <p>Unique key: {details.target?.is_unique ? "yes" : "no"}</p>
                            </div>
                            <div>
                              <p className="text-xs uppercase tracking-[0.16em] text-stone-500">
                                Match quality
                              </p>
                              <p>Matching values: {details.matching_values ?? "—"}</p>
                              <p>Overlap: {pct(details.value_overlap)}</p>
                              <p>Source→target coverage: {pct(details.referential_coverage)}</p>
                              <p>Target→source coverage: {pct(details.reverse_coverage)}</p>
                              <p>Integrity coverage: {pct(details.integrity_coverage)}</p>
                              <p>
                                Types compatible:{" "}
                                {details.types?.compatible ? "yes" : "no"}
                              </p>
                            </div>
                          </div>
                          {(details.warnings || []).length ? (
                            <ul className="mt-3 space-y-1 text-amber-200">
                              {details.warnings?.map((warning) => (
                                <li key={warning}>• {warning}</li>
                              ))}
                            </ul>
                          ) : null}
                          {rel.review_reason ? (
                            <p className="mt-3 text-stone-400">{rel.review_reason}</p>
                          ) : null}
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <RelationshipEditor
        open={editorOpen}
        initial={editing}
        onClose={() => setEditorOpen(false)}
        onSaved={() => void load()}
      />
    </AppShell>
  );
}
