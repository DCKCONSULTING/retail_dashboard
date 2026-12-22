"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiRequest, type DatasetListItem } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

export default function DatasetsPage() {
  const token = useAuthStore((s) => s.token);
  const [datasets, setDatasets] = useState<DatasetListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      const result = await apiRequest<DatasetListItem[]>("/analytics/datasets/", {
        token,
      });
      if (cancelled) return;
      if (!result.ok) {
        setError(result.error);
        setLoading(false);
        return;
      }
      setDatasets(result.data);
      setLoading(false);
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <AppShell
      title="Discovered datasets"
      subtitle="Datasets are created only from uploaded files — never from assumed ERP templates."
    >
      {loading ? (
        <p className="animate-pulse text-sm uppercase tracking-[0.2em] text-teal-200">
          Loading datasets…
        </p>
      ) : error ? (
        <p className="text-amber-300">{error}</p>
      ) : datasets.length === 0 ? (
        <div className="w-full border border-white/10 p-8 text-stone-400">
          No datasets yet. Upload files in Data Sources to begin discovery.
        </div>
      ) : (
        <div className="grid w-full gap-4 md:grid-cols-2 xl:grid-cols-3">
          {datasets.map((dataset) => (
            <Link
              key={dataset.id}
              href={`/datasets/${dataset.id}`}
              className="group flex min-h-[220px] w-full flex-col justify-between border border-white/10 bg-gradient-to-br from-teal-400/10 to-transparent p-5 transition hover:border-teal-300/40"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.2em] text-teal-200/80">
                    {dataset.domain || "unclassified"}
                  </p>
                  <h2 className="mt-2 font-[family-name:var(--font-display)] text-xl text-stone-50">
                    {dataset.name}
                  </h2>
                </div>
                <ArrowUpRight className="h-4 w-4 text-stone-500 group-hover:text-teal-200" />
              </div>
              <div className="space-y-2 text-sm text-stone-400">
                <p>Source: {dataset.source_filename}</p>
                <p>
                  {dataset.row_count} records · {dataset.column_count} columns
                </p>
                <p>
                  Confidence {(dataset.confidence * 100).toFixed(0)}% ·{" "}
                  {dataset.discovery_status}
                  {dataset.filename_conflict ? " · filename conflict" : ""}
                </p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </AppShell>
  );
}
