"use client";

import { useEffect, useMemo, useState } from "react";
import { Filter, Plus, RotateCcw, X } from "lucide-react";
import {
  apiRequest,
  type ActiveDashboardFilter,
  type DashboardFilter,
} from "@/lib/api";
import { formatFilterLabel } from "@/lib/display-names";

type OptionsResponse = {
  ok: boolean;
  options: Array<{ value: string; label: string; count: number }>;
  has_more?: boolean;
};

function filterDisplayLabel(definition: DashboardFilter): string {
  return (
    definition.label ||
    definition.column_display_name ||
    formatFilterLabel(definition.column, {
      datasetName: definition.dataset_name,
      includeDataset: false,
    })
  );
}

function filterFullLabel(definition: DashboardFilter): string {
  return (
    definition.full_label ||
    formatFilterLabel(definition.column, {
      datasetName: definition.dataset_name || definition.dataset_display_name,
      includeDataset: true,
    })
  );
}

function FilterChip({
  definition,
  active,
  token,
  onChange,
  onClear,
}: {
  definition: DashboardFilter;
  active?: ActiveDashboardFilter;
  token: string | null;
  onChange: (next: ActiveDashboardFilter) => void;
  onClear: () => void;
}) {
  const filterType = definition.filter_type || definition.type || "categorical";
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [options, setOptions] = useState<Array<{ value: string; label: string }>>(
    [],
  );
  const [loadingOptions, setLoadingOptions] = useState(false);

  useEffect(() => {
    if (!open || filterType !== "categorical") return;
    const handle = setTimeout(() => {
      void (async () => {
        setLoadingOptions(true);
        const result = await apiRequest<OptionsResponse>(
          `/analytics/dashboard/filters/options/?dataset_id=${definition.dataset_id}&column=${encodeURIComponent(definition.column)}&search=${encodeURIComponent(search)}&page_size=40`,
          { token },
        );
        setLoadingOptions(false);
        if (result.ok) setOptions(result.data.options || []);
      })();
    }, 250);
    return () => clearTimeout(handle);
  }, [open, search, definition.dataset_id, definition.column, filterType, token]);

  const selectedCount = Array.isArray(active?.values) ? active!.values!.length : 0;
  const summary =
    filterType === "date_range"
      ? active?.preset && active.preset !== "custom"
        ? active.preset.replaceAll("_", " ")
        : active?.start && active?.end
          ? `${active.start} → ${active.end}`
          : "All"
      : filterType === "categorical"
        ? selectedCount
          ? `${selectedCount} selected`
          : "All"
        : filterType === "numeric_range"
          ? active?.min != null || active?.max != null
            ? `${active?.min ?? "…"} – ${active?.max ?? "…"}`
            : "All"
          : filterType === "boolean"
            ? active?.value != null
              ? String(active.value)
              : "All"
            : active?.value
              ? String(active.value)
              : "All";

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-2 border border-[var(--border)] bg-[var(--panel-elevated)] px-3 py-1.5 text-xs text-[var(--foreground)]"
      >
        <span className="text-[var(--muted)]">{filterDisplayLabel(definition)}</span>
        <span className="font-medium capitalize text-[var(--signal-fg)]">{summary}</span>
      </button>
      {open ? (
        <div className="absolute left-0 z-30 mt-1 w-72 border border-[var(--border)] bg-[var(--panel)] p-3 shadow-xl">
          {filterType === "date_range" ? (
            <div className="space-y-2">
              <select
                className="w-full border border-[var(--border)] bg-transparent px-2 py-1.5 text-sm text-[var(--foreground)]"
                value={active?.preset || "all"}
                onChange={(e) =>
                  onChange({
                    filter_id: definition.id || `${definition.dataset_id}:${definition.column}`,
                    dataset_id: definition.dataset_id,
                    column: definition.column,
                    filter_type: "date_range",
                    label: filterFullLabel(definition),
                    preset: e.target.value,
                  })
                }
              >
                {(definition.presets || [{ key: "all", label: "All available dates" }]).map(
                  (p) => (
                    <option key={p.key} value={p.key} className="bg-[var(--panel)]">
                      {p.label}
                    </option>
                  ),
                )}
              </select>
              {(active?.preset === "custom" || !active?.preset) && (
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="date"
                    className="border border-[var(--border)] bg-transparent px-2 py-1 text-sm"
                    value={active?.start || definition.available_start || ""}
                    onChange={(e) =>
                      onChange({
                        filter_id:
                          definition.id ||
                          `${definition.dataset_id}:${definition.column}`,
                        dataset_id: definition.dataset_id,
                        column: definition.column,
                        filter_type: "date_range",
                        preset: "custom",
                        start: e.target.value,
                        end: active?.end || definition.available_end || undefined,
                      })
                    }
                  />
                  <input
                    type="date"
                    className="border border-[var(--border)] bg-transparent px-2 py-1 text-sm"
                    value={active?.end || definition.available_end || ""}
                    onChange={(e) =>
                      onChange({
                        filter_id:
                          definition.id ||
                          `${definition.dataset_id}:${definition.column}`,
                        dataset_id: definition.dataset_id,
                        column: definition.column,
                        filter_type: "date_range",
                        preset: "custom",
                        start: active?.start || definition.available_start || undefined,
                        end: e.target.value,
                      })
                    }
                  />
                </div>
              )}
            </div>
          ) : null}

          {filterType === "categorical" ? (
            <div className="space-y-2">
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search…"
                className="w-full border border-[var(--border)] bg-transparent px-2 py-1.5 text-sm"
              />
              <div className="max-h-48 space-y-1 overflow-y-auto">
                {loadingOptions ? (
                  <p className="text-xs text-[var(--muted)]">Loading…</p>
                ) : (
                  options.map((opt) => {
                    const selected = (active?.values || []).map(String).includes(opt.value);
                    return (
                      <label
                        key={opt.value}
                        className="flex cursor-pointer items-center gap-2 px-1 py-1 text-sm text-[var(--muted-strong)]"
                      >
                        <input
                          type="checkbox"
                          checked={selected}
                          onChange={() => {
                            const current = new Set(
                              (active?.values || []).map(String),
                            );
                            if (current.has(opt.value)) current.delete(opt.value);
                            else current.add(opt.value);
                            onChange({
                              filter_id:
                                definition.id ||
                                `${definition.dataset_id}:${definition.column}`,
                              dataset_id: definition.dataset_id,
                              column: definition.column,
                              filter_type: "categorical",
                              values: Array.from(current),
                            });
                          }}
                        />
                        <span className="truncate">{opt.label}</span>
                      </label>
                    );
                  })
                )}
              </div>
            </div>
          ) : null}

          {filterType === "numeric_range" ? (
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                placeholder="Min"
                className="border border-[var(--border)] bg-transparent px-2 py-1.5 text-sm"
                value={active?.min ?? ""}
                onChange={(e) =>
                  onChange({
                    filter_id:
                      definition.id ||
                      `${definition.dataset_id}:${definition.column}`,
                    dataset_id: definition.dataset_id,
                    column: definition.column,
                    filter_type: "numeric_range",
                    min: e.target.value === "" ? undefined : Number(e.target.value),
                    max: active?.max,
                  })
                }
              />
              <input
                type="number"
                placeholder="Max"
                className="border border-[var(--border)] bg-transparent px-2 py-1.5 text-sm"
                value={active?.max ?? ""}
                onChange={(e) =>
                  onChange({
                    filter_id:
                      definition.id ||
                      `${definition.dataset_id}:${definition.column}`,
                    dataset_id: definition.dataset_id,
                    column: definition.column,
                    filter_type: "numeric_range",
                    min: active?.min,
                    max: e.target.value === "" ? undefined : Number(e.target.value),
                  })
                }
              />
            </div>
          ) : null}

          {filterType === "boolean" ? (
            <select
              className="w-full border border-[var(--border)] bg-transparent px-2 py-1.5 text-sm"
              value={
                active?.value === undefined || active?.value === null
                  ? "all"
                  : String(active.value)
              }
              onChange={(e) =>
                onChange({
                  filter_id:
                    definition.id ||
                    `${definition.dataset_id}:${definition.column}`,
                  dataset_id: definition.dataset_id,
                  column: definition.column,
                  filter_type: "boolean",
                  value: e.target.value === "all" ? undefined : e.target.value,
                })
              }
            >
              <option value="all" className="bg-[var(--panel)]">
                All
              </option>
              <option value="true" className="bg-[var(--panel)]">
                True
              </option>
              <option value="false" className="bg-[var(--panel)]">
                False
              </option>
            </select>
          ) : null}

          {filterType === "text" ? (
            <input
              value={String(active?.value || "")}
              onChange={(e) =>
                onChange({
                  filter_id:
                    definition.id ||
                    `${definition.dataset_id}:${definition.column}`,
                  dataset_id: definition.dataset_id,
                  column: definition.column,
                  filter_type: "text",
                  op: "contains",
                  value: e.target.value,
                })
              }
              placeholder="Contains…"
              className="w-full border border-[var(--border)] bg-transparent px-2 py-1.5 text-sm"
            />
          ) : null}

          <div className="mt-3 flex justify-between">
            <button
              type="button"
              onClick={onClear}
              className="text-xs uppercase tracking-[0.12em] text-[var(--muted)]"
            >
              Clear
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-xs uppercase tracking-[0.12em] text-[var(--signal-fg)]"
            >
              Done
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function FilterFab({
  open,
  activeCount,
  onClick,
}: {
  open: boolean;
  activeCount: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="filter-fab fixed bottom-6 right-6 z-30 inline-flex items-center gap-2 bg-[var(--signal)] px-5 py-3 text-sm font-semibold text-white shadow-[var(--shadow-elevated)] transition hover:opacity-95"
      aria-expanded={open}
      aria-label="Open filters"
    >
      <Filter className="h-4 w-4" />
      Filters
      {activeCount > 0 ? (
        <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-white/20 px-1.5 text-xs">
          {activeCount}
        </span>
      ) : null}
    </button>
  );
}

export function FilterToolbar({
  definitions,
  active,
  token,
  applying,
  open,
  onClose,
  onApply,
  onClearAll,
}: {
  definitions: DashboardFilter[];
  active: ActiveDashboardFilter[];
  token: string | null;
  applying: boolean;
  open: boolean;
  onClose: () => void;
  onApply: (next: ActiveDashboardFilter[]) => void;
  onClearAll: () => void;
}) {
  const [draft, setDraft] = useState<ActiveDashboardFilter[]>(active);
  const [moreOpen, setMoreOpen] = useState(false);
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);

  useEffect(() => {
    setDraft(active);
  }, [active]);

  useEffect(() => {
    if (!open) setMoreOpen(false);
  }, [open]);

  const primary = useMemo(() => {
    const base = definitions.filter((d) => d.primary);
    const extras = definitions.filter(
      (d) => d.id && pinnedIds.includes(d.id) && !d.primary,
    );
    return [...base, ...extras];
  }, [definitions, pinnedIds]);

  const more = useMemo(
    () =>
      definitions.filter(
        (d) => !d.primary && !(d.id && pinnedIds.includes(d.id)),
      ),
    [definitions, pinnedIds],
  );

  function upsert(next: ActiveDashboardFilter) {
    setDraft((prev) => {
      const without = prev.filter((p) => p.filter_id !== next.filter_id);
      const empty =
        (next.filter_type === "categorical" && !(next.values || []).length) ||
        (next.filter_type === "date_range" &&
          (next.preset === "all" || (!next.preset && !next.start && !next.end))) ||
        (next.filter_type === "numeric_range" &&
          next.min == null &&
          next.max == null) ||
        (next.filter_type === "boolean" &&
          (next.value === undefined || next.value === null)) ||
        (next.filter_type === "text" && !next.value);
      if (empty) return without;
      return [...without, next];
    });
  }

  function clearOne(filterId: string) {
    setDraft((prev) => prev.filter((p) => p.filter_id !== filterId));
  }

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button
        type="button"
        className="absolute inset-0 bg-[var(--overlay)]"
        aria-label="Close filters"
        onClick={onClose}
      />
      <aside className="relative flex h-full w-full max-w-md flex-col border-l border-[var(--border)] bg-[var(--panel)] shadow-[var(--shadow)]">
        <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3">
          <div>
            <p className="text-[10px] uppercase tracking-[0.16em] text-[var(--muted)]">
              Global filters
            </p>
            <h2 className="text-sm font-semibold text-[var(--foreground)]">
              Filter dashboard
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="border border-[var(--border)] p-1.5 text-[var(--muted)] hover:text-[var(--foreground)]"
            aria-label="Close filter menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {!definitions.length ? (
            <p className="text-sm text-[var(--muted)]">
              No filterable fields discovered yet.
            </p>
          ) : (
            <>
              <div className="space-y-2">
                {primary.map((def) => {
                  const id = def.id || `${def.dataset_id}:${def.column}`;
                  const current = draft.find((a) => a.filter_id === id);
                  return (
                    <div key={id} className="w-full [&_.relative]:w-full [&_button]:w-full [&_button]:justify-between">
                      <FilterChip
                        definition={{ ...def, id }}
                        active={current}
                        token={token}
                        onChange={upsert}
                        onClear={() => clearOne(id)}
                      />
                    </div>
                  );
                })}
              </div>

              <div className="relative">
                <button
                  type="button"
                  onClick={() => setMoreOpen((v) => !v)}
                  className="inline-flex w-full items-center justify-center gap-1 border border-dashed border-[var(--border-strong)] px-3 py-2 text-xs text-[var(--muted)]"
                >
                  <Plus className="h-3 w-3" /> Add filter
                </button>
                {moreOpen ? (
                  <div className="absolute left-0 right-0 z-30 mt-1 max-h-64 overflow-y-auto border border-[var(--border)] bg-[var(--panel-elevated)] py-1 shadow-xl">
                    {more.map((def) => {
                      const id = def.id || `${def.dataset_id}:${def.column}`;
                      return (
                        <button
                          key={id}
                          type="button"
                          className="flex w-full px-3 py-2 text-left text-xs text-[var(--muted-strong)] hover:bg-[var(--signal-soft)]"
                          onClick={() => {
                            setPinnedIds((prev) =>
                              prev.includes(id) ? prev : [...prev, id],
                            );
                            setMoreOpen(false);
                          }}
                        >
                          <span className="truncate">{filterFullLabel(def)}</span>
                          <span className="ml-auto text-[var(--muted)]">
                            {def.filter_type}
                          </span>
                        </button>
                      );
                    })}
                    {!more.length ? (
                      <p className="px-3 py-2 text-xs text-[var(--muted)]">
                        No additional filters
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>

              {draft.length ? (
                <div className="flex flex-wrap gap-2 border-t border-[var(--border)] pt-3">
                  {draft.map((a) => (
                    <span
                      key={a.filter_id}
                      className="inline-flex items-center gap-1 border border-[var(--signal)]/25 bg-[var(--signal-soft)] px-2 py-1 text-[11px] text-[var(--signal-fg)]"
                    >
                      {a.label || formatFilterLabel(a.column)}
                      <button type="button" onClick={() => clearOne(a.filter_id)}>
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              ) : null}
            </>
          )}
        </div>

        <div className="flex items-center gap-2 border-t border-[var(--border)] p-4">
          <button
            type="button"
            onClick={onClearAll}
            className="inline-flex flex-1 items-center justify-center gap-1 border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.12em] text-[var(--muted)]"
          >
            <RotateCcw className="h-3 w-3" /> Clear
          </button>
          <button
            type="button"
            disabled={applying}
            onClick={() => {
              onApply(draft);
              onClose();
            }}
            className="flex-1 bg-[var(--signal)] px-3 py-2 text-xs font-bold uppercase tracking-[0.12em] text-white disabled:opacity-50"
          >
            {applying ? "Applying…" : "Apply"}
          </button>
        </div>
      </aside>
    </div>
  );
}
