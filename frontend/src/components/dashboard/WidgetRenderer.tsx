"use client";

import dynamic from "next/dynamic";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
} from "@tanstack/react-table";
import { useMemo } from "react";
import type { DashboardWidget } from "@/lib/api";
import {
  formatChartLabel,
  formatColumnName,
  formatMetricName,
  formatTableHeader,
} from "@/lib/display-names";
import { getTemplate } from "@/lib/dashboard-templates";
import { useTemplateStore } from "@/lib/template-store";

const ReactECharts = dynamic(() => import("echarts-for-react"), { ssr: false });

function formatNumber(value: unknown) {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(
    value,
  );
}

function cssVar(name: string, fallback: string) {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return value || fallback;
}

function ChartView({
  visualization,
  labels,
  series,
  seriesName,
}: {
  visualization: string;
  labels: string[];
  series: { name: string; data: Array<number | null> }[];
  seriesName?: string;
}) {
  const templateId = useTemplateStore((s) => s.previewId || s.templateId);
  const option = useMemo(() => {
    const template = getTemplate(templateId);
    const labelColor = cssVar("--chart-label", template.colors.chartLabel);
    const textColor = cssVar("--chart-text", template.colors.chartText);
    const seriesColor = cssVar("--chart-series", template.colors.chartSeries);
    const gridColor = cssVar("--chart-grid", template.colors.chartGrid);
    const tooltipBg = cssVar("--chart-tooltip-bg", template.colors.chartTooltipBg);
    const tooltipBorder = cssVar(
      "--chart-tooltip-border",
      template.colors.chartTooltipBorder,
    );
    const palette = template.chart.palette;
    const data = series[0]?.data || [];
    const rawName = seriesName || series[0]?.name || "Value";
    const name = formatChartLabel(rawName);
    const tooltip = {
      trigger: visualization === "pie" || visualization === "donut" ? "item" : "axis",
      backgroundColor: tooltipBg,
      borderColor: tooltipBorder,
      textStyle: { color: textColor },
    };
    if (visualization === "pie" || visualization === "donut") {
      return {
        backgroundColor: "transparent",
        tooltip,
        legend: { textStyle: { color: labelColor } },
        color: palette,
        series: [
          {
            type: "pie",
            radius: visualization === "donut" ? ["45%", "70%"] : "70%",
            data: labels.map((label, i) => ({
              name: label,
              value: data[i],
              itemStyle: { color: palette[i % palette.length] },
            })),
            label: { color: textColor },
          },
        ],
      };
    }
    const isHorizontal = visualization === "hbar";
    const isLine = visualization === "line" || visualization === "area";
    return {
      backgroundColor: "transparent",
      color: palette,
      grid: { left: 48, right: 16, top: 28, bottom: 40 },
      tooltip,
      legend: { show: true, textStyle: { color: labelColor } },
      xAxis: isHorizontal
        ? {
            type: "value",
            axisLabel: { color: labelColor },
            splitLine: { lineStyle: { color: gridColor } },
          }
        : {
            type: "category",
            data: labels,
            axisLabel: { color: labelColor, rotate: labels.length > 8 ? 30 : 0 },
            axisLine: { lineStyle: { color: gridColor } },
          },
      yAxis: isHorizontal
        ? {
            type: "category",
            data: labels,
            axisLabel: { color: labelColor },
            axisLine: { lineStyle: { color: gridColor } },
          }
        : {
            type: "value",
            axisLabel: { color: labelColor },
            splitLine: { lineStyle: { color: gridColor } },
          },
      series: [
        {
          name,
          type: isLine ? "line" : "bar",
          data,
          areaStyle: visualization === "area" ? { opacity: 0.22 } : undefined,
          itemStyle: {
            color: seriesColor,
            borderRadius: isLine ? 0 : template.chart.barRadius,
          },
          smooth: isLine ? template.chart.smooth : false,
          lineStyle: { width: 2.5, color: seriesColor },
        },
      ],
    };
  }, [visualization, labels, series, seriesName, templateId]);

  return (
    <ReactECharts
      option={option}
      style={{ height: "100%", width: "100%", minHeight: 180 }}
      opts={{ renderer: "canvas" }}
    />
  );
}

function TableView({
  rows,
  headerOverrides,
}: {
  rows: Record<string, unknown>[];
  headerOverrides?: Record<string, string>;
}) {
  const columns = useMemo<ColumnDef<Record<string, unknown>>[]>(() => {
    const keys = rows[0] ? Object.keys(rows[0]) : [];
    return keys.map((key) => ({
      accessorKey: key,
      header: formatTableHeader(key, headerOverrides?.[key]),
      cell: (info) => String(info.getValue() ?? "—"),
    }));
  }, [rows, headerOverrides]);

  const table = useReactTable({
    data: rows,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  if (!rows.length) {
    return <p className="text-sm text-[var(--muted)]">No rows to display.</p>;
  }

  return (
    <div className="h-full overflow-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          {table.getHeaderGroups().map((hg) => (
            <tr key={hg.id} className="border-b border-[var(--border)] text-[var(--muted)]">
              {hg.headers.map((header) => (
                <th key={header.id} className="px-2 py-1 font-medium">
                  {flexRender(header.column.columnDef.header, header.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id} className="border-b border-[var(--border)] text-[var(--muted-strong)]">
              {row.getVisibleCells().map((cell) => (
                <td key={cell.id} className="px-2 py-1">
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function WidgetRenderer({ widget }: { widget: DashboardWidget }) {
  const data = widget.cached_data || {};
  const displayConfig = (widget.display_config || {}) as Record<string, unknown>;
  if (data.error) {
    return <p className="text-sm text-[var(--amber)]">{data.error}</p>;
  }

  if (
    widget.visualization === "kpi" ||
    widget.widget_type === "kpi" ||
    data.kind === "kpi"
  ) {
    const kpiTitle =
      (typeof displayConfig.display_name === "string" && displayConfig.display_name) ||
      (typeof data.measure_display_name === "string" && data.measure_display_name) ||
      (typeof data.measure === "string"
        ? formatMetricName({
            columnName: data.measure,
            aggregation: String(displayConfig.aggregation || ""),
          })
        : null) ||
      formatColumnName(widget.title);
    return (
      <div className="flex h-full flex-col justify-center">
        <p className="kpi-value tracking-tight" title={kpiTitle}>
          {formatNumber(data.value)}
        </p>
      </div>
    );
  }

  if (widget.visualization === "table" || widget.widget_type === "table") {
    const headerOverrides =
      (displayConfig.column_labels as Record<string, string> | undefined) ||
      (data.column_display_names as Record<string, string> | undefined);
    return <TableView rows={data.rows || []} headerOverrides={headerOverrides} />;
  }

  if (
    widget.visualization === "text" ||
    widget.widget_type === "insight" ||
    widget.widget_type === "alert"
  ) {
    const severity =
      data.severity ||
      String(widget.display_config?.severity || "medium");
    return (
      <div className="flex h-full flex-col justify-center gap-2">
        {widget.widget_type === "alert" ? (
          <span
            className={`w-fit px-2 py-0.5 text-[10px] uppercase tracking-[0.14em] ${
              severity === "high"
                ? "bg-[var(--amber)]/15 text-[var(--amber)]"
                : "bg-[var(--signal-soft)] text-[var(--signal-fg)]"
            }`}
          >
            {severity} severity
          </span>
        ) : null}
        <p className="text-sm leading-relaxed text-[var(--muted-strong)]">
          {data.explanation || widget.description || "Insight"}
        </p>
      </div>
    );
  }

  const seriesName =
    (typeof displayConfig.measure_label === "string" && displayConfig.measure_label) ||
    (typeof data.measure_display_name === "string" && data.measure_display_name) ||
    undefined;

  return (
    <ChartView
      visualization={widget.visualization}
      labels={data.labels || []}
      series={data.series || []}
      seriesName={seriesName}
    />
  );
}
