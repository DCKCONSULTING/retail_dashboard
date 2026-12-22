"use client";

import { MoreHorizontal, RefreshCw, Table2, Trash2 } from "lucide-react";
import { useState } from "react";
import type { DashboardWidget } from "@/lib/api";
import { formatColumnName } from "@/lib/display-names";
import { WidgetRenderer } from "./WidgetRenderer";

export function WidgetCard({
  widget,
  compact = false,
  onRefresh,
  onRemove,
  onChangeViz,
  onAsk,
}: {
  widget: DashboardWidget;
  compact?: boolean;
  onRefresh: () => void;
  onRemove: () => void;
  onChangeViz: (viz: string) => void;
  onAsk: () => void;
}) {
  const [open, setOpen] = useState(false);
  const isKpi =
    widget.widget_type === "kpi" ||
    widget.visualization === "kpi" ||
    widget.cached_data?.kind === "kpi";
  const attribution =
    typeof widget.cached_data?.attribution === "string"
      ? widget.cached_data.attribution
      : widget.cached_data?.attribution
        ? JSON.stringify(widget.cached_data.attribution)
        : null;

  return (
    <div
      className={`widget-card flex h-full flex-col border border-[var(--border)] ${
        isKpi ? "widget-card-kpi" : ""
      }`}
    >
      <div
        className="widget-drag-handle flex cursor-grab items-start justify-between gap-2 border-b border-[var(--border)] active:cursor-grabbing"
        style={{ padding: compact ? "0.55rem 0.75rem" : "var(--card-pad)" }}
      >
        <div className="min-w-0">
          <h3 className="truncate text-sm font-medium text-[var(--foreground)]">
            {formatColumnName(widget.title)}
          </h3>
          {!compact && widget.description ? (
            <p className="truncate text-xs text-[var(--muted)]">{widget.description}</p>
          ) : null}
        </div>
        <div className="relative">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="border border-[var(--border)] p-1 text-[var(--muted)] hover:text-[var(--foreground)]"
            aria-label="Widget actions"
          >
            <MoreHorizontal className="h-4 w-4" />
          </button>
          {open ? (
            <div className="absolute right-0 z-20 mt-1 w-48 border border-[var(--border)] bg-[var(--panel-elevated)] py-1 text-xs shadow-[var(--shadow)]">
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[var(--muted-strong)] hover:bg-[var(--signal-soft)]"
                onClick={() => {
                  setOpen(false);
                  onAsk();
                }}
              >
                Ask AI about this
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[var(--muted-strong)] hover:bg-[var(--signal-soft)]"
                onClick={() => {
                  setOpen(false);
                  onRefresh();
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[var(--muted-strong)] hover:bg-[var(--signal-soft)]"
                onClick={() => {
                  setOpen(false);
                  onChangeViz("bar");
                }}
              >
                Bar chart
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[var(--muted-strong)] hover:bg-[var(--signal-soft)]"
                onClick={() => {
                  setOpen(false);
                  onChangeViz("line");
                }}
              >
                Line chart
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[var(--muted-strong)] hover:bg-[var(--signal-soft)]"
                onClick={() => {
                  setOpen(false);
                  onChangeViz("table");
                }}
              >
                <Table2 className="h-3.5 w-3.5" /> Table
              </button>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[var(--amber)] hover:bg-[var(--signal-soft)]"
                onClick={() => {
                  setOpen(false);
                  onRemove();
                }}
              >
                <Trash2 className="h-3.5 w-3.5" /> Remove
              </button>
            </div>
          ) : null}
        </div>
      </div>
      <div
        className="min-h-0 flex-1"
        style={{ padding: compact ? "0.55rem 0.75rem" : "var(--card-pad)" }}
      >
        <WidgetRenderer widget={widget} />
      </div>
      {!compact ? (
        <div className="template-label flex items-center justify-between border-t border-[var(--border)] px-3 py-1.5 text-[10px] text-[var(--muted)]">
          <span>{widget.visualization}</span>
          <span>
            {widget.last_refreshed_at
              ? `Refreshed ${widget.last_refreshed_at}`
              : attribution || "—"}
          </span>
        </div>
      ) : null}
    </div>
  );
}
