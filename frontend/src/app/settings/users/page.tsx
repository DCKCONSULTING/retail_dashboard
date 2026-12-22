"use client";

import { AppShell } from "@/components/AppShell";

export default function UsersPermissionsPage() {
  return (
    <AppShell
      title="Users & permissions"
      subtitle="Multi-user roles will plug into account-level isolation already enforced by the API."
    >
      <div className="border border-white/10 p-8 text-stone-400">
        Single-account auth is active. Team invites and permission matrices are
        reserved for a later phase.
      </div>
    </AppShell>
  );
}
