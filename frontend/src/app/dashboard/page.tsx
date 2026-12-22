"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { Bot, Palette, RefreshCw, Sparkles } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CopilotPanel } from "@/components/dashboard/CopilotPanel";
import { DashboardCanvas } from "@/components/dashboard/DashboardCanvas";
import {
  FilterFab,
  FilterToolbar,
} from "@/components/dashboard/FilterToolbar";
import { WidgetCard } from "@/components/dashboard/WidgetCard";
import { useAuthStore } from "@/lib/auth-store";
import { useDashboardStore } from "@/lib/dashboard-store";
import { isTemplateId } from "@/lib/dashboard-templates";
import { useTemplateStore } from "@/lib/template-store";
import type { DashboardWidget } from "@/lib/api";

const SECTION_LABELS: Record<string, string> = {
  overview: "Business Overview",
  trends: "Trends",
  breakdown: "Performance Breakdown",
  rankings: "Rankings",
  cross: "Cross-Dataset Insights",
  tables: "Data Tables",
  alerts: "Alerts & Data Quality",
  other: "Additional Insights",
};

function DashboardPageInner() {
  const token = useAuthStore((s) => s.token);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const setGalleryOpen = useTemplateStore((s) => s.setGalleryOpen);
  const hydrateTemplate = useTemplateStore((s) => s.hydrate);
  const {
    dashboard,
    widgets,
    filterDefinitions,
    activeFilters,
    suggestions,
    stats,
    messages,
    loading,
    generating,
    filtering,
    commanding,
    error,
    lastExplanation,
    copilotOpen,
    setCopilotOpen,
    load,
    regenerate,
    applyFilters,
    clearFilters,
    sendCommand,
    persistLayout,
    removeWidget,
    refreshWidget,
    changeVisualization,
  } = useDashboardStore();

  useEffect(() => {
    void load(token);
  }, [load, token]);

  useEffect(() => {
    const appearance = (dashboard?.configuration?.appearance || {}) as {
      template_id?: string;
    };
    if (isTemplateId(appearance.template_id)) {
      hydrateTemplate(appearance.template_id);
    }
  }, [dashboard?.id, dashboard?.configuration, hydrateTemplate]);

  const bySection = useMemo(() => {
    const map: Record<string, DashboardWidget[]> = {};
    for (const w of widgets) {
      const key = w.section || "other";
      if (!map[key]) map[key] = [];
      map[key].push(w);
    }
    return map;
  }, [widgets]);

  const kpis = bySection.overview || [];
  const canvasWidgets = widgets.filter((w) => w.section !== "overview");
  // Fit overview KPI cards into at most 2 rows (columns = ceil(count / 2)).
  const kpiColumnCount = Math.max(2, Math.ceil(Math.max(kpis.length, 1) / 2));

  return (
    <AppShell
      dense
      title="Dashboard"
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setGalleryOpen(true)}
            className="inline-flex items-center gap-2 border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.14em] text-[var(--muted-strong)]"
          >
            <Palette className="h-3.5 w-3.5" />
            Appearance
          </button>
          <button
            type="button"
            onClick={() => setCopilotOpen(true)}
            className="inline-flex items-center gap-2 bg-[var(--signal)] px-3 py-2 text-xs font-bold uppercase tracking-[0.14em] text-white"
          >
            <Bot className="h-3.5 w-3.5" />
            AI Assistance
          </button>
          <button
            type="button"
            onClick={() => void regenerate(token)}
            disabled={generating}
            className="inline-flex items-center gap-2 border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.14em] text-[var(--muted-strong)] disabled:opacity-50"
          >
            <Sparkles className={`h-3.5 w-3.5 ${generating ? "animate-spin" : ""}`} />
            Regenerate
          </button>
          <button
            type="button"
            onClick={() => void load(token)}
            className="inline-flex items-center gap-2 border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.14em] text-[var(--muted-strong)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      }
    >
      {filtering ? (
        <p className="mb-3 text-xs uppercase tracking-[0.14em] text-[var(--signal-fg)]">
          Updating dashboard with filters…
        </p>
      ) : null}

      {error ? <p className="mb-4 text-sm text-[var(--amber)]">{error}</p> : null}

      {loading || generating ? (
        <div className="grid gap-3 md:grid-cols-4">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div
              key={i}
              className="h-28 animate-pulse border border-[var(--border)] bg-[var(--panel)]"
            />
          ))}
        </div>
      ) : widgets.length === 0 ? (
        <div className="border border-dashed border-[var(--border-strong)] bg-[var(--panel)] p-8">
          {stats.dataset_count > 0 ? (
            <>
              <h2 className="text-lg font-medium text-[var(--foreground)]">
                Preparing your intelligence dashboard
              </h2>
              <p className="mt-2 text-sm text-[var(--muted)]">
                Usable datasets were found. Click Regenerate if widgets did not
                appear automatically.
              </p>
              <button
                type="button"
                onClick={() => void regenerate(token)}
                className="mt-4 bg-[var(--signal)] px-4 py-2 text-xs font-bold uppercase tracking-[0.14em] text-white"
              >
                Generate dashboard
              </button>
            </>
          ) : (
            <>
              <h2 className="text-lg font-medium text-[var(--foreground)]">
                Connect data to begin
              </h2>
              <p className="mt-2 text-sm text-[var(--muted)]">
                Upload datasets under Data Sources. The dashboard will generate
                KPIs, charts, tables, and alerts automatically from your data.
              </p>
            </>
          )}
        </div>
      ) : (
        <div className="dashboard-section-gap flex flex-col">
          {kpis.length ? (
            <section>
              <h2 className="template-label mb-3 text-xs text-[var(--muted)]">
                {SECTION_LABELS.overview}
              </h2>
              <div
                className="dashboard-kpi-grid"
                style={{
                  gridTemplateColumns: `repeat(${kpiColumnCount}, minmax(0, 1fr))`,
                }}
              >
                {kpis.map((widget) => (
                  <div key={widget.id} className="min-h-[var(--kpi-min-height)]">
                    <WidgetCard
                      widget={widget}
                      compact
                      onRefresh={() => void refreshWidget(token, widget.id)}
                      onRemove={() => void removeWidget(token, widget.id)}
                      onChangeViz={(viz) =>
                        void changeVisualization(token, widget.id, viz)
                      }
                      onAsk={() => {
                        setCopilotOpen(true);
                        void sendCommand(
                          token,
                          `Explain the KPI "${widget.title}" and what is driving it.`,
                        );
                      }}
                    />
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {canvasWidgets.length ? (
            <section>
              <h2 className="template-label mb-3 text-xs text-[var(--muted)]">
                Analytics workspace
              </h2>
              <DashboardCanvas
                widgets={canvasWidgets}
                onLayoutChange={(layouts) => void persistLayout(token, layouts)}
                onRefresh={(id) => void refreshWidget(token, id)}
                onRemove={(id) => void removeWidget(token, id)}
                onChangeViz={(id, viz) =>
                  void changeVisualization(token, id, viz)
                }
                onAsk={(widget) => {
                  setCopilotOpen(true);
                  void sendCommand(
                    token,
                    `Explain the widget "${widget.title}" and suggest improvements.`,
                  );
                }}
              />
            </section>
          ) : null}
        </div>
      )}

      {!copilotOpen && !filtersOpen ? (
        <FilterFab
          open={filtersOpen}
          activeCount={activeFilters.length}
          onClick={() => setFiltersOpen(true)}
        />
      ) : null}

      <FilterToolbar
        open={filtersOpen}
        onClose={() => setFiltersOpen(false)}
        definitions={filterDefinitions}
        active={activeFilters}
        token={token}
        applying={filtering}
        onApply={(next) => void applyFilters(token, next)}
        onClearAll={() => void clearFilters(token)}
      />

      <CopilotPanel
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        suggestions={suggestions}
        commanding={commanding}
        messages={messages}
        lastExplanation={lastExplanation}
        error={error}
        onSubmit={(message) => sendCommand(token, message)}
        onSuggestion={(message) => void sendCommand(token, message)}
      />
    </AppShell>
  );
}

export default function DashboardPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[var(--background)] text-[var(--foreground)]">
          <p className="animate-pulse text-sm uppercase tracking-[0.3em]">
            Loading dashboard…
          </p>
        </div>
      }
    >
      <DashboardPageInner />
    </Suspense>
  );
}
