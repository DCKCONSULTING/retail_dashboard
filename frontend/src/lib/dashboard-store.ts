"use client";

import { create } from "zustand";
import {
  apiRequest,
  type ActiveDashboardFilter,
  type DashboardAIResponse,
  type DashboardFilter,
  type DashboardPayload,
  type DashboardWidget,
} from "@/lib/api";

type ConversationMessage = {
  role: string;
  content: string;
  actions?: Array<{ name: string; ok?: boolean }>;
};

type DashboardState = {
  dashboard: DashboardPayload | null;
  widgets: DashboardWidget[];
  filters: DashboardFilter[];
  filterDefinitions: DashboardFilter[];
  activeFilters: ActiveDashboardFilter[];
  sections: Array<{ id: string; widget_count: number }>;
  suggestions: string[];
  stats: { dataset_count: number; metric_count: number; widget_count: number };
  conversationId: number | null;
  messages: ConversationMessage[];
  loading: boolean;
  generating: boolean;
  filtering: boolean;
  commanding: boolean;
  error: string | null;
  lastExplanation: string | null;
  copilotOpen: boolean;
  setCopilotOpen: (open: boolean) => void;
  load: (token: string | null) => Promise<void>;
  regenerate: (token: string | null) => Promise<void>;
  applyFilters: (
    token: string | null,
    filters: ActiveDashboardFilter[],
  ) => Promise<void>;
  clearFilters: (token: string | null) => Promise<void>;
  sendCommand: (token: string | null, message: string) => Promise<void>;
  persistLayout: (
    token: string | null,
    layouts: Array<{ id: number; x: number; y: number; w: number; h: number }>,
  ) => Promise<void>;
  removeWidget: (token: string | null, widgetId: number) => Promise<void>;
  refreshWidget: (token: string | null, widgetId: number) => Promise<void>;
  changeVisualization: (
    token: string | null,
    widgetId: number,
    visualization: string,
  ) => Promise<void>;
  setWidgets: (widgets: DashboardWidget[]) => void;
};

function applyPayload(
  set: (partial: Partial<DashboardState>) => void,
  get: () => DashboardState,
  data: DashboardPayload,
) {
  const defs = data.filter_definitions || data.filters || [];
  const incomingSuggestions = data.suggestions || [];
  const previousSuggestions = get().suggestions || [];
  set({
    dashboard: data,
    widgets: data.widgets || [],
    filters: data.filters || defs.filter((f) => f.primary),
    filterDefinitions: defs,
    activeFilters: data.active_filters || [],
    sections: data.sections || [],
    // Never wipe suggestion chips just because a payload omitted them.
    suggestions:
      incomingSuggestions.length > 0
        ? Array.from(new Set([...incomingSuggestions, ...previousSuggestions]))
        : previousSuggestions,
    stats: data.stats || {
      dataset_count: 0,
      metric_count: 0,
      widget_count: data.widgets?.length || 0,
    },
  });
}

export const useDashboardStore = create<DashboardState>((set, get) => ({
  dashboard: null,
  widgets: [],
  filters: [],
  filterDefinitions: [],
  activeFilters: [],
  sections: [],
  suggestions: [],
  stats: { dataset_count: 0, metric_count: 0, widget_count: 0 },
  conversationId: null,
  messages: [],
  loading: false,
  generating: false,
  filtering: false,
  commanding: false,
  error: null,
  lastExplanation: null,
  copilotOpen: false,

  setCopilotOpen: (open) => set({ copilotOpen: open }),
  setWidgets: (widgets) => set({ widgets }),

  load: async (token) => {
    set({ loading: true, error: null });
    const result = await apiRequest<DashboardPayload>("/analytics/dashboard/", {
      token,
    });
    if (!result.ok) {
      set({ loading: false, error: result.error });
      return;
    }
    set({ loading: false });
    applyPayload(set, get, result.data);
  },

  regenerate: async (token) => {
    set({ generating: true, error: null });
    const result = await apiRequest<DashboardPayload>(
      "/analytics/dashboard/generate/",
      {
        method: "POST",
        token,
        body: JSON.stringify({ force: true }),
      },
    );
    set({ generating: false });
    if (!result.ok) {
      set({ error: result.error });
      return;
    }
    applyPayload(set, get, result.data);
  },

  applyFilters: async (token, filters) => {
    set({ filtering: true, error: null });
    const result = await apiRequest<DashboardPayload>(
      "/analytics/dashboard/filters/apply/",
      {
        method: "POST",
        token,
        body: JSON.stringify({ filters }),
      },
    );
    set({ filtering: false });
    if (!result.ok) {
      set({ error: result.error });
      return;
    }
    applyPayload(set, get, result.data);
  },

  clearFilters: async (token) => {
    set({ filtering: true, error: null });
    const result = await apiRequest<DashboardPayload>(
      "/analytics/dashboard/filters/apply/",
      {
        method: "POST",
        token,
        body: JSON.stringify({ clear: true, filters: [] }),
      },
    );
    set({ filtering: false });
    if (!result.ok) {
      set({ error: result.error });
      return;
    }
    applyPayload(set, get, result.data);
  },

  sendCommand: async (token, message) => {
    set({ commanding: true, error: null });
    const previousSuggestions = get().suggestions || [];
    const result = await apiRequest<DashboardAIResponse>(
      "/analytics/dashboard/ai/command/",
      {
        method: "POST",
        token,
        body: JSON.stringify({
          message,
          dashboard_id: get().dashboard?.id,
          conversation_id: get().conversationId,
        }),
      },
    );
    if (!result.ok) {
      set({ commanding: false, error: result.error });
      return;
    }
    applyPayload(set, get, result.data.dashboard);
    const incoming = result.data.suggestions || [];
    // Keep existing suggestion chips after a command — never clear the list.
    const suggestions =
      incoming.length > 0
        ? Array.from(new Set([...previousSuggestions, ...incoming]))
        : previousSuggestions;
    set({
      commanding: false,
      conversationId: result.data.conversation_id,
      messages: result.data.messages || [],
      suggestions,
      lastExplanation: result.data.explanation,
    });
  },

  persistLayout: async (token, layouts) => {
    const result = await apiRequest<{ widgets: DashboardWidget[] }>(
      "/analytics/dashboard/layout/",
      {
        method: "POST",
        token,
        body: JSON.stringify({ widgets: layouts }),
      },
    );
    if (result.ok) {
      const byId = new Map(result.data.widgets.map((w) => [w.id, w]));
      set({
        widgets: get().widgets.map((w) => byId.get(w.id) || w),
      });
    }
  },

  removeWidget: async (token, widgetId) => {
    const result = await apiRequest(`/analytics/dashboard/widgets/${widgetId}/`, {
      method: "DELETE",
      token,
    });
    if (result.ok) {
      set({ widgets: get().widgets.filter((w) => w.id !== widgetId) });
    }
  },

  refreshWidget: async (token, widgetId) => {
    const result = await apiRequest<DashboardWidget>(
      `/analytics/dashboard/widgets/${widgetId}/refresh/`,
      { method: "POST", token },
    );
    if (result.ok) {
      set({
        widgets: get().widgets.map((w) =>
          w.id === widgetId ? result.data : w,
        ),
      });
    }
  },

  changeVisualization: async (token, widgetId, visualization) => {
    const result = await apiRequest<DashboardWidget>(
      `/analytics/dashboard/widgets/${widgetId}/`,
      {
        method: "PATCH",
        token,
        body: JSON.stringify({ visualization }),
      },
    );
    if (result.ok) {
      set({
        widgets: get().widgets.map((w) =>
          w.id === widgetId ? result.data : w,
        ),
      });
    }
  },
}));
