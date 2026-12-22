"use client";

import { X } from "lucide-react";
import { AICommandBar } from "./AICommandBar";

export function CopilotPanel({
  open,
  onClose,
  suggestions,
  commanding,
  messages,
  lastExplanation,
  error,
  onSubmit,
  onSuggestion,
}: {
  open: boolean;
  onClose: () => void;
  suggestions: string[];
  commanding: boolean;
  messages: Array<{ role: string; content: string }>;
  lastExplanation: string | null;
  error: string | null;
  onSubmit: (message: string) => Promise<void> | void;
  onSuggestion: (message: string) => void;
}) {
  if (!open) return null;

  return (
    <aside className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l border-[var(--border)] bg-[var(--panel)] shadow-[var(--shadow)]">
      <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-[var(--foreground)]">
            AI Assistance
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="border border-[var(--border)] p-1.5 text-[var(--muted)] hover:text-[var(--foreground)]"
          aria-label="Close copilot"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="border-b border-[var(--border)] p-3 text-xs text-[var(--muted)]">
        Customize the generated dashboard—add charts, change visualizations,
        remove widgets, or ask for explanations.
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-3">
        {messages.map((msg, idx) => (
          <div
            key={`${msg.role}-${idx}`}
            className="border border-[var(--border)] px-3 py-2 text-sm text-[var(--muted-strong)]"
          >
            <p className="mb-1 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">
              {msg.role}
            </p>
            {msg.content}
          </div>
        ))}
        {lastExplanation && !messages.length ? (
          <div className="border border-[var(--signal)]/25 bg-[var(--signal-soft)] px-3 py-2 text-sm text-[var(--signal-fg)]">
            {lastExplanation}
          </div>
        ) : null}
        {error ? <p className="text-sm text-[var(--amber)]">{error}</p> : null}
      </div>
      <div className="border-t border-[var(--border)] p-3">
        <AICommandBar
          suggestions={suggestions}
          commanding={commanding}
          onSubmit={onSubmit}
          onSuggestion={onSuggestion}
        />
      </div>
    </aside>
  );
}
