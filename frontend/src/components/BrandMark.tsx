type BrandMarkProps = {
  size?: "sm" | "lg";
};

export function BrandMark({ size = "lg" }: BrandMarkProps) {
  const isLarge = size === "lg";

  return (
    <div className={`flex items-center gap-3 ${isLarge ? "gap-4" : "gap-3"}`}>
      <div
        className={`relative grid place-items-center overflow-hidden rounded-2xl border border-[var(--signal)]/30 bg-[var(--signal-soft)] ${
          isLarge ? "h-16 w-16" : "h-11 w-11"
        }`}
      >
        <span className="absolute inset-0 animate-pulse bg-[conic-gradient(from_180deg,transparent,var(--signal-soft),transparent)]" />
        <span
          className={`relative font-[family-name:var(--font-display)] font-bold tracking-tight text-[var(--signal-fg)] ${
            isLarge ? "text-xl" : "text-sm"
          }`}
        >
          DCK
        </span>
      </div>
      <div className="flex flex-col leading-none">
        <span
          className={`font-[family-name:var(--font-display)] font-semibold tracking-tight text-[var(--foreground)] ${
            isLarge ? "text-3xl md:text-5xl" : "text-lg"
          }`}
        >
          DCK Dashboard
        </span>
        {isLarge ? (
          <span className="mt-2 text-sm uppercase tracking-[0.28em] text-[var(--signal-fg)]">
            Intelligence command
          </span>
        ) : (
          <span className="mt-1 text-[11px] uppercase tracking-[0.22em] text-[var(--signal-fg)]">
            Live ops
          </span>
        )}
      </div>
    </div>
  );
}
