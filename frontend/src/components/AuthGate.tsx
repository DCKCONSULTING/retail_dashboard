"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/lib/auth-store";

type AuthGateProps = {
  children: React.ReactNode;
  mode: "guest" | "protected";
};

export function AuthGate({ children, mode }: AuthGateProps) {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const hydrated = useAuthStore((s) => s.hydrated);
  const hydrate = useAuthStore((s) => s.hydrate);

  useEffect(() => {
    hydrate();
  }, [hydrate]);

  useEffect(() => {
    if (!hydrated) return;
    if (mode === "guest" && user) {
      router.replace("/dashboard");
    }
    if (mode === "protected" && !user) {
      router.replace("/");
    }
  }, [hydrated, mode, router, user]);

  if (!hydrated) {
    return (
      <div className="flex min-h-screen w-full items-center justify-center bg-[var(--background)] text-[var(--foreground)]">
        <p className="animate-pulse text-sm uppercase tracking-[0.3em]">
          Calibrating signal…
        </p>
      </div>
    );
  }

  if (mode === "guest" && user) return null;
  if (mode === "protected" && !user) return null;

  return <>{children}</>;
}
