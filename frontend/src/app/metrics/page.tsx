"use client";

import { useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  type MetricComputeResult,
  type MetricDefinition,
  type MetricsComputeResponse,
  type MetricsListResponse,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatColumnName, formatMetricName } from "@/lib/display-names";

export default function MetricsPage() {
  const token = useAuthStore((s) => s.token);
  const [definitions, setDefinitions] = useState<MetricDefinition[]>([]);
  const [computed, setComputed] = useState<MetricComputeResult[]>([]);
  const [missingDomains, setMissingDomains] = useState<string[]>([]);
  const [datasetsInspected, setDatasetsInspected] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function load(refresh = false) {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setError(null);

    const listPath = refresh
      ? "/analytics/metrics/?refresh=1"
      : "/analytics/metrics/";
    const [defs, values] = await Promise.all([
      apiRequest<MetricsListResponse | MetricDefinition[]>(listPath, { token }),
      apiRequest<MetricsComputeResponse | { metrics: MetricComputeResult[] }>(
        "/analytics/metrics/compute/",
        { token },
      ),
    ]);

    if (!defs.ok) {
      setError(defs.error);
      setLoading(false);
      setRefreshing(false);
      return;
    }

    const listPayload = Array.isArray(defs.data)
      ? {
          metrics: defs.data,
          datasets_inspected: 0,
          missing_domains: [] as string[],
          message: null,
        }
      : defs.data;

    setDefinitions(listPayload.metrics || []);
    setDatasetsInspected(listPayload.datasets_inspected || 0);
    setMissingDomains(listPayload.missing_domains || []);
    setMessage(listPayload.message || null);

    if (values.ok) {
      const computePayload = Array.isArray(
        (values.data as MetricsComputeResponse).metrics,
      )
        ? (values.data as MetricsComputeResponse)
        : { metrics: [], missing_domains: [], datasets_inspected: 0 };
      setComputed(computePayload.metrics || []);
      if (computePayload.missing_domains?.length) {
        setMissingDomains(computePayload.missing_domains);
      }
      if (computePayload.datasets_inspected) {
        setDatasetsInspected(computePayload.datasets_inspected);
      }
    }

    setLoading(false);
    setRefreshing(false);
  }

  useEffect(() => {
    void load(false);
  }, [token]);

  const byId = useMemo(() => {
    const map = new Map<number, MetricComputeResult>();
    computed.forEach((item) => map.set(item.metric_id, item));
    return map;
  }, [computed]);

  const cards = definitions.map((definition) => {
    const result = byId.get(definition.id);
    return { definition, result };
  });

  return (
    <AppShell
      title="Metrics foundation"
      subtitle="Derived from your uploaded datasets and confirmed relationships — never from assumed ERP templates."
      actions={
        <button
          type="button"
          onClick={() => void load(true)}
          disabled={refreshing}
          className="inline-flex items-center gap-2 border border-white/15 px-4 py-2.5 text-xs font-semibold uppercase tracking-[0.16em] text-stone-200 disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
          Rediscover
        </button>
      }
    >
      <div className="mb-6 flex w-full flex-wrap items-center justify-between gap-3 text-sm text-stone-400">
        <p>
          Datasets inspected:{" "}
          <span className="text-stone-100">{datasetsInspected}</span>
        </p>
        {message ? <p className="text-teal-200">{message}</p> : null}
      </div>

      {missingDomains.length > 0 ? (
        <div className="mb-6 w-full border border-amber-300/20 bg-amber-300/5 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-amber-200">
            Unavailable domains
          </p>
          <p className="mt-2 text-sm text-stone-300">
            Based on current uploads, these domains are unavailable (not
            fabricated): {missingDomains.join(", ")}.
          </p>
        </div>
      ) : null}

      {loading ? (
        <p className="animate-pulse text-sm uppercase tracking-[0.2em] text-teal-200">
          Computing metrics from uploaded data…
        </p>
      ) : error ? (
        <p className="text-amber-300">{error}</p>
      ) : datasetsInspected > 0 && cards.length === 0 ? (
        <div className="w-full border border-white/10 p-8 text-stone-400">
          No metrics discovered yet
        </div>
      ) : datasetsInspected === 0 && cards.length === 0 ? (
        <div className="w-full border border-white/10 p-8 text-stone-400">
          No datasets found for this account yet.
        </div>
      ) : (
        <div className="grid w-full gap-4 md:grid-cols-2 xl:grid-cols-3">
          {cards.map(({ definition, result }) => (
            <article
              key={definition.id}
              className="flex min-h-[240px] w-full flex-col justify-between border border-white/10 bg-gradient-to-br from-amber-400/10 to-transparent p-5"
            >
              <div>
                <p className="text-xs uppercase tracking-[0.18em] text-stone-500">
                  {result?.available ? "Available" : "Unavailable"} ·{" "}
                  {definition.aggregation || "—"}
                </p>
                <h2 className="mt-2 font-[family-name:var(--font-display)] text-xl text-stone-50">
                  {formatMetricName({
                    columnName: definition.source_column || definition.name,
                    aggregation: definition.aggregation,
                    metricName: definition.name,
                  })}
                </h2>
                <p className="mt-2 text-sm text-stone-400">
                  {definition.description}
                </p>
              </div>

              <div className="mt-4 space-y-1 text-xs text-stone-500">
                <p>
                  Source:{" "}
                  <span className="text-stone-300">
                    {definition.source_dataset_name ||
                      result?.source_dataset ||
                      "—"}
                  </span>
                </p>
                <p>
                  Column:{" "}
                  <span className="text-stone-300">
                    {definition.source_column
                      ? formatColumnName(definition.source_column)
                      : "—"}
                  </span>
                </p>
                <p>
                  Confidence:{" "}
                  <span className="text-stone-300">
                    {((definition.confidence || 0) * 100).toFixed(0)}%
                  </span>
                </p>
                {(definition.available_dimensions || []).length > 0 ? (
                  <p className="line-clamp-2">
                    Dimensions:{" "}
                    <span className="text-stone-300">
                      {definition.available_dimensions.slice(0, 6).join(", ")}
                      {definition.available_dimensions.length > 6 ? "…" : ""}
                    </span>
                  </p>
                ) : null}
              </div>

              {result?.available ? (
                <p className="mt-4 text-3xl font-semibold text-teal-200">
                  {typeof result.value === "number"
                    ? result.value.toLocaleString(undefined, {
                        maximumFractionDigits: 2,
                      })
                    : "—"}
                </p>
              ) : (
                <p className="mt-4 text-sm text-amber-200">
                  {result?.reason || "Unavailable for current uploads."}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </AppShell>
  );
}
