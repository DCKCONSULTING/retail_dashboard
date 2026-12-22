"use client";

import { FormEvent, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  type BusinessProfile,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";

const EMPTY: Partial<BusinessProfile> = {
  company_name: "",
  website_url: "",
  company_description: "",
  business_natures: [],
  country: "",
  city: "",
  currency: "",
  business_size: "",
  employee_count: null,
  additional_info: "",
  ai_business_context: {},
  industry_suggestions: [],
};

const fieldClass =
  "w-full border border-[var(--border)] bg-[var(--background)] px-3 py-2.5 text-sm text-[var(--foreground)] outline-none transition focus:border-[var(--signal)]";
const labelClass = "text-xs font-medium text-[var(--muted)]";

export default function ProfilePage() {
  const token = useAuthStore((s) => s.token);
  const [profile, setProfile] = useState<Partial<BusinessProfile>>(EMPTY);
  const [customIndustry, setCustomIndustry] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      const result = await apiRequest<BusinessProfile>("/analytics/profile/", {
        token,
      });
      if (cancelled) return;
      if (!result.ok) {
        setError(result.error);
        setLoading(false);
        return;
      }
      setProfile(result.data);
      setLoading(false);
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [token]);

  function toggleNature(nature: string) {
    const current = profile.business_natures || [];
    const next = current.includes(nature)
      ? current.filter((item) => item !== nature)
      : [...current, nature];
    setProfile((prev) => ({ ...prev, business_natures: next }));
  }

  function addCustomNature() {
    const value = customIndustry.trim();
    if (!value) return;
    const current = profile.business_natures || [];
    if (!current.includes(value)) {
      setProfile((prev) => ({
        ...prev,
        business_natures: [...current, value],
      }));
    }
    setCustomIndustry("");
  }

  async function onSave(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    setMessage(null);
    const result = await apiRequest<BusinessProfile>("/analytics/profile/", {
      method: "PUT",
      token,
      body: JSON.stringify({
        company_name: profile.company_name || "",
        website_url: profile.website_url || "",
        company_description: profile.company_description || "",
        business_natures: profile.business_natures || [],
        country: profile.country || "",
        city: profile.city || "",
        currency: profile.currency || "",
        business_size: profile.business_size || "",
        employee_count: profile.employee_count,
        additional_info: profile.additional_info || "",
      }),
    });
    setSaving(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setProfile(result.data);
    setMessage("Business profile saved.");
  }

  async function onAnalyze() {
    setAnalyzing(true);
    setError(null);
    setMessage(null);
    const result = await apiRequest<{
      ai_business_context: Record<string, unknown>;
      profile: BusinessProfile;
    }>("/analytics/profile/analyze/", {
      method: "POST",
      token,
    });
    setAnalyzing(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setProfile(result.data.profile);
    setMessage("AI business context updated.");
  }

  const context = profile.ai_business_context || {};

  return (
    <AppShell
      title="Business profile"
      subtitle="Company context used by discovery, dashboards, and the AI Analyst"
      wide
    >
      {loading ? (
        <p className="animate-pulse text-sm text-[var(--muted)]">
          Loading profile…
        </p>
      ) : (
        <div className="grid w-full gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(280px,0.9fr)]">
          <form
            onSubmit={onSave}
            className="flex w-full flex-col gap-6 border border-[var(--border)] bg-[var(--panel)] p-5 md:p-6"
          >
            <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {(
                [
                  ["company_name", "Company name", "text"],
                  ["website_url", "Website URL", "url"],
                  ["country", "Country", "text"],
                  ["city", "City", "text"],
                  ["currency", "Currency", "text"],
                ] as const
              ).map(([key, label, type]) => (
                <label key={key} className="flex flex-col gap-1.5">
                  <span className={labelClass}>{label}</span>
                  <input
                    type={type}
                    value={String(profile[key] || "")}
                    onChange={(e) =>
                      setProfile((prev) => ({ ...prev, [key]: e.target.value }))
                    }
                    className={fieldClass}
                  />
                </label>
              ))}
            </section>

            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Company description</span>
              <textarea
                value={profile.company_description || ""}
                onChange={(e) =>
                  setProfile((prev) => ({
                    ...prev,
                    company_description: e.target.value,
                  }))
                }
                rows={4}
                className={`${fieldClass} resize-y`}
              />
            </label>

            <div className="flex flex-col gap-3">
              <span className={labelClass}>Business nature / industry</span>
              <div className="flex flex-wrap gap-2">
                {(profile.industry_suggestions || []).map((item) => {
                  const active = (profile.business_natures || []).includes(item);
                  return (
                    <button
                      key={item}
                      type="button"
                      onClick={() => toggleNature(item)}
                      className={`px-3 py-1.5 text-xs transition ${
                        active
                          ? "bg-[var(--signal)] text-white"
                          : "border border-[var(--border)] text-[var(--foreground)] hover:border-[var(--signal)]"
                      }`}
                    >
                      {item}
                    </button>
                  );
                })}
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  value={customIndustry}
                  onChange={(e) => setCustomIndustry(e.target.value)}
                  placeholder="Custom industry"
                  className={fieldClass}
                />
                <button
                  type="button"
                  onClick={addCustomNature}
                  className="shrink-0 border border-[var(--border)] px-4 py-2.5 text-xs font-medium text-[var(--foreground)] hover:border-[var(--signal)]"
                >
                  Add
                </button>
              </div>
              {(profile.business_natures || []).length ? (
                <p className="text-sm text-[var(--muted)]">
                  Selected: {(profile.business_natures || []).join(", ")}
                </p>
              ) : null}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5">
                <span className={labelClass}>Business size</span>
                <select
                  value={profile.business_size || ""}
                  onChange={(e) =>
                    setProfile((prev) => ({
                      ...prev,
                      business_size: e.target.value,
                    }))
                  }
                  className={fieldClass}
                >
                  <option value="">Not specified</option>
                  <option value="micro">Micro</option>
                  <option value="small">Small</option>
                  <option value="medium">Medium</option>
                  <option value="large">Large</option>
                  <option value="enterprise">Enterprise</option>
                </select>
              </label>
              <label className="flex flex-col gap-1.5">
                <span className={labelClass}>Employees</span>
                <input
                  type="number"
                  min={0}
                  value={profile.employee_count ?? ""}
                  onChange={(e) =>
                    setProfile((prev) => ({
                      ...prev,
                      employee_count: e.target.value
                        ? Number(e.target.value)
                        : null,
                    }))
                  }
                  className={fieldClass}
                />
              </label>
            </div>

            <label className="flex flex-col gap-1.5">
              <span className={labelClass}>Additional business information</span>
              <textarea
                value={profile.additional_info || ""}
                onChange={(e) =>
                  setProfile((prev) => ({
                    ...prev,
                    additional_info: e.target.value,
                  }))
                }
                rows={3}
                className={`${fieldClass} resize-y`}
              />
            </label>

            {error ? (
              <p className="text-sm text-amber-600 dark:text-amber-300">{error}</p>
            ) : null}
            {message ? (
              <p className="text-sm text-[var(--signal-fg)]">{message}</p>
            ) : null}

            <div className="flex flex-col gap-3 sm:flex-row">
              <button
                type="submit"
                disabled={saving}
                className="bg-[var(--signal)] px-5 py-2.5 text-sm font-medium text-white transition hover:opacity-90 disabled:opacity-60"
              >
                {saving ? "Saving…" : "Save profile"}
              </button>
              <button
                type="button"
                onClick={onAnalyze}
                disabled={analyzing}
                className="border border-[var(--border)] px-5 py-2.5 text-sm font-medium text-[var(--foreground)] transition hover:border-[var(--signal)] disabled:opacity-60"
              >
                {analyzing ? "Analyzing…" : "Run AI understanding"}
              </button>
            </div>
          </form>

          <aside className="h-fit border border-[var(--border)] bg-[var(--panel)] p-5 md:p-6">
            <p className="text-xs font-medium uppercase tracking-[0.14em] text-[var(--muted)]">
              AI business context
            </p>
            {Object.keys(context).length === 0 ? (
              <p className="mt-4 text-sm leading-relaxed text-[var(--muted)]">
                No AI context yet. Save your profile, then run AI understanding.
                Suggestions never create datasets by themselves.
              </p>
            ) : (
              <div className="mt-4 space-y-4 text-sm leading-relaxed text-[var(--foreground)]">
                <div>
                  <p className="text-xs text-[var(--muted)]">Industry</p>
                  <p className="mt-0.5">{String(context.industry || "—")}</p>
                </div>
                <div>
                  <p className="text-xs text-[var(--muted)]">Summary</p>
                  <p className="mt-0.5">{String(context.summary || "—")}</p>
                </div>
                <div>
                  <p className="text-xs text-[var(--muted)]">Business model</p>
                  <p className="mt-0.5">
                    {((context.business_model as string[]) || []).join(", ") || "—"}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-[var(--muted)]">Likely data domains</p>
                  <p className="mt-0.5">
                    {((context.likely_data_domains as string[]) || []).join(", ") ||
                      "—"}
                  </p>
                </div>
              </div>
            )}
          </aside>
        </div>
      )}
    </AppShell>
  );
}
