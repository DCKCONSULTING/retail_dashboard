"use client";

import { useEffect, useMemo, useState } from "react";
import {
  apiRequest,
  type DatasetDetail,
  type DatasetListItem,
  type DatasetRelationship,
  type RelationshipColumnPair,
  type RelationshipTestResult,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

type Props = {
  open: boolean;
  initial?: DatasetRelationship | null;
  onClose: () => void;
  onSaved: () => void;
};

const emptyPair = (): RelationshipColumnPair => ({
  source_column: "",
  target_column: "",
});

export function RelationshipEditor({ open, initial, onClose, onSaved }: Props) {
  const token = useAuthStore((s) => s.token);
  const [datasets, setDatasets] = useState<DatasetListItem[]>([]);
  const [sourceDataset, setSourceDataset] = useState<number | "">("");
  const [targetDataset, setTargetDataset] = useState<number | "">("");
  const [sourceColumns, setSourceColumns] = useState<string[]>([]);
  const [targetColumns, setTargetColumns] = useState<string[]>([]);
  const [pairs, setPairs] = useState<RelationshipColumnPair[]>([emptyPair()]);
  const [cardinality, setCardinality] = useState("many_to_one");
  const [joinType, setJoinType] = useState("left");
  const [relationshipType, setRelationshipType] = useState("foreign_key");
  const [testResult, setTestResult] = useState<RelationshipTestResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    if (!open) return;
    void apiRequest<DatasetListItem[]>("/analytics/datasets/", { token }).then(
      (result) => {
        if (result.ok) setDatasets(result.data);
      },
    );
  }, [open, token]);

  useEffect(() => {
    if (!open) return;
    if (initial) {
      setSourceDataset(initial.source_dataset);
      setTargetDataset(initial.target_dataset);
      setPairs(
        initial.column_pairs?.length
          ? initial.column_pairs
          : [
              {
                source_column: initial.source_column,
                target_column: initial.target_column,
              },
            ],
      );
      setCardinality(initial.cardinality || "unknown");
      setJoinType(initial.join_type || "left");
      setRelationshipType(initial.relationship_type || "foreign_key");
    } else {
      setSourceDataset("");
      setTargetDataset("");
      setPairs([emptyPair()]);
      setCardinality("many_to_one");
      setJoinType("left");
      setRelationshipType("foreign_key");
      setTestResult(null);
      setError(null);
    }
  }, [initial, open]);

  useEffect(() => {
    async function loadColumns(datasetId: number | "", setter: (cols: string[]) => void) {
      if (!datasetId) {
        setter([]);
        return;
      }
      const result = await apiRequest<DatasetDetail>(
        `/analytics/datasets/${datasetId}/`,
        { token },
      );
      if (result.ok) {
        setter(result.data.columns.map((c) => c.original_name));
      }
    }
    void loadColumns(sourceDataset, setSourceColumns);
    void loadColumns(targetDataset, setTargetColumns);
  }, [sourceDataset, targetDataset, token]);

  const payload = useMemo(
    () => ({
      source_dataset: sourceDataset,
      target_dataset: targetDataset,
      column_pairs: pairs,
      cardinality,
      join_type: joinType,
      relationship_type: relationshipType,
    }),
    [sourceDataset, targetDataset, pairs, cardinality, joinType, relationshipType],
  );

  if (!open) return null;

  async function onTest() {
    setTesting(true);
    setError(null);
    const path = initial
      ? `/analytics/relationships/${initial.id}/test/`
      : "/analytics/relationships/test/";
    const result = await apiRequest<RelationshipTestResult>(path, {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    });
    setTesting(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setTestResult(result.data);
  }

  async function onSave() {
    setSaving(true);
    setError(null);
    const result = initial
      ? await apiRequest(`/analytics/relationships/${initial.id}/`, {
          method: "PATCH",
          token,
          body: JSON.stringify(payload),
        })
      : await apiRequest("/analytics/relationships/", {
          method: "POST",
          token,
          body: JSON.stringify(payload),
        });
    setSaving(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    onSaved();
    onClose();
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50">
      <div className="flex h-full w-full max-w-xl flex-col border-l border-white/10 bg-[#0a1420]">
        <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
          <div>
            <p className="text-xs uppercase tracking-[0.2em] text-stone-500">
              Relationship editor
            </p>
            <h2 className="font-[family-name:var(--font-display)] text-xl">
              {initial ? "Edit relationship" : "Create relationship"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="border border-white/10 px-3 py-1.5 text-xs uppercase tracking-[0.14em] text-stone-300"
          >
            Close
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-5">
          <label className="block space-y-2">
            <span className="text-xs uppercase tracking-[0.16em] text-stone-500">
              Source dataset
            </span>
            <select
              value={sourceDataset}
              onChange={(e) =>
                setSourceDataset(e.target.value ? Number(e.target.value) : "")
              }
              className="w-full border border-white/10 bg-[#071018] px-3 py-2"
            >
              <option value="">Select dataset</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block space-y-2">
            <span className="text-xs uppercase tracking-[0.16em] text-stone-500">
              Target dataset
            </span>
            <select
              value={targetDataset}
              onChange={(e) =>
                setTargetDataset(e.target.value ? Number(e.target.value) : "")
              }
              className="w-full border border-white/10 bg-[#071018] px-3 py-2"
            >
              <option value="">Select dataset</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-[0.16em] text-stone-500">
                Column pairs
              </span>
              <button
                type="button"
                onClick={() => setPairs((prev) => [...prev, emptyPair()])}
                className="text-xs uppercase tracking-[0.14em] text-teal-200"
              >
                Add pair
              </button>
            </div>
            {pairs.map((pair, index) => (
              <div key={index} className="grid grid-cols-2 gap-2">
                <select
                  value={pair.source_column}
                  onChange={(e) =>
                    setPairs((prev) =>
                      prev.map((p, i) =>
                        i === index ? { ...p, source_column: e.target.value } : p,
                      ),
                    )
                  }
                  className="border border-white/10 bg-[#071018] px-2 py-2 text-sm"
                >
                  <option value="">Source column</option>
                  {sourceColumns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
                <select
                  value={pair.target_column}
                  onChange={(e) =>
                    setPairs((prev) =>
                      prev.map((p, i) =>
                        i === index ? { ...p, target_column: e.target.value } : p,
                      ),
                    )
                  }
                  className="border border-white/10 bg-[#071018] px-2 py-2 text-sm"
                >
                  <option value="">Target column</option>
                  {targetColumns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="space-y-2">
              <span className="text-xs uppercase tracking-[0.16em] text-stone-500">
                Cardinality
              </span>
              <select
                value={cardinality}
                onChange={(e) => setCardinality(e.target.value)}
                className="w-full border border-white/10 bg-[#071018] px-2 py-2 text-sm"
              >
                <option value="one_to_one">One-to-one</option>
                <option value="one_to_many">One-to-many</option>
                <option value="many_to_one">Many-to-one</option>
                <option value="many_to_many">Many-to-many</option>
                <option value="unknown">Unknown</option>
              </select>
            </label>
            <label className="space-y-2">
              <span className="text-xs uppercase tracking-[0.16em] text-stone-500">
                Join type
              </span>
              <select
                value={joinType}
                onChange={(e) => setJoinType(e.target.value)}
                className="w-full border border-white/10 bg-[#071018] px-2 py-2 text-sm"
              >
                <option value="inner">INNER</option>
                <option value="left">LEFT</option>
                <option value="right">RIGHT</option>
                <option value="full">FULL OUTER</option>
              </select>
            </label>
            <label className="space-y-2">
              <span className="text-xs uppercase tracking-[0.16em] text-stone-500">
                Type
              </span>
              <select
                value={relationshipType}
                onChange={(e) => setRelationshipType(e.target.value)}
                className="w-full border border-white/10 bg-[#071018] px-2 py-2 text-sm"
              >
                <option value="foreign_key">Foreign key</option>
                <option value="lookup">Lookup</option>
                <option value="possible_join">Possible join</option>
                <option value="shared_dimension">Shared dimension</option>
              </select>
            </label>
          </div>

          {error ? <p className="text-sm text-amber-300">{error}</p> : null}

          {testResult ? (
            <div className="space-y-3 border border-white/10 p-3">
              <p className="text-xs uppercase tracking-[0.16em] text-teal-200">
                Test result
              </p>
              <p className="text-sm text-stone-300">
                Coverage {(testResult.coverage * 100).toFixed(1)}% · matched{" "}
                {testResult.matched_source_rows}/{testResult.source_row_count}
              </p>
              {testResult.warnings.length ? (
                <ul className="space-y-1 text-sm text-amber-200">
                  {testResult.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              ) : null}
              <div className="max-h-48 overflow-auto text-xs text-stone-400">
                {testResult.preview.slice(0, 5).map((row, idx) => (
                  <pre key={idx} className="mb-2 whitespace-pre-wrap border-b border-white/5 pb-2">
                    {JSON.stringify(row, null, 2)}
                  </pre>
                ))}
              </div>
            </div>
          ) : null}
        </div>

        <div className="flex gap-2 border-t border-white/10 px-5 py-4">
          <button
            type="button"
            onClick={onTest}
            disabled={testing}
            className="border border-white/15 px-4 py-3 text-xs font-semibold uppercase tracking-[0.16em] text-stone-200 disabled:opacity-60"
          >
            {testing ? "Testing…" : "Test relationship"}
          </button>
          <button
            type="button"
            onClick={onSave}
            disabled={saving}
            className="flex-1 bg-teal-300 px-4 py-3 text-xs font-bold uppercase tracking-[0.16em] text-slate-950 disabled:opacity-60"
          >
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}
