"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  type DatasetDetail,
  type DatasetRelationship,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatColumnName } from "@/lib/display-names";

export function DatasetDetailClient() {
  const params = useParams<{ id: string }>();
  const datasetId = Number(params.id);
  const token = useAuthStore((s) => s.token);
  const [dataset, setDataset] = useState<DatasetDetail | null>(null);
  const [previewRows, setPreviewRows] = useState<
    Array<{ row_index: number; data: Record<string, unknown> }>
  >([]);
  const [relationships, setRelationships] = useState<DatasetRelationship[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [savingColumn, setSavingColumn] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!Number.isFinite(datasetId)) return;
    const [detail, preview, rels] = await Promise.all([
      apiRequest<DatasetDetail>(`/analytics/datasets/${datasetId}/`, { token }),
      apiRequest<{
        rows: Array<{ row_index: number; data: Record<string, unknown> }>;
      }>(`/analytics/datasets/${datasetId}/preview/?limit=25`, { token }),
      apiRequest<DatasetRelationship[]>("/analytics/relationships/", { token }),
    ]);

    if (!detail.ok) {
      setError(detail.error);
      return;
    }
    setDataset(detail.data);
    if (preview.ok) setPreviewRows(preview.data.rows);
    if (rels.ok) {
      setRelationships(
        rels.data.filter(
          (r) =>
            r.source_dataset === datasetId || r.target_dataset === datasetId,
        ),
      );
    }
  }, [datasetId, token]);

  useEffect(() => {
    void load();
  }, [load]);

  async function saveColumn(
    columnId: number,
    patch: Record<string, unknown>,
  ) {
    setSavingColumn(columnId);
    setMessage(null);
    const result = await apiRequest(
      `/analytics/datasets/${datasetId}/columns/${columnId}/`,
      {
        method: "PATCH",
        token,
        body: JSON.stringify(patch),
      },
    );
    setSavingColumn(null);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setMessage("Column classification updated.");
    await load();
  }

  async function validateRelationship(
    id: number,
    action: "confirm" | "reject",
  ) {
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

  return (
    <AppShell
      title={dataset?.name || "Dataset details"}
      subtitle={
        dataset
          ? `${dataset.domain || "unclassified"} · ${dataset.source_filename} · sheet ${dataset.source_sheet || "—"}`
          : undefined
      }
    >
      {error && !dataset ? <p className="text-amber-300">{error}</p> : null}
      {!dataset && !error ? (
        <p className="animate-pulse text-sm uppercase tracking-[0.2em] text-teal-200">
          Loading dataset…
        </p>
      ) : null}

      {dataset ? (
        <>
          {error ? <p className="mb-4 text-sm text-amber-300">{error}</p> : null}
          {message ? <p className="mb-4 text-sm text-teal-200">{message}</p> : null}

          <section className="grid w-full gap-4 lg:grid-cols-3">
            <div className="border border-white/10 p-4 lg:col-span-2">
              <p className="text-xs uppercase tracking-[0.2em] text-stone-500">
                Description
              </p>
              <p className="mt-2 text-stone-300">
                {dataset.description || "No description provided."}
              </p>
              <div className="mt-4 flex flex-wrap gap-3 text-sm text-stone-400">
                <span>{dataset.row_count} records</span>
                <span>{dataset.columns.length} columns</span>
                <span>Confidence {(dataset.confidence * 100).toFixed(0)}%</span>
                <span>Status {dataset.discovery_status}</span>
                {dataset.filename_conflict ? (
                  <span className="text-amber-300">Filename conflict flagged</span>
                ) : null}
              </div>
            </div>
            <div className="border border-white/10 p-4">
              <p className="text-xs uppercase tracking-[0.2em] text-stone-500">
                Quality warnings
              </p>
              {(dataset.quality_warnings || []).length === 0 ? (
                <p className="mt-2 text-sm text-stone-400">None reported.</p>
              ) : (
                <ul className="mt-2 space-y-2 text-sm text-amber-200">
                  {dataset.quality_warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="mt-8 w-full">
            <h2 className="font-[family-name:var(--font-display)] text-2xl">
              Columns
            </h2>
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-white/10 text-xs uppercase tracking-[0.14em] text-stone-500">
                    <th className="px-3 py-2">Field</th>
                    <th className="px-3 py-2">Display name</th>
                    <th className="px-3 py-2">Type</th>
                    <th className="px-3 py-2">Semantic</th>
                    <th className="px-3 py-2">Role</th>
                    <th className="px-3 py-2">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {dataset.columns.map((col) => (
                    <tr
                      key={col.id}
                      className="border-b border-white/5 text-stone-300"
                    >
                      <td className="px-3 py-3">
                        <span className="font-mono text-xs text-stone-500">
                          {col.original_name}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <input
                          defaultValue={
                            col.display_name ||
                            col.resolved_display_name ||
                            formatColumnName(col.original_name)
                          }
                          onBlur={(e) => {
                            const next = e.target.value.trim();
                            const current =
                              col.display_name ||
                              col.resolved_display_name ||
                              formatColumnName(col.original_name);
                            if (next !== current) {
                              void saveColumn(col.id, {
                                display_name: next,
                              });
                            }
                          }}
                          className="w-48 border-b border-white/10 bg-transparent pb-1 outline-none"
                        />
                      </td>
                      <td className="px-3 py-3">{col.inferred_type}</td>
                      <td className="px-3 py-3">
                        <input
                          defaultValue={col.semantic_type}
                          onBlur={(e) => {
                            if (e.target.value !== col.semantic_type) {
                              void saveColumn(col.id, {
                                semantic_type: e.target.value,
                              });
                            }
                          }}
                          className="w-36 border-b border-white/10 bg-transparent pb-1 outline-none"
                        />
                      </td>
                      <td className="px-3 py-3">
                        {col.is_measure
                          ? "measure"
                          : col.is_dimension
                            ? "dimension"
                            : "—"}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={savingColumn === col.id}
                            onClick={() =>
                              void saveColumn(col.id, {
                                is_dimension: true,
                                is_measure: false,
                              })
                            }
                            className="border border-white/10 px-2 py-1 text-xs uppercase tracking-[0.12em]"
                          >
                            Dim
                          </button>
                          <button
                            type="button"
                            disabled={savingColumn === col.id}
                            onClick={() =>
                              void saveColumn(col.id, {
                                is_dimension: false,
                                is_measure: true,
                              })
                            }
                            className="border border-white/10 px-2 py-1 text-xs uppercase tracking-[0.12em]"
                          >
                            Measure
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="mt-8 w-full">
            <h2 className="font-[family-name:var(--font-display)] text-2xl">
              Data preview
            </h2>
            <div className="mt-4 overflow-x-auto border border-white/10">
              <table className="min-w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-white/10 text-xs uppercase tracking-[0.12em] text-stone-500">
                    {dataset.columns.slice(0, 8).map((col) => (
                      <th
                        key={col.id}
                        className="whitespace-nowrap px-3 py-2"
                        title={col.original_name}
                      >
                        {col.resolved_display_name ||
                          col.display_name ||
                          formatColumnName(col.original_name)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewRows.map((row) => (
                    <tr
                      key={row.row_index}
                      className="border-b border-white/5 text-stone-300"
                    >
                      {dataset.columns.slice(0, 8).map((col) => (
                        <td
                          key={col.id}
                          className="whitespace-nowrap px-3 py-2"
                        >
                          {String(row.data[col.original_name] ?? "")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="mt-8 grid w-full gap-6 lg:grid-cols-2">
            <div>
              <h2 className="font-[family-name:var(--font-display)] text-2xl">
                Suggested metrics
              </h2>
              {(dataset.suggested_metrics || []).length === 0 ? (
                <p className="mt-3 text-sm text-stone-400">
                  No metrics inferred from this dataset.
                </p>
              ) : (
                <ul className="mt-3 space-y-3">
                  {dataset.suggested_metrics.map((metric) => (
                    <li key={metric.name} className="border border-white/10 p-3">
                      <p className="text-stone-100">{metric.name}</p>
                      <p className="mt-1 text-sm text-stone-500">
                        {metric.description || metric.formula}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h2 className="font-[family-name:var(--font-display)] text-2xl">
                Relationships
              </h2>
              {relationships.length === 0 ? (
                <p className="mt-3 text-sm text-stone-400">
                  No inferred relationships for this dataset.
                </p>
              ) : (
                <ul className="mt-3 space-y-3">
                  {relationships.map((rel) => (
                    <li key={rel.id} className="border border-white/10 p-3">
                      <p className="text-sm text-stone-200">
                        {rel.source_dataset_name}.{rel.source_column} →{" "}
                        {rel.target_dataset_name}.{rel.target_column}
                      </p>
                      <p className="mt-1 text-xs uppercase tracking-[0.14em] text-stone-500">
                        {rel.validation_status} ·{" "}
                        {(rel.confidence * 100).toFixed(0)}%
                      </p>
                      {rel.validation_status === "inferred" ||
                      rel.validation_status === "suggested" ? (
                        <div className="mt-3 flex gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              void validateRelationship(rel.id, "confirm")
                            }
                            className="bg-teal-300 px-3 py-1.5 text-xs font-bold uppercase tracking-[0.12em] text-slate-950"
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              void validateRelationship(rel.id, "reject")
                            }
                            className="border border-white/15 px-3 py-1.5 text-xs uppercase tracking-[0.12em] text-stone-300"
                          >
                            Reject
                          </button>
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
        </>
      ) : null}
    </AppShell>
  );
}
