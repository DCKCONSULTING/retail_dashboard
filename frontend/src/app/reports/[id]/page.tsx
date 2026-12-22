import { Suspense } from "react";
import { ReportDetailClient } from "./ReportDetailClient";

export const instant = false;

export default function ReportDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[var(--background)] text-[var(--foreground)]">
          <p className="animate-pulse text-sm uppercase tracking-[0.3em]">
            Loading report…
          </p>
        </div>
      }
    >
      <ReportDetailClient />
    </Suspense>
  );
}
