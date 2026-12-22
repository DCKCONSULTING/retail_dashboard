export type TemplateId =
  | "enterprise_professional"
  | "retail_intelligence"
  | "executive_dark"
  | "minimal_analytics"
  | "modern_gradient";

export type ColorTokens = {
  background: string;
  foreground: string;
  muted: string;
  mutedStrong: string;
  panel: string;
  panelElevated: string;
  sidebar: string;
  sidebarText: string;
  border: string;
  borderStrong: string;
  signal: string;
  signalSoft: string;
  signalFg: string;
  amber: string;
  header: string;
  overlay: string;
  chartLabel: string;
  chartText: string;
  chartSeries: string;
  chartGrid: string;
  chartTooltipBg: string;
  chartTooltipBorder: string;
  danger: string;
  shadow: string;
  placeholder: string;
  accent2: string;
  accent3: string;
  accent4: string;
  kpiValue: string;
};

export type DashboardTemplate = {
  id: TemplateId;
  name: string;
  description: string;
  tags: string[];
  appearance: "light" | "dark";
  preview: {
    swatches: string[];
    surface: string;
    accent: string;
  };
  colors: ColorTokens;
  typography: {
    displayTracking: string;
    bodyTracking: string;
    headingWeight: string;
    kpiSize: string;
    labelTransform: string;
  };
  spacing: {
    pagePad: string;
    sectionGap: string;
    cardPad: string;
    gridGap: string;
    kpiMinHeight: string;
  };
  borders: {
    radius: string;
    radiusSm: string;
    width: string;
  };
  shadows: {
    card: string;
    elevated: string;
  };
  sidebar: {
    width: string;
    style: "solid" | "soft" | "glass" | "minimal" | "gradient";
  };
  header: {
    style: "solid" | "blur" | "minimal" | "accent-bar";
    height: string;
  };
  card: {
    style: "bordered" | "elevated" | "soft" | "outline" | "glass";
    kpiStyle: "compact" | "rounded" | "hero" | "minimal" | "gradient";
  };
  chart: {
    palette: string[];
    smooth: boolean;
    barRadius: number;
  };
  table: {
    density: "compact" | "comfortable";
    striped: boolean;
  };
  filter: {
    fabStyle: "pill" | "square" | "round" | "minimal";
  };
  layout: {
    kpiColumns: string;
    canvasMargin: number;
    cellHeight: number;
  };
};

const ENTERPRISE: DashboardTemplate = {
  id: "enterprise_professional",
  name: "Enterprise Professional",
  description:
    "Clean corporate SaaS surfaces with navy accents, structured grids, and compact KPI cards.",
  tags: ["Finance", "Operations", "Corporate BI"],
  appearance: "light",
  preview: {
    swatches: ["#ffffff", "#e8eef5", "#1e3a5f", "#2563eb", "#0f172a"],
    surface: "#f4f7fb",
    accent: "#2563eb",
  },
  colors: {
    background: "#f4f7fb",
    foreground: "#0f172a",
    muted: "#334155",
    mutedStrong: "#1e293b",
    panel: "#ffffff",
    panelElevated: "#ffffff",
    sidebar: "#12253f",
    sidebarText: "#e2e8f0",
    border: "rgba(15, 23, 42, 0.12)",
    borderStrong: "rgba(15, 23, 42, 0.2)",
    signal: "#2563eb",
    signalSoft: "rgba(37, 99, 235, 0.12)",
    signalFg: "#1e3a8a",
    amber: "#b45309",
    header: "rgba(255,255,255,0.96)",
    overlay: "rgba(15, 23, 42, 0.35)",
    chartLabel: "#475569",
    chartText: "#0f172a",
    chartSeries: "#2563eb",
    chartGrid: "rgba(15, 23, 42, 0.08)",
    chartTooltipBg: "#ffffff",
    chartTooltipBorder: "rgba(15, 23, 42, 0.12)",
    danger: "#b45309",
    shadow: "0 8px 24px rgba(15, 23, 42, 0.06)",
    placeholder: "#64748b",
    accent2: "#1e3a8a",
    accent3: "#0ea5e9",
    accent4: "#64748b",
    kpiValue: "#1e3a8a",
  },
  typography: {
    displayTracking: "-0.02em",
    bodyTracking: "0",
    headingWeight: "700",
    kpiSize: "1.85rem",
    labelTransform: "uppercase",
  },
  spacing: {
    pagePad: "1rem",
    sectionGap: "1.25rem",
    cardPad: "0.85rem",
    gridGap: "0.75rem",
    kpiMinHeight: "132px",
  },
  borders: { radius: "6px", radiusSm: "4px", width: "1px" },
  shadows: {
    card: "0 1px 2px rgba(15,23,42,0.05), 0 4px 12px rgba(15,23,42,0.04)",
    elevated: "0 12px 32px rgba(15,23,42,0.1)",
  },
  sidebar: { width: "248px", style: "solid" },
  header: { style: "solid", height: "64px" },
  card: { style: "bordered", kpiStyle: "compact" },
  chart: {
    palette: ["#2563eb", "#1e3a8a", "#0ea5e9", "#64748b", "#93c5fd"],
    smooth: false,
    barRadius: 2,
  },
  table: { density: "compact", striped: true },
  filter: { fabStyle: "square" },
  layout: { kpiColumns: "repeat(4, minmax(0, 1fr))", canvasMargin: 10, cellHeight: 78 },
};

const RETAIL: DashboardTemplate = {
  id: "retail_intelligence",
  name: "Retail Intelligence",
  description:
    "Rich burgundy and blush surfaces with rounded KPIs and dense multi-column analytics.",
  tags: ["Retail", "E-commerce", "Sales"],
  appearance: "light",
  preview: {
    swatches: ["#fff7f8", "#f8e7eb", "#7f1d3a", "#be123c", "#fb7185"],
    surface: "#fff7f8",
    accent: "#be123c",
  },
  colors: {
    background: "#fff5f7",
    foreground: "#1c0a10",
    muted: "#4c1d2a",
    mutedStrong: "#3f0d1c",
    panel: "#ffffff",
    panelElevated: "#fff1f4",
    sidebar: "#4c0519",
    sidebarText: "#ffe4e9",
    border: "rgba(127, 29, 58, 0.14)",
    borderStrong: "rgba(127, 29, 58, 0.22)",
    signal: "#be123c",
    signalSoft: "rgba(190, 18, 60, 0.12)",
    signalFg: "#9f1239",
    amber: "#c2410c",
    header: "rgba(255,247,248,0.96)",
    overlay: "rgba(76, 5, 25, 0.4)",
    chartLabel: "#6b2135",
    chartText: "#1c0a10",
    chartSeries: "#be123c",
    chartGrid: "rgba(127, 29, 58, 0.1)",
    chartTooltipBg: "#ffffff",
    chartTooltipBorder: "rgba(127, 29, 58, 0.16)",
    danger: "#c2410c",
    shadow: "0 14px 36px rgba(127, 29, 58, 0.1)",
    placeholder: "#9f1239",
    accent2: "#fb7185",
    accent3: "#e11d48",
    accent4: "#fda4af",
    kpiValue: "#9f1239",
  },
  typography: {
    displayTracking: "-0.01em",
    bodyTracking: "0.01em",
    headingWeight: "700",
    kpiSize: "1.75rem",
    labelTransform: "uppercase",
  },
  spacing: {
    pagePad: "0.85rem",
    sectionGap: "1rem",
    cardPad: "1rem",
    gridGap: "0.65rem",
    kpiMinHeight: "120px",
  },
  borders: { radius: "18px", radiusSm: "12px", width: "1px" },
  shadows: {
    card: "0 10px 28px rgba(127,29,58,0.08)",
    elevated: "0 18px 40px rgba(127,29,58,0.14)",
  },
  sidebar: { width: "260px", style: "soft" },
  header: { style: "blur", height: "68px" },
  card: { style: "elevated", kpiStyle: "rounded" },
  chart: {
    palette: ["#be123c", "#e11d48", "#fb7185", "#9f1239", "#fda4af"],
    smooth: true,
    barRadius: 8,
  },
  table: { density: "comfortable", striped: false },
  filter: { fabStyle: "pill" },
  layout: { kpiColumns: "repeat(5, minmax(0, 1fr))", canvasMargin: 8, cellHeight: 76 },
};

const EXECUTIVE: DashboardTemplate = {
  id: "executive_dark",
  name: "Executive Dark",
  description:
    "Premium near-black interface with emerald accents, large KPI values, and elegant charts.",
  tags: ["Executive", "Finance", "Monitoring"],
  appearance: "dark",
  preview: {
    swatches: ["#070b10", "#111827", "#10b981", "#22d3ee", "#e2e8f0"],
    surface: "#0b1220",
    accent: "#10b981",
  },
  colors: {
    background: "#070b10",
    foreground: "#f1f5f9",
    muted: "#94a3b8",
    mutedStrong: "#cbd5e1",
    panel: "#0f172a",
    panelElevated: "#111827",
    sidebar: "#05080d",
    sidebarText: "#e2e8f0",
    border: "rgba(148, 163, 184, 0.16)",
    borderStrong: "rgba(148, 163, 184, 0.28)",
    signal: "#10b981",
    signalSoft: "rgba(16, 185, 129, 0.14)",
    signalFg: "#6ee7b7",
    amber: "#fbbf24",
    header: "rgba(7, 11, 16, 0.92)",
    overlay: "rgba(0, 0, 0, 0.55)",
    chartLabel: "#94a3b8",
    chartText: "#e2e8f0",
    chartSeries: "#10b981",
    chartGrid: "rgba(148, 163, 184, 0.12)",
    chartTooltipBg: "#111827",
    chartTooltipBorder: "rgba(148, 163, 184, 0.2)",
    danger: "#fbbf24",
    shadow: "0 18px 48px rgba(0,0,0,0.45)",
    placeholder: "#64748b",
    accent2: "#22d3ee",
    accent3: "#34d399",
    accent4: "#67e8f9",
    kpiValue: "#6ee7b7",
  },
  typography: {
    displayTracking: "-0.03em",
    bodyTracking: "0",
    headingWeight: "600",
    kpiSize: "2.35rem",
    labelTransform: "uppercase",
  },
  spacing: {
    pagePad: "1.15rem",
    sectionGap: "1.5rem",
    cardPad: "1.1rem",
    gridGap: "1rem",
    kpiMinHeight: "160px",
  },
  borders: { radius: "10px", radiusSm: "8px", width: "1px" },
  shadows: {
    card: "0 0 0 1px rgba(148,163,184,0.08), 0 16px 40px rgba(0,0,0,0.35)",
    elevated: "0 24px 60px rgba(0,0,0,0.5)",
  },
  sidebar: { width: "252px", style: "glass" },
  header: { style: "accent-bar", height: "72px" },
  card: { style: "glass", kpiStyle: "hero" },
  chart: {
    palette: ["#10b981", "#22d3ee", "#34d399", "#67e8f9", "#a7f3d0"],
    smooth: true,
    barRadius: 4,
  },
  table: { density: "comfortable", striped: false },
  filter: { fabStyle: "round" },
  layout: { kpiColumns: "repeat(3, minmax(0, 1fr))", canvasMargin: 12, cellHeight: 88 },
};

const MINIMAL: DashboardTemplate = {
  id: "minimal_analytics",
  name: "Minimal Analytics",
  description:
    "Off-white graphite interface with thin dividers, restrained accents, and maximum readability.",
  tags: ["Analysts", "Reporting", "Data-heavy"],
  appearance: "light",
  preview: {
    swatches: ["#fafafa", "#f0f0f0", "#171717", "#404040", "#525252"],
    surface: "#fafafa",
    accent: "#171717",
  },
  colors: {
    background: "#f7f7f5",
    foreground: "#171717",
    muted: "#404040",
    mutedStrong: "#262626",
    panel: "#ffffff",
    panelElevated: "#fafafa",
    sidebar: "#f0efec",
    sidebarText: "#171717",
    border: "rgba(23, 23, 23, 0.12)",
    borderStrong: "rgba(23, 23, 23, 0.22)",
    signal: "#171717",
    signalSoft: "rgba(23, 23, 23, 0.06)",
    signalFg: "#171717",
    amber: "#854d0e",
    header: "rgba(247, 247, 245, 0.96)",
    overlay: "rgba(23, 23, 23, 0.3)",
    chartLabel: "#525252",
    chartText: "#171717",
    chartSeries: "#404040",
    chartGrid: "rgba(23, 23, 23, 0.08)",
    chartTooltipBg: "#ffffff",
    chartTooltipBorder: "rgba(23, 23, 23, 0.14)",
    danger: "#854d0e",
    shadow: "none",
    placeholder: "#737373",
    accent2: "#525252",
    accent3: "#737373",
    accent4: "#a3a3a3",
    kpiValue: "#171717",
  },
  typography: {
    displayTracking: "-0.04em",
    bodyTracking: "0",
    headingWeight: "600",
    kpiSize: "1.65rem",
    labelTransform: "none",
  },
  spacing: {
    pagePad: "0.75rem",
    sectionGap: "0.85rem",
    cardPad: "0.7rem",
    gridGap: "0.5rem",
    kpiMinHeight: "110px",
  },
  borders: { radius: "0px", radiusSm: "0px", width: "1px" },
  shadows: { card: "none", elevated: "none" },
  sidebar: { width: "220px", style: "minimal" },
  header: { style: "minimal", height: "56px" },
  card: { style: "outline", kpiStyle: "minimal" },
  chart: {
    palette: ["#171717", "#404040", "#737373", "#a3a3a3", "#d4d4d4"],
    smooth: false,
    barRadius: 0,
  },
  table: { density: "compact", striped: false },
  filter: { fabStyle: "minimal" },
  layout: { kpiColumns: "repeat(4, minmax(0, 1fr))", canvasMargin: 6, cellHeight: 72 },
};

const GRADIENT: DashboardTemplate = {
  id: "modern_gradient",
  name: "Modern Gradient",
  description:
    "Indigo-violet contemporary SaaS look with soft surfaces and distinctive chart palettes.",
  tags: ["Startups", "Technology", "Modern BI"],
  appearance: "light",
  preview: {
    swatches: ["#eef2ff", "#c7d2fe", "#4f46e5", "#7c3aed", "#2563eb"],
    surface: "#eef2ff",
    accent: "#6366f1",
  },
  colors: {
    background: "linear-gradient(160deg, #eef2ff 0%, #f5f3ff 45%, #eff6ff 100%)",
    foreground: "#1e1b4b",
    muted: "#4338ca",
    mutedStrong: "#312e81",
    panel: "rgba(255,255,255,0.82)",
    panelElevated: "rgba(255,255,255,0.94)",
    sidebar: "linear-gradient(180deg, #312e81 0%, #1e1b4b 100%)",
    sidebarText: "#e0e7ff",
    border: "rgba(79, 70, 229, 0.16)",
    borderStrong: "rgba(79, 70, 229, 0.28)",
    signal: "#6366f1",
    signalSoft: "rgba(99, 102, 241, 0.14)",
    signalFg: "#4338ca",
    amber: "#c2410c",
    header: "rgba(238, 242, 255, 0.8)",
    overlay: "rgba(49, 46, 129, 0.4)",
    chartLabel: "#4f46e5",
    chartText: "#1e1b4b",
    chartSeries: "#6366f1",
    chartGrid: "rgba(79, 70, 229, 0.1)",
    chartTooltipBg: "#ffffff",
    chartTooltipBorder: "rgba(79, 70, 229, 0.18)",
    danger: "#c2410c",
    shadow: "0 16px 40px rgba(79, 70, 229, 0.12)",
    placeholder: "#6366f1",
    accent2: "#7c3aed",
    accent3: "#2563eb",
    accent4: "#a78bfa",
    kpiValue: "#4f46e5",
  },
  typography: {
    displayTracking: "-0.02em",
    bodyTracking: "0",
    headingWeight: "700",
    kpiSize: "2rem",
    labelTransform: "uppercase",
  },
  spacing: {
    pagePad: "1.25rem",
    sectionGap: "1.5rem",
    cardPad: "1.15rem",
    gridGap: "1rem",
    kpiMinHeight: "148px",
  },
  borders: { radius: "20px", radiusSm: "14px", width: "1px" },
  shadows: {
    card: "0 12px 36px rgba(79,70,229,0.1)",
    elevated: "0 24px 50px rgba(79,70,229,0.18)",
  },
  sidebar: { width: "264px", style: "gradient" },
  header: { style: "blur", height: "70px" },
  card: { style: "soft", kpiStyle: "gradient" },
  chart: {
    palette: ["#6366f1", "#7c3aed", "#2563eb", "#a78bfa", "#60a5fa"],
    smooth: true,
    barRadius: 10,
  },
  table: { density: "comfortable", striped: true },
  filter: { fabStyle: "pill" },
  layout: { kpiColumns: "repeat(3, minmax(0, 1fr))", canvasMargin: 14, cellHeight: 86 },
};

export const DASHBOARD_TEMPLATES: DashboardTemplate[] = [
  ENTERPRISE,
  RETAIL,
  EXECUTIVE,
  MINIMAL,
  GRADIENT,
];

export const DEFAULT_TEMPLATE_ID: TemplateId = "enterprise_professional";

export function getTemplate(id?: string | null): DashboardTemplate {
  return (
    DASHBOARD_TEMPLATES.find((t) => t.id === id) ||
    DASHBOARD_TEMPLATES.find((t) => t.id === DEFAULT_TEMPLATE_ID)!
  );
}

export function isTemplateId(value: unknown): value is TemplateId {
  return DASHBOARD_TEMPLATES.some((t) => t.id === value);
}

/** Map template color tokens onto the shared CSS variable contract. */
export function templateToCssVars(template: DashboardTemplate): Record<string, string> {
  const c = template.colors;
  return {
    "--background": c.background,
    "--foreground": c.foreground,
    "--muted": c.muted,
    "--muted-strong": c.mutedStrong,
    "--panel": c.panel,
    "--panel-elevated": c.panelElevated,
    "--sidebar": c.sidebar,
    "--sidebar-text": c.sidebarText,
    "--border": c.border,
    "--border-strong": c.borderStrong,
    "--signal": c.signal,
    "--signal-soft": c.signalSoft,
    "--signal-fg": c.signalFg,
    "--amber": c.amber,
    "--header": c.header,
    "--overlay": c.overlay,
    "--chart-label": c.chartLabel,
    "--chart-text": c.chartText,
    "--chart-series": c.chartSeries,
    "--chart-grid": c.chartGrid,
    "--chart-tooltip-bg": c.chartTooltipBg,
    "--chart-tooltip-border": c.chartTooltipBorder,
    "--danger": c.danger,
    "--shadow": c.shadow,
    "--placeholder": c.placeholder,
    "--accent-2": c.accent2,
    "--accent-3": c.accent3,
    "--accent-4": c.accent4,
    "--kpi-value": c.kpiValue,
    "--radius": template.borders.radius,
    "--radius-sm": template.borders.radiusSm,
    "--border-width": template.borders.width,
    "--shadow-card": template.shadows.card,
    "--shadow-elevated": template.shadows.elevated,
    "--page-pad": template.spacing.pagePad,
    "--section-gap": template.spacing.sectionGap,
    "--card-pad": template.spacing.cardPad,
    "--grid-gap": template.spacing.gridGap,
    "--kpi-min-height": template.spacing.kpiMinHeight,
    "--kpi-columns": template.layout.kpiColumns,
    "--sidebar-width": template.sidebar.width,
    "--header-height": template.header.height,
    "--display-tracking": template.typography.displayTracking,
    "--body-tracking": template.typography.bodyTracking,
    "--heading-weight": template.typography.headingWeight,
    "--kpi-size": template.typography.kpiSize,
    "--label-transform": template.typography.labelTransform,
    "--chart-palette": template.chart.palette.join(","),
  };
}

export function applyTemplateToDocument(template: DashboardTemplate) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.setAttribute("data-template", template.id);
  root.setAttribute("data-theme", template.appearance);
  root.classList.toggle("dark", template.appearance === "dark");
  const vars = templateToCssVars(template);
  for (const [key, value] of Object.entries(vars)) {
    root.style.setProperty(key, value);
  }
}
