"use client";

import { FormEvent, useState } from "react";
import { Loader2, Sparkles, ArrowUp } from "lucide-react";

export function AICommandBar({
  suggestions,
  commanding,
  onSubmit,
  onSuggestion,
}: {
  suggestions: string[];
  commanding: boolean;
  onSubmit: (message: string) => Promise<void> | void;
  onSuggestion: (message: string) => void;
}) {
  const [value, setValue] = useState("");

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const message = value.trim();
    if (!message || commanding) return;
    setValue("");
    await onSubmit(message);
  }

  return (
    <div className="w-full border border-[var(--border)] bg-[var(--panel)]">
      <div className="flex items-center gap-2 border-b border-[var(--border)] px-4 py-2 text-xs uppercase tracking-[0.16em] text-[var(--signal-fg)]">
        <Sparkles className="h-3.5 w-3.5" />
        Ask AI anything
      </div>
      <form onSubmit={handleSubmit} className="flex items-end gap-2 p-3">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void handleSubmit(e as unknown as FormEvent);
            }
          }}
          rows={2}
          placeholder="Show monthly sales by country…"
          className="min-h-[64px] w-full resize-none bg-transparent px-2 py-2 text-sm text-[var(--foreground)] outline-none placeholder:text-[var(--muted)]"
          disabled={commanding}
        />
        <button
          type="submit"
          disabled={commanding || !value.trim()}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center bg-[var(--signal)] text-white disabled:opacity-50"
          aria-label="Send"
        >
          {commanding ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <ArrowUp className="h-4 w-4" />
          )}
        </button>
      </form>
      {suggestions.length ? (
        <div className="flex flex-wrap gap-2 border-t border-[var(--border)] px-3 py-3">
          {suggestions.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => onSuggestion(prompt)}
              className="border border-[var(--border)] px-3 py-1.5 text-xs text-[var(--muted)] transition hover:border-[var(--signal)] hover:text-[var(--signal-fg)]"
            >
              {prompt}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
