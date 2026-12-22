"use client";

import { Check, Eye, Palette, X } from "lucide-react";
import {
  DASHBOARD_TEMPLATES,
  type TemplateId,
} from "@/lib/dashboard-templates";
import { useDashboardStore } from "@/lib/dashboard-store";
import { useTemplateStore } from "@/lib/template-store";
import type { DashboardWidget } from "@/lib/api";

export function TemplateGallery({
  token,
  open,
  onClose,
}: {
  token: string | null;
  open: boolean;
  onClose: () => void;
}) {
  const templateId = useTemplateStore((s) => s.templateId);
  const previewId = useTemplateStore((s) => s.previewId);
  const saving = useTemplateStore((s) => s.saving);
  const previewTemplate = useTemplateStore((s) => s.previewTemplate);
  const applyTemplate = useTemplateStore((s) => s.applyTemplate);
  const setWidgets = useDashboardStore((s) => s.setWidgets);
  const dashboard = useDashboardStore((s) => s.dashboard);

  if (!open) return null;

  const activeId = previewId || templateId;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button
        type="button"
        className="absolute inset-0 bg-[var(--overlay)]"
        aria-label="Close templates"
        onClick={() => {
          previewTemplate(null);
          onClose();
        }}
      />
      <aside className="relative flex h-full w-full max-w-xl flex-col border-l border-[var(--border)] bg-[var(--panel)] shadow-[var(--shadow-elevated)]">
        <div className="flex items-start justify-between gap-3 border-b border-[var(--border)] px-5 py-4">
          <div>
            <p className="inline-flex items-center gap-2 text-[10px] uppercase tracking-[0.18em] text-[var(--muted)]">
              <Palette className="h-3.5 w-3.5" />
              Dashboard appearance
            </p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--foreground)]">
              Design templates
            </h2>
            <p className="mt-1 text-sm text-[var(--muted)]">
              Preview and apply a visual system. Your data, widgets, and filters
              stay the same.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              previewTemplate(null);
              onClose();
            }}
            className="border border-[var(--border)] p-1.5 text-[var(--muted)]"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {DASHBOARD_TEMPLATES.map((template) => {
            const selected = templateId === template.id;
            const previewing = previewId === template.id;
            return (
              <article
                key={template.id}
                className={`overflow-hidden border border-[var(--border)] bg-[var(--panel-elevated)] ${
                  selected || previewing ? "ring-2 ring-[var(--signal)]" : ""
                }`}
                style={{ borderRadius: "var(--radius)" }}
              >
                <div
                  className="relative h-28 border-b border-[var(--border)] p-4"
                  style={{ background: template.preview.surface }}
                >
                  <div className="flex h-full gap-2">
                    <div
                      className="w-10 rounded"
                      style={{ background: template.preview.swatches[2] }}
                    />
                    <div className="flex flex-1 flex-col gap-2">
                      <div
                        className="h-4 w-1/2 rounded"
                        style={{ background: template.preview.accent }}
                      />
                      <div className="grid flex-1 grid-cols-3 gap-2">
                        {template.preview.swatches.slice(0, 3).map((color) => (
                          <div
                            key={color}
                            className="rounded border border-black/5"
                            style={{ background: color }}
                          />
                        ))}
                      </div>
                    </div>
                  </div>
                  {selected ? (
                    <span className="absolute right-3 top-3 inline-flex items-center gap-1 rounded bg-[var(--signal)] px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-white">
                      <Check className="h-3 w-3" /> Selected
                    </span>
                  ) : null}
                </div>

                <div className="space-y-3 p-4">
                  <div>
                    <h3 className="text-base font-semibold text-[var(--foreground)]">
                      {template.name}
                    </h3>
                    <p className="mt-1 text-sm text-[var(--muted)]">
                      {template.description}
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {template.preview.swatches.map((swatch) => (
                      <span
                        key={swatch}
                        className="h-5 w-5 rounded-full border border-black/10"
                        style={{ background: swatch }}
                        title={swatch}
                      />
                    ))}
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {template.tags.map((tag) => (
                      <span
                        key={tag}
                        className="border border-[var(--border)] px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>

                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        previewTemplate(
                          previewing ? null : (template.id as TemplateId),
                        )
                      }
                      className="inline-flex flex-1 items-center justify-center gap-1 border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.12em] text-[var(--muted-strong)]"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {previewing ? "Stop preview" : "Preview"}
                    </button>
                    <button
                      type="button"
                      disabled={saving || selected}
                      onClick={() => {
                        void (async () => {
                          const result = await applyTemplate(
                            token,
                            template.id as TemplateId,
                          );
                          const widgets = (
                            result?.dashboard as
                              | { widgets?: DashboardWidget[] }
                              | undefined
                          )?.widgets;
                          if (widgets) setWidgets(widgets);
                          if (result?.dashboard && dashboard) {
                            // Keep local configuration appearance in sync.
                            useDashboardStore.setState({
                              dashboard: {
                                ...dashboard,
                                configuration: {
                                  ...(dashboard.configuration || {}),
                                  appearance: {
                                    ...((dashboard.configuration
                                      ?.appearance as object) || {}),
                                    template_id: template.id,
                                  },
                                },
                                widgets: widgets || dashboard.widgets,
                              },
                            });
                          }
                          onClose();
                        })();
                      }}
                      className="inline-flex flex-1 items-center justify-center gap-1 bg-[var(--signal)] px-3 py-2 text-xs font-bold uppercase tracking-[0.12em] text-white disabled:opacity-50"
                    >
                      {selected ? "Applied" : saving ? "Saving…" : "Apply"}
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>

        <div className="border-t border-[var(--border)] px-5 py-3 text-xs text-[var(--muted)]">
          Active: {DASHBOARD_TEMPLATES.find((t) => t.id === activeId)?.name}
        </div>
      </aside>
    </div>
  );
}
