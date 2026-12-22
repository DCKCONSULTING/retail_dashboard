const ABBREVIATIONS: Record<string, string> = {
  ID: "ID",
  SKU: "SKU",
  UUID: "UUID",
  GUID: "GUID",
  QTY: "Quantity",
  AVG: "Average",
  MIN: "Minimum",
  MAX: "Maximum",
  NET: "Net",
  GROSS: "Gross",
  PCT: "Percentage",
  PCTG: "Percentage",
  YOY: "Year over Year",
  MOM: "Month over Month",
  YTD: "Year to Date",
  MTD: "Month to Date",
  MYR: "MYR",
  USD: "USD",
  EUR: "EUR",
  GBP: "GBP",
  SGD: "SGD",
  AED: "AED",
  JPY: "JPY",
  CNY: "CNY",
  AUD: "AUD",
  CAD: "CAD",
  KG: "kg",
  KM: "km",
  CM: "cm",
  MM: "mm",
  LB: "lb",
  OZ: "oz",
  PCS: "pcs",
};

const CURRENCY_CODES = new Set([
  "MYR",
  "USD",
  "EUR",
  "GBP",
  "SGD",
  "AED",
  "JPY",
  "CNY",
  "AUD",
  "CAD",
]);
const UNIT_CODES = new Set(["KG", "KM", "CM", "MM", "LB", "OZ", "PCS"]);

const AGGREGATION_LABELS: Record<string, string> = {
  sum: "Total",
  avg: "Average",
  average: "Average",
  min: "Minimum",
  max: "Maximum",
  count: "Count",
  count_distinct: "Unique",
  countdistinct: "Unique",
};

function tokenize(raw: string): string[] {
  let text = (raw || "").trim();
  if (!text) return [];
  text = text.replace(/(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])/g, " ");
  text = text.replace(/[_\-\s]+/g, " ").replace(/\s+/g, " ").trim();
  return text.split(" ").filter(Boolean);
}

function titleToken(token: string): string {
  const upper = token.toUpperCase();
  if (ABBREVIATIONS[upper]) return ABBREVIATIONS[upper];
  if (token === token.toUpperCase() && token.length >= 2 && token.length <= 4) {
    return token;
  }
  if (/^\d+$/.test(token)) return token;
  return token.charAt(0).toUpperCase() + token.slice(1).toLowerCase();
}

function extractUnit(tokens: string[]): { core: string[]; unit: string | null } {
  if (!tokens.length) return { core: tokens, unit: null };
  const last = tokens[tokens.length - 1].toUpperCase();
  if (CURRENCY_CODES.has(last) || UNIT_CODES.has(last)) {
    const display =
      ABBREVIATIONS[last] ||
      (CURRENCY_CODES.has(last) ? last : last.toLowerCase());
    return { core: tokens.slice(0, -1), unit: display };
  }
  return { core: tokens, unit: null };
}

/** True when the string still looks like a technical identifier. */
export function looksTechnical(name: string): boolean {
  const text = (name || "").trim();
  if (!text) return false;
  if (/[_\-]/.test(text)) return true;
  if (/[a-z][A-Z]/.test(text)) return true;
  if (/^[A-Z0-9]+(_[A-Z0-9]+)+$/.test(text)) return true;
  return false;
}

export function formatColumnName(
  name: string,
  options?: { override?: string | null; includeUnitParens?: boolean },
): string {
  if (options?.override?.trim()) return options.override.trim();
  // Already humanized labels (spaces / parentheses) should pass through.
  if (!looksTechnical(name) && /\s/.test(name || "")) {
    return (name || "").trim();
  }
  const includeUnitParens = options?.includeUnitParens !== false;
  const tokens = tokenize(name);
  if (!tokens.length) return name || "";
  const { core, unit } = extractUnit(tokens);
  if (unit && core.length) {
    const label = core.map(titleToken).join(" ").replace(/\s+/g, " ").trim();
    return includeUnitParens ? `${label} (${unit})` : `${label} ${unit}`.trim();
  }
  return tokens.map(titleToken).join(" ").replace(/\s+/g, " ").trim();
}

export function formatDatasetName(name: string, override?: string | null): string {
  if (override?.trim()) return override.trim();
  const cleaned = (name || "")
    .replace(/\.(csv|xlsx|xls|json)$/i, "")
    .replace(/\s*\/\s*csv/i, "")
    .replace(/\s*\/\s*xlsx/i, "");
  return formatColumnName(cleaned, { includeUnitParens: false });
}

export function formatAggregationName(aggregation: string): string {
  const key = (aggregation || "").trim().toLowerCase().replace(/\s+/g, "_");
  return AGGREGATION_LABELS[key] || key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

const AGG_EXPR_RE =
  /^\s*(SUM|AVG|AVERAGE|MIN|MAX|COUNT|COUNT_DISTINCT|COUNTDISTINCT)\s*\(\s*([^)]+)\s*\)\s*$/i;

export function parseAggregationExpression(
  expression: string,
): { aggregation: string | null; columnName: string } {
  const text = (expression || "").trim();
  const match = AGG_EXPR_RE.exec(text);
  if (!match) return { aggregation: null, columnName: text };
  let aggregation = match[1].toLowerCase().replace(/\s+/g, "_");
  if (aggregation === "average") aggregation = "avg";
  if (aggregation === "countdistinct") aggregation = "count_distinct";
  return { aggregation, columnName: match[2].trim() };
}

export function formatMetricName(args: {
  columnName: string;
  aggregation?: string | null;
  override?: string | null;
  metricName?: string | null;
}): string {
  if (args.override?.trim()) return args.override.trim();
  if (
    args.metricName?.trim() &&
    !/[_]|avg of|sum of|count of/i.test(args.metricName)
  ) {
    return formatColumnName(args.metricName);
  }
  let columnName = args.columnName;
  let aggregation = args.aggregation || null;
  const parsed = parseAggregationExpression(columnName);
  if (parsed.aggregation) {
    aggregation = aggregation || parsed.aggregation;
    columnName = parsed.columnName;
  }
  const col = formatColumnName(columnName);
  const agg = (aggregation || "").toLowerCase().replace(/\s+/g, "_");
  if (!agg) return col;
  if (agg === "count_distinct" || agg === "countdistinct") {
    let base = col;
    if (base.toUpperCase().endsWith(" ID")) base = base.slice(0, -3).trim();
    if (!base.toLowerCase().endsWith("s")) base = `${base}s`;
    return `Unique ${base}`;
  }
  if (agg === "count") {
    if (col.toUpperCase().endsWith(" ID")) {
      return `${col.slice(0, -3).trim()} Count`;
    }
    return `${col} Count`;
  }
  if (agg === "min") {
    return /date|time/i.test(columnName) ? `Earliest ${col}` : `Minimum ${col}`;
  }
  if (agg === "max") {
    return /date|time/i.test(columnName) ? `Latest ${col}` : `Maximum ${col}`;
  }
  if (agg === "sum") return `Total ${col}`;
  if (agg === "avg" || agg === "average") return `Average ${col}`;
  return `${formatAggregationName(agg)} ${col}`;
}

export function formatFilterLabel(
  columnName: string,
  options?: { datasetName?: string; override?: string; includeDataset?: boolean },
): string {
  const col = formatColumnName(columnName, { override: options?.override });
  if (options?.includeDataset && options.datasetName) {
    return `${formatDatasetName(options.datasetName)} · ${col}`;
  }
  return col;
}

export function formatTableHeader(name: string, override?: string | null): string {
  return formatColumnName(name, { override });
}

export function formatChartLabel(name: string, override?: string | null): string {
  return formatColumnName(name, { override });
}

export function formatWidgetTitle(args: {
  columnName?: string;
  aggregation?: string;
  dimension?: string;
  datasetName?: string;
  kind?: string;
  override?: string;
}): string {
  if (args.override?.trim()) return args.override.trim();
  const measure = args.columnName
    ? formatMetricName({
        columnName: args.columnName,
        aggregation: args.aggregation,
      })
    : "";
  const dim = args.dimension ? formatColumnName(args.dimension) : "";
  const ds = args.datasetName ? formatDatasetName(args.datasetName) : "";
  const kind = (args.kind || "").toLowerCase();
  if ((kind === "trend" || kind === "over_time") && measure) return `${measure} over time`;
  if ((kind === "breakdown" || kind === "by") && measure && dim) {
    return `${measure} by ${dim}`;
  }
  if (kind === "ranking" && dim) return `Top ${dim}`;
  if (kind === "count_by" && dim) return `Records by ${dim}`;
  if (kind === "table" && ds) return `${ds} detail`;
  return measure || ds || "Untitled";
}
