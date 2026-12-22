"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  FileText,
  Loader2,
  MessageSquarePlus,
  Send,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  apiRequest,
  type AnalystInvestigateResponse,
  type AnalystWorkspace,
} from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { formatColumnName } from "@/lib/display-names";

type ChatMessage = AnalystInvestigateResponse["messages"][number];

export default function AIAnalystPage() {
  const token = useAuthStore((s) => s.token);
  const [workspace, setWorkspace] = useState<AnalystWorkspace | null>(null);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [investigating, setInvestigating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toolSteps, setToolSteps] = useState<
    Array<{ name: string; result_summary?: string }>
  >([]);
  const [contextPanel, setContextPanel] = useState<
    AnalystWorkspace["context_panel"] | null
  >(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    void bootstrap();
  }, [token]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, investigating]);

  async function bootstrap() {
    setLoading(true);
    setError(null);
    const res = await apiRequest<AnalystWorkspace>("/analytics/analyst/", {
      token,
    });
    if (!res.ok) {
      setError(res.error);
      setLoading(false);
      return;
    }
    setWorkspace(res.data);
    setContextPanel(res.data.context_panel);
    setSuggestions(res.data.suggestions || []);
    setLoading(false);
  }

  async function openConversation(id: number) {
    const res = await apiRequest<{
      id: number;
      messages: ChatMessage[];
    }>(`/analytics/analyst/conversations/${id}/`, { token });
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setConversationId(res.data.id);
    setMessages(res.data.messages || []);
    setToolSteps([]);
  }

  async function startNew() {
    const res = await apiRequest<{ id: number; title: string; messages: [] }>(
      "/analytics/analyst/conversations/",
      {
        token,
        method: "POST",
        body: JSON.stringify({ title: "New analysis" }),
      },
    );
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setConversationId(res.data.id);
    setMessages([]);
    setToolSteps([]);
    await bootstrap();
  }

  async function investigate(question: string) {
    const q = question.trim();
    if (!q || investigating) return;
    setInvestigating(true);
    setError(null);
    setToolSteps([]);
    const res = await apiRequest<AnalystInvestigateResponse>(
      "/analytics/analyst/investigate/",
      {
        token,
        method: "POST",
        body: JSON.stringify({
          message: q,
          conversation_id: conversationId,
        }),
      },
    );
    setInvestigating(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    setConversationId(res.data.conversation_id);
    setMessages(res.data.messages || []);
    setToolSteps(res.data.tool_calls || []);
    if (res.data.context_panel) setContextPanel(res.data.context_panel);
    if (res.data.suggestions) setSuggestions(res.data.suggestions);
    setInput("");
    await bootstrap();
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void investigate(input);
  }

  const profile = contextPanel?.business_profile || {};
  const datasets = contextPanel?.datasets || [];
  const metrics = contextPanel?.metrics || [];

  const leftReports = useMemo(
    () => workspace?.reports || [],
    [workspace?.reports],
  );

  return (
    <AppShell
      title="AI Business Analyst"
      subtitle="Investigate performance with evidence, not guesses"
      dense
    >
      {loading ? (
        <p className="text-sm text-[var(--muted)]">Loading analyst workspace…</p>
      ) : (
        <div className="grid min-h-[calc(100vh-8rem)] grid-cols-1 gap-4 xl:grid-cols-[240px_minmax(0,1fr)_260px]">
          {/* Left panel */}
          <aside className="flex flex-col gap-4 border border-[var(--border)] bg-[var(--surface)] p-3">
            <button
              type="button"
              onClick={() => void startNew()}
              className="inline-flex items-center justify-center gap-2 border border-[var(--border)] bg-[var(--accent)] px-3 py-2 text-sm font-medium text-[var(--accent-fg)]"
            >
              <MessageSquarePlus className="h-4 w-4" />
              New analysis
            </button>

            <section>
              <h2 className="mb-2 text-[10px] uppercase tracking-[0.16em] text-[var(--muted)]">
                Conversations
              </h2>
              <ul className="max-h-48 space-y-1 overflow-auto text-sm">
                {(workspace?.conversations || []).map((c) => (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => void openConversation(c.id)}
                      className={`w-full truncate px-2 py-1.5 text-left hover:bg-[var(--surface-2)] ${
                        conversationId === c.id
                          ? "bg-[var(--surface-2)] text-[var(--fg)]"
                          : "text-[var(--muted)]"
                      }`}
                    >
                      {c.title}
                    </button>
                  </li>
                ))}
                {!workspace?.conversations?.length ? (
                  <li className="px-2 text-xs text-[var(--muted)]">No history yet</li>
                ) : null}
              </ul>
            </section>

            <section>
              <h2 className="mb-2 text-[10px] uppercase tracking-[0.16em] text-[var(--muted)]">
                Investigations
              </h2>
              <ul className="max-h-40 space-y-1 overflow-auto text-xs text-[var(--muted)]">
                {(workspace?.investigations || []).slice(0, 8).map((i) => (
                  <li key={i.id} className="truncate px-2 py-1">
                    {i.user_question}
                  </li>
                ))}
              </ul>
            </section>

            <section>
              <h2 className="mb-2 flex items-center justify-between text-[10px] uppercase tracking-[0.16em] text-[var(--muted)]">
                Saved reports
                <Link href="/reports" className="normal-case tracking-normal text-[var(--accent)]">
                  View all
                </Link>
              </h2>
              <ul className="max-h-40 space-y-1 overflow-auto text-sm">
                {leftReports.slice(0, 8).map((r) => (
                  <li key={r.id}>
                    <Link
                      href={`/reports/${r.id}`}
                      className="flex items-center gap-2 px-2 py-1.5 text-[var(--fg)] hover:bg-[var(--surface-2)]"
                    >
                      <FileText className="h-3.5 w-3.5 shrink-0 text-[var(--muted)]" />
                      <span className="truncate">{r.title}</span>
                    </Link>
                  </li>
                ))}
                {!leftReports.length ? (
                  <li className="px-2 text-xs text-[var(--muted)]">No reports yet</li>
                ) : null}
              </ul>
            </section>
          </aside>

          {/* Main conversation */}
          <main className="flex min-h-[32rem] flex-col border border-[var(--border)] bg-[var(--surface)]">
            <div className="flex-1 space-y-4 overflow-auto p-4">
              {!messages.length && !investigating ? (
                <div className="mx-auto max-w-2xl py-10 text-center">
                  <Sparkles className="mx-auto mb-3 h-8 w-8 text-[var(--accent)]" />
                  <h2 className="text-lg font-medium text-[var(--fg)]">
                    Ask a business question
                  </h2>
                  <p className="mt-2 text-sm text-[var(--muted)]">
                    The analyst investigates your datasets with validated queries,
                    distinguishes evidence from hypotheses, and can save formal reports.
                  </p>
                  <div className="mt-6 flex flex-wrap justify-center gap-2">
                    {suggestions.map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => void investigate(s)}
                        className="border border-[var(--border)] px-3 py-1.5 text-left text-xs text-[var(--fg)] hover:bg-[var(--surface-2)]"
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {messages.map((msg, idx) => (
                <article
                  key={`${msg.role}-${idx}`}
                  className={`max-w-3xl ${
                    msg.role === "user" ? "ml-auto" : "mr-auto"
                  }`}
                >
                  <p className="mb-1 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">
                    {msg.role === "user" ? "You" : "Analyst"}
                  </p>
                  <div
                    className={`whitespace-pre-wrap border px-4 py-3 text-sm leading-relaxed ${
                      msg.role === "user"
                        ? "border-[var(--accent)]/30 bg-[var(--accent)]/10 text-[var(--fg)]"
                        : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--fg)]"
                    }`}
                  >
                    {msg.content}
                  </div>
                  {msg.tool_steps?.length ? (
                    <ul className="mt-2 flex flex-wrap gap-1">
                      {msg.tool_steps.map((step, i) => (
                        <li
                          key={`${step.name}-${i}`}
                          className="border border-[var(--border)] px-2 py-0.5 text-[10px] text-[var(--muted)]"
                        >
                          {formatColumnName(step.name)}
                          {step.ok === false ? " ✕" : ""}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {msg.report_ids?.length ? (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {msg.report_ids.map((id) => (
                        <Link
                          key={id}
                          href={`/reports/${id}`}
                          className="inline-flex items-center gap-1 text-xs text-[var(--accent)]"
                        >
                          <FileText className="h-3.5 w-3.5" />
                          Open report #{id}
                        </Link>
                      ))}
                    </div>
                  ) : null}
                  {msg.tables?.map((table, tIdx) => (
                    <div
                      key={`table-${tIdx}`}
                      className="mt-3 overflow-auto border border-[var(--border)]"
                    >
                      <p className="border-b border-[var(--border)] px-3 py-1.5 text-xs text-[var(--muted)]">
                        {table.title || "Table"}
                      </p>
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-[var(--border)] text-[var(--muted)]">
                            {Object.keys(table.rows?.[0] || { segment: "", value: "" }).map(
                              (k) => (
                                <th key={k} className="px-3 py-1.5 font-medium">
                                  {formatColumnName(k)}
                                </th>
                              ),
                            )}
                          </tr>
                        </thead>
                        <tbody>
                          {(table.rows || []).slice(0, 12).map((row, rIdx) => (
                            <tr key={rIdx} className="border-b border-[var(--border)]/60">
                              {Object.values(row).map((v, cIdx) => (
                                <td key={cIdx} className="px-3 py-1.5 text-[var(--fg)]">
                                  {String(v ?? "")}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ))}
                </article>
              ))}

              {investigating ? (
                <div className="flex items-center gap-2 text-sm text-[var(--muted)]">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Investigating with validated data tools…
                </div>
              ) : null}

              {toolSteps.length ? (
                <div className="border border-[var(--border)] bg-[var(--surface-2)] p-3">
                  <p className="mb-2 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">
                    Investigation steps
                  </p>
                  <ol className="space-y-1 text-xs text-[var(--fg)]">
                    {toolSteps.map((step, i) => (
                      <li key={`${step.name}-${i}`}>
                        {i + 1}. {formatColumnName(step.name)}
                        {step.result_summary
                          ? ` — ${step.result_summary}`
                          : ""}
                      </li>
                    ))}
                  </ol>
                </div>
              ) : null}

              {error ? (
                <p className="text-sm text-amber-600 dark:text-amber-300">{error}</p>
              ) : null}
              <div ref={bottomRef} />
            </div>

            <form
              onSubmit={onSubmit}
              className="border-t border-[var(--border)] p-3"
            >
              {suggestions.length && messages.length ? (
                <div className="mb-2 flex flex-wrap gap-1">
                  {suggestions.slice(0, 4).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => void investigate(s)}
                      className="border border-[var(--border)] px-2 py-1 text-[10px] text-[var(--muted)] hover:text-[var(--fg)]"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              ) : null}
              <div className="flex gap-2">
                <input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Why did sales decline? Is inventory healthy? Prepare a monthly report…"
                  className="min-w-0 flex-1 border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--fg)] outline-none focus:border-[var(--accent)]"
                  disabled={investigating}
                />
                <button
                  type="submit"
                  disabled={investigating || !input.trim()}
                  className="inline-flex items-center gap-2 bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-fg)] disabled:opacity-50"
                >
                  <Send className="h-4 w-4" />
                  Analyze
                </button>
              </div>
            </form>
          </main>

          {/* Context panel */}
          <aside className="border border-[var(--border)] bg-[var(--surface)] p-3 text-sm">
            <h2 className="mb-3 text-[10px] uppercase tracking-[0.16em] text-[var(--muted)]">
              Context
            </h2>
            <div className="space-y-4">
              <div>
                <p className="text-xs text-[var(--muted)]">Business profile</p>
                <p className="font-medium text-[var(--fg)]">
                  {(profile.company_name as string) || "Not set"}
                </p>
                <p className="text-xs text-[var(--muted)]">
                  {[profile.city, profile.country].filter(Boolean).join(", ") ||
                    "Location unknown"}
                </p>
                <p className="text-xs text-[var(--muted)]">
                  {(profile.industry as string) ||
                    ((profile.business_natures as string[]) || []).join(", ") ||
                    "Industry from profile"}
                </p>
                {profile.currency ? (
                  <p className="text-xs text-[var(--muted)]">
                    Currency: {String(profile.currency)}
                  </p>
                ) : null}
              </div>

              <div>
                <p className="mb-1 text-xs text-[var(--muted)]">Datasets</p>
                <ul className="space-y-1 text-xs">
                  {datasets.map((d) => (
                    <li key={d.id} className="text-[var(--fg)]">
                      <span className="font-medium">
                        {d.display_name || formatColumnName(d.name)}
                      </span>
                      <span className="text-[var(--muted)]">
                        {" "}
                        · {d.row_count ?? "?"} rows
                        {d.date_coverage?.start
                          ? ` · ${d.date_coverage.start}→${d.date_coverage.end}`
                          : ""}
                      </span>
                    </li>
                  ))}
                  {!datasets.length ? (
                    <li className="text-[var(--muted)]">No datasets uploaded</li>
                  ) : null}
                </ul>
              </div>

              <div>
                <p className="mb-1 text-xs text-[var(--muted)]">Metrics</p>
                <ul className="space-y-1 text-xs text-[var(--fg)]">
                  {metrics.slice(0, 10).map((m) => (
                    <li key={m.id}>{m.display_name || m.name}</li>
                  ))}
                  {!metrics.length ? (
                    <li className="text-[var(--muted)]">No metrics discovered</li>
                  ) : null}
                </ul>
              </div>
            </div>
          </aside>
        </div>
      )}
    </AppShell>
  );
}
