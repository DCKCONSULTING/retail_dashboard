"use client";

import { useEffect } from "react";
import { useTemplateStore } from "@/lib/template-store";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const hydrateTemplate = useTemplateStore((s) => s.hydrate);

  useEffect(() => {
    hydrateTemplate();
  }, [hydrateTemplate]);

  return children;
}
