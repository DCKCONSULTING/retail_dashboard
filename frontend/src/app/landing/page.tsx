"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { AuthGate } from "@/components/AuthGate";

export default function LandingRedirectPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/dashboard");
  }, [router]);

  return (
    <AuthGate mode="protected">
      <div className="flex min-h-screen items-center justify-center bg-[var(--background)] text-[var(--foreground)]">
        <p className="animate-pulse text-sm uppercase tracking-[0.3em]">
          Opening dashboard…
        </p>
      </div>
    </AuthGate>
  );
}
