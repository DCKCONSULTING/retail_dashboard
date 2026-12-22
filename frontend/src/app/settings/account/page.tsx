"use client";

import { FormEvent, useEffect, useState } from "react";
import { KeyRound, Shield, UserRound } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiRequest, type ApiUser } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

const fieldClass =
  "w-full border border-[var(--border)] bg-[var(--background)] px-3 py-2.5 text-sm text-[var(--foreground)] outline-none transition focus:border-[var(--signal)]";
const labelClass = "text-xs font-medium text-[var(--muted)]";

export default function AccountSettingsPage() {
  const user = useAuthStore((s) => s.user);
  const token = useAuthStore((s) => s.token);
  const hydrate = useAuthStore((s) => s.hydrate);

  const [name, setName] = useState(user?.name || "");
  const [email, setEmail] = useState(user?.email || "");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  useEffect(() => {
    setName(user?.name || "");
    setEmail(user?.email || "");
  }, [user?.name, user?.email]);

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    setSavingProfile(true);
    setProfileError(null);
    setProfileMessage(null);
    const result = await apiRequest<{ user: ApiUser }>("/account/me/", {
      method: "PATCH",
      token,
      body: JSON.stringify({ name: name.trim(), email: email.trim() }),
    });
    setSavingProfile(false);
    if (!result.ok) {
      setProfileError(result.error);
      return;
    }
    localStorage.setItem(
      "dck-dashboard-session",
      JSON.stringify({
        id: String(result.data.user.id),
        name: result.data.user.name,
        username: result.data.user.username,
        email: result.data.user.email,
      }),
    );
    await hydrate();
    setProfileMessage("Account details updated.");
  }

  async function changePassword(event: FormEvent) {
    event.preventDefault();
    setSavingPassword(true);
    setPasswordError(null);
    setPasswordMessage(null);

    if (newPassword !== confirmPassword) {
      setPasswordError("New passwords do not match.");
      setSavingPassword(false);
      return;
    }

    const result = await apiRequest<{
      ok: boolean;
      message: string;
      token: string;
      user: ApiUser;
    }>("/account/change-password/", {
      method: "POST",
      token,
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      }),
    });
    setSavingPassword(false);
    if (!result.ok) {
      setPasswordError(result.error);
      return;
    }

    localStorage.setItem("dck-dashboard-token", result.data.token);
    localStorage.setItem(
      "dck-dashboard-session",
      JSON.stringify({
        id: String(result.data.user.id),
        name: result.data.user.name,
        username: result.data.user.username,
        email: result.data.user.email,
      }),
    );
    await hydrate();
    setCurrentPassword("");
    setNewPassword("");
    setConfirmPassword("");
    setPasswordMessage(result.data.message || "Password updated.");
  }

  return (
    <AppShell
      title="Account settings"
      subtitle="Manage your identity and sign-in credentials"
      wide
    >
      <div className="grid w-full gap-6 xl:grid-cols-2">
        <section className="border border-[var(--border)] bg-[var(--panel)] p-5 md:p-6">
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center border border-[var(--border)] bg-[var(--background)] text-[var(--signal)]">
              <UserRound className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-[var(--foreground)]">
                Profile
              </h2>
              <p className="text-sm text-[var(--muted)]">
                Display name and contact email for this account
              </p>
            </div>
          </div>

          <form onSubmit={saveProfile} className="space-y-4">
            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Username</span>
              <input
                value={user?.username ? `@${user.username}` : ""}
                disabled
                className={`${fieldClass} cursor-not-allowed opacity-70`}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Display name</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className={fieldClass}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Email</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className={fieldClass}
              />
            </label>

            {profileError ? (
              <p className="text-sm text-amber-600 dark:text-amber-300">
                {profileError}
              </p>
            ) : null}
            {profileMessage ? (
              <p className="text-sm text-[var(--signal-fg)]">{profileMessage}</p>
            ) : null}

            <button
              type="submit"
              disabled={savingProfile}
              className="bg-[var(--signal)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
            >
              {savingProfile ? "Saving…" : "Save changes"}
            </button>
          </form>
        </section>

        <section className="border border-[var(--border)] bg-[var(--panel)] p-5 md:p-6">
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center border border-[var(--border)] bg-[var(--background)] text-[var(--signal)]">
              <KeyRound className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-[var(--foreground)]">
                Change password
              </h2>
              <p className="text-sm text-[var(--muted)]">
                Use a strong password you do not reuse elsewhere
              </p>
            </div>
          </div>

          <form onSubmit={changePassword} className="space-y-4">
            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Current password</span>
              <input
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
                className={fieldClass}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>New password</span>
              <input
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                minLength={6}
                className={fieldClass}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Confirm new password</span>
              <input
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                minLength={6}
                className={fieldClass}
              />
            </label>

            {passwordError ? (
              <p className="text-sm text-amber-600 dark:text-amber-300">
                {passwordError}
              </p>
            ) : null}
            {passwordMessage ? (
              <p className="text-sm text-[var(--signal-fg)]">{passwordMessage}</p>
            ) : null}

            <button
              type="submit"
              disabled={savingPassword}
              className="bg-[var(--signal)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
            >
              {savingPassword ? "Updating…" : "Update password"}
            </button>
          </form>
        </section>

        <section className="border border-[var(--border)] bg-[var(--panel)] p-5 md:p-6 xl:col-span-2">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center border border-[var(--border)] bg-[var(--background)] text-[var(--signal)]">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-[var(--foreground)]">
                Session security
              </h2>
              <p className="text-sm text-[var(--muted)]">
                Changing your password rotates the API token for this browser
                session automatically.
              </p>
            </div>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
