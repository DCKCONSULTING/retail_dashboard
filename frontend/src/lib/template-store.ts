"use client";

import { create } from "zustand";
import { apiRequest } from "@/lib/api";
import {
  applyTemplateToDocument,
  DEFAULT_TEMPLATE_ID,
  getTemplate,
  isTemplateId,
  type TemplateId,
} from "@/lib/dashboard-templates";

const TEMPLATE_KEY = "dck-dashboard-template";

type TemplateState = {
  templateId: TemplateId;
  previewId: TemplateId | null;
  galleryOpen: boolean;
  hydrated: boolean;
  saving: boolean;
  hydrate: (preferred?: string | null) => void;
  setGalleryOpen: (open: boolean) => void;
  previewTemplate: (id: TemplateId | null) => void;
  applyTemplate: (
    token: string | null,
    id: TemplateId,
    options?: { persist?: boolean },
  ) => Promise<Record<string, unknown> | null>;
};

function readLocal(): TemplateId {
  try {
    const stored = localStorage.getItem(TEMPLATE_KEY);
    if (isTemplateId(stored)) return stored;
  } catch {
    // ignore
  }
  return DEFAULT_TEMPLATE_ID;
}

function writeLocal(id: TemplateId) {
  try {
    localStorage.setItem(TEMPLATE_KEY, id);
  } catch {
    // ignore
  }
}

export const useTemplateStore = create<TemplateState>((set, get) => ({
  templateId: DEFAULT_TEMPLATE_ID,
  previewId: null,
  galleryOpen: false,
  hydrated: false,
  saving: false,

  hydrate: (preferred) => {
    const id = isTemplateId(preferred) ? preferred : readLocal();
    applyTemplateToDocument(getTemplate(id));
    writeLocal(id);
    set({ templateId: id, hydrated: true, previewId: null });
  },

  setGalleryOpen: (open) =>
    set({ galleryOpen: open, previewId: open ? get().previewId : null }),

  previewTemplate: (id) => {
    if (!id) {
      applyTemplateToDocument(getTemplate(get().templateId));
      set({ previewId: null });
      return;
    }
    applyTemplateToDocument(getTemplate(id));
    set({ previewId: id });
  },

  applyTemplate: async (token, id, options) => {
    const persist = options?.persist !== false;
    applyTemplateToDocument(getTemplate(id));
    writeLocal(id);
    set({ templateId: id, previewId: null, galleryOpen: false });

    if (!persist || !token) {
      return null;
    }

    set({ saving: true });
    const result = await apiRequest<{
      ok?: boolean;
      template_id?: string;
      dashboard?: {
        widgets?: unknown[];
        configuration?: Record<string, unknown>;
      };
    }>("/analytics/dashboard/appearance/", {
      method: "PATCH",
      token,
      body: JSON.stringify({ template_id: id }),
    });
    set({ saving: false });
    return result.ok ? result.data : null;
  },
}));
