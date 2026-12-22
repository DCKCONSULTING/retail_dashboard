"use client";

import { useCallback, useEffect, useState } from "react";
import {
  FileSpreadsheet,
  RefreshCw,
  Replace,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  apiUpload,
  type UploadedFileItem,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatColumnName } from "@/lib/display-names";

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DataSourcesPage() {
  const token = useAuthStore((s) => s.token);
  const [files, setFiles] = useState<UploadedFileItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const loadFiles = useCallback(async () => {
    const result = await apiRequest<UploadedFileItem[]>("/analytics/files/", {
      token,
    });
    if (!result.ok) {
      setError(result.error);
      setLoading(false);
      return;
    }
    setFiles(result.data);
    setLoading(false);
    setError(null);
  }, [token]);

  useEffect(() => {
    void loadFiles();
    const timer = setInterval(() => {
      void loadFiles();
    }, 4000);
    return () => clearInterval(timer);
  }, [loadFiles]);

  async function uploadList(fileList: FileList | File[]) {
    const selected = Array.from(fileList);
    if (!selected.length) return;
    setUploading(true);
    setError(null);
    const form = new FormData();
    selected.forEach((file) => form.append("files", file));
    const result = await apiUpload<UploadedFileItem[]>(
      "/analytics/files/",
      form,
      token,
    );
    setUploading(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    await loadFiles();
  }

  async function onDelete(id: number) {
    const result = await apiRequest(`/analytics/files/${id}/`, {
      method: "DELETE",
      token,
    });
    if (!result.ok) {
      setError(result.error);
      return;
    }
    await loadFiles();
  }

  async function onReprocess(id: number) {
    const result = await apiRequest(`/analytics/files/${id}/reprocess/`, {
      method: "POST",
      token,
    });
    if (!result.ok) {
      setError(result.error);
      return;
    }
    await loadFiles();
  }

  async function onReplace(id: number, file?: File | null) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    const result = await apiUpload(`/analytics/files/${id}/replace/`, form, token);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    await loadFiles();
  }

  return (
    <AppShell
      title="Data sources"
      subtitle="Upload Excel or CSV files. Filenames stay intact and feed AI discovery alongside sheet and column inspection."
    >
      <section
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          void uploadList(e.dataTransfer.files);
        }}
        className={`flex w-full flex-col items-center justify-center gap-4 border border-dashed px-6 py-14 transition ${
          dragOver
            ? "border-teal-300 bg-teal-300/10"
            : "border-white/15 bg-white/[0.02]"
        }`}
      >
        <Upload className="h-8 w-8 text-teal-300" />
        <p className="text-center text-stone-200">
          Drag and drop .xlsx, .xls, or .csv files here
        </p>
        <label className="cursor-pointer bg-teal-300 px-5 py-3 text-xs font-bold uppercase tracking-[0.18em] text-slate-950">
          {uploading ? "Uploading…" : "Browse files"}
          <input
            type="file"
            multiple
            accept=".xlsx,.xls,.csv"
            className="hidden"
            disabled={uploading}
            onChange={(e) => {
              if (e.target.files) void uploadList(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
      </section>

      {error ? <p className="mt-4 text-sm text-amber-300">{error}</p> : null}

      <section className="mt-8 w-full">
        <div className="mb-4 flex w-full items-center justify-between">
          <h2 className="font-[family-name:var(--font-display)] text-2xl">
            Upload history
          </h2>
          <button
            type="button"
            onClick={() => void loadFiles()}
            className="inline-flex items-center gap-2 border border-white/15 px-3 py-2 text-xs uppercase tracking-[0.16em] text-stone-300"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {loading ? (
          <p className="animate-pulse text-sm uppercase tracking-[0.2em] text-teal-200">
            Loading files…
          </p>
        ) : files.length === 0 ? (
          <p className="text-stone-400">No files uploaded yet.</p>
        ) : (
          <div className="flex w-full flex-col gap-3">
            {files.map((file) => (
              <article
                key={file.id}
                className="w-full border border-white/10 bg-white/[0.02] p-4"
              >
                <div className="flex w-full flex-wrap items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <FileSpreadsheet className="mt-1 h-5 w-5 text-teal-300" />
                    <div>
                      <p className="font-[family-name:var(--font-display)] text-lg text-stone-50">
                        {file.original_filename}
                      </p>
                      <p className="mt-1 text-xs uppercase tracking-[0.16em] text-stone-500">
                        {file.file_type} · {formatBytes(file.file_size)} ·{" "}
                        {file.processing_status}
                      </p>
                      {file.processing_error ? (
                        <p className="mt-2 text-sm text-amber-300">
                          {file.processing_error}
                        </p>
                      ) : null}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedId((id) => (id === file.id ? null : file.id))
                      }
                      className="border border-white/15 px-3 py-2 text-xs uppercase tracking-[0.14em] text-stone-300"
                    >
                      {expandedId === file.id ? "Hide" : "Inspect"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void onReprocess(file.id)}
                      className="inline-flex items-center gap-1 border border-white/15 px-3 py-2 text-xs uppercase tracking-[0.14em] text-stone-300"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Reprocess
                    </button>
                    <label className="inline-flex cursor-pointer items-center gap-1 border border-white/15 px-3 py-2 text-xs uppercase tracking-[0.14em] text-stone-300">
                      <Replace className="h-3.5 w-3.5" />
                      Replace
                      <input
                        type="file"
                        accept=".xlsx,.xls,.csv"
                        className="hidden"
                        onChange={(e) => {
                          void onReplace(file.id, e.target.files?.[0]);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => void onDelete(file.id)}
                      className="inline-flex items-center gap-1 border border-amber-300/30 px-3 py-2 text-xs uppercase tracking-[0.14em] text-amber-200"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  </div>
                </div>

                {expandedId === file.id ? (
                  <div className="mt-4 border-t border-white/10 pt-4">
                    {(file.inspection_result?.sheets || []).length === 0 ? (
                      <p className="text-sm text-stone-500">
                        Inspection pending or unavailable.
                      </p>
                    ) : (
                      <div className="grid w-full gap-3 md:grid-cols-2">
                        {(file.inspection_result.sheets || []).map((sheet) => (
                          <div
                            key={sheet.sheet_name}
                            className="border border-white/10 p-3"
                          >
                            <p className="text-sm text-teal-200">
                              Sheet: {sheet.sheet_name}
                            </p>
                            <p className="mt-1 text-xs text-stone-500">
                              {sheet.row_count} rows · {sheet.column_count} columns
                            </p>
                            <ul className="mt-3 space-y-1 text-sm text-stone-300">
                              {sheet.columns.slice(0, 8).map((col) => (
                                <li
                                  key={col.original_name}
                                  title={col.original_name}
                                >
                                  {formatColumnName(col.original_name)}{" "}
                                  <span className="text-stone-500">
                                    ({col.inferred_type})
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </section>
    </AppShell>
  );
}
