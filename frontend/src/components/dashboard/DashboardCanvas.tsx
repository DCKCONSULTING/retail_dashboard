"use client";

import { useEffect, useRef } from "react";
import { GridStack } from "gridstack";
import "gridstack/dist/gridstack.min.css";
import type { DashboardWidget } from "@/lib/api";
import { getTemplate } from "@/lib/dashboard-templates";
import { useTemplateStore } from "@/lib/template-store";
import { WidgetCard } from "./WidgetCard";

export function DashboardCanvas({
  widgets,
  onLayoutChange,
  onRefresh,
  onRemove,
  onChangeViz,
  onAsk,
}: {
  widgets: DashboardWidget[];
  onLayoutChange: (
    layouts: Array<{ id: number; x: number; y: number; w: number; h: number }>,
  ) => void;
  onRefresh: (id: number) => void;
  onRemove: (id: number) => void;
  onChangeViz: (id: number, viz: string) => void;
  onAsk: (widget: DashboardWidget) => void;
}) {
  const gridRef = useRef<HTMLDivElement>(null);
  const gridInstance = useRef<GridStack | null>(null);
  const persistTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const templateId = useTemplateStore((s) => s.previewId || s.templateId);
  const widgetKey = widgets.map((w) => `${w.id}:${w.layout?.x}:${w.layout?.y}:${w.layout?.w}:${w.layout?.h}`).join(",");

  useEffect(() => {
    if (!gridRef.current) return;
    if (gridInstance.current) {
      gridInstance.current.destroy(false);
      gridInstance.current = null;
    }

    const template = getTemplate(templateId);
    const grid = GridStack.init(
      {
        column: 12,
        cellHeight: template.layout.cellHeight,
        margin: template.layout.canvasMargin,
        animate: true,
        draggable: { handle: ".widget-drag-handle" },
      },
      gridRef.current,
    );
    if (!grid) return;
    gridInstance.current = grid;

    const onChange = () => {
      const active = gridInstance.current;
      if (!active) return;
      if (persistTimer.current) clearTimeout(persistTimer.current);
      persistTimer.current = setTimeout(() => {
        const current = gridInstance.current;
        if (!current) return;
        const nodes = current.getGridItems();
        const layouts = nodes
          .map((el) => {
            const id = Number(el.getAttribute("gs-id"));
            const node = el.gridstackNode;
            if (!id || !node) return null;
            return {
              id,
              x: node.x || 0,
              y: node.y || 0,
              w: node.w || 6,
              h: node.h || 4,
            };
          })
          .filter(Boolean) as Array<{
          id: number;
          x: number;
          y: number;
          w: number;
          h: number;
        }>;
        if (layouts.length) onLayoutChange(layouts);
      }, 400);
    };

    grid.on("change", onChange);
    return () => {
      grid.off("change");
      grid.destroy(false);
      gridInstance.current = null;
    };
  }, [widgetKey, onLayoutChange, templateId]);

  if (!widgets.length) return null;

  return (
    <div className="dashboard-gridstack w-full">
      <div className="grid-stack" ref={gridRef}>
        {widgets.map((widget) => {
          const layout = widget.layout || {};
          return (
            <div
              key={widget.id}
              className="grid-stack-item"
              gs-id={String(widget.id)}
              gs-x={layout.x ?? 0}
              gs-y={layout.y ?? 0}
              gs-w={layout.w ?? 6}
              gs-h={layout.h ?? 4}
            >
              <div className="grid-stack-item-content overflow-hidden">
                <WidgetCard
                  widget={widget}
                  onRefresh={() => onRefresh(widget.id)}
                  onRemove={() => onRemove(widget.id)}
                  onChangeViz={(viz) => onChangeViz(widget.id, viz)}
                  onAsk={() => onAsk(widget)}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
