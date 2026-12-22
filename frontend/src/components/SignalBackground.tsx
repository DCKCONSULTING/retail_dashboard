export function SignalBackground() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_left,_rgba(45,212,191,0.18),_transparent_42%),radial-gradient(ellipse_at_80%_20%,_rgba(251,191,36,0.12),_transparent_35%),radial-gradient(ellipse_at_bottom,_rgba(14,116,144,0.25),_transparent_55%)]" />
      <div className="signal-grid absolute inset-0 opacity-[0.35]" />
      <div className="signal-scan absolute inset-x-0 top-0 h-40 opacity-40" />
      <div className="absolute -left-[12%] top-[18%] h-[42vmin] w-[42vmin] rounded-full border border-teal-300/20" />
      <div className="absolute -left-[6%] top-[26%] h-[28vmin] w-[28vmin] rounded-full border border-teal-300/15" />
      <div className="absolute right-[-8%] bottom-[8%] h-[36vmin] w-[36vmin] rounded-full border border-amber-300/15" />
      <svg
        className="absolute inset-0 h-full w-full opacity-30"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id="trace" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#2dd4bf" stopOpacity="0" />
            <stop offset="45%" stopColor="#2dd4bf" stopOpacity="0.7" />
            <stop offset="100%" stopColor="#fbbf24" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          d="M0 180 C 180 80, 260 320, 420 210 S 720 40, 980 160 S 1280 300, 1600 120"
          fill="none"
          stroke="url(#trace)"
          strokeWidth="1.5"
          className="signal-path"
        />
        <path
          d="M0 340 C 220 420, 340 180, 540 280 S 820 460, 1040 300 S 1360 180, 1600 360"
          fill="none"
          stroke="url(#trace)"
          strokeWidth="1"
          className="signal-path-delayed"
        />
      </svg>
    </div>
  );
}
