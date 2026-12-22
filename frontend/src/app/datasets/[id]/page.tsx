import { Suspense } from "react";
import { DatasetDetailClient } from "./DatasetDetailClient";

export const instant = false;

export default function DatasetDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[var(--background)] text-[var(--foreground)]">
          <p className="animate-pulse text-sm uppercase tracking-[0.3em]">
            Loading dataset…
          </p>
        </div>
      }
    >
      <DatasetDetailClient />
    </Suspense>
  );
}
