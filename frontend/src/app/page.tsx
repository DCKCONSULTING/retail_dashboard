import { AuthForms } from "@/components/AuthForms";
import { AuthGate } from "@/components/AuthGate";
import { BrandMark } from "@/components/BrandMark";
import { SignalBackground } from "@/components/SignalBackground";

export default function HomePage() {
  return (
    <AuthGate mode="guest">
      <main className="relative flex min-h-screen w-full flex-col overflow-hidden">
        <SignalBackground />

        <div className="relative z-10 mx-auto flex min-h-screen w-[90%] min-w-[90%] flex-col justify-between gap-12 py-10 md:py-14">
          <header className="animate-rise flex w-full items-start justify-between gap-6">
            <BrandMark size="lg" />
            <div className="hidden text-right md:block">
              <p className="text-xs uppercase tracking-[0.28em] text-teal-300/70">
                Secure channel
              </p>
              <p className="mt-2 font-[family-name:var(--font-display)] text-lg text-stone-200">
                Clearance ready
              </p>
            </div>
          </header>

          <section className="grid w-full flex-1 items-center gap-12 lg:grid-cols-[1.15fr_0.85fr]">
            <div className="animate-rise-delay flex w-full flex-col gap-6">
              <h1 className="max-w-[18ch] font-[family-name:var(--font-display)] text-4xl font-extrabold leading-[1.05] tracking-tight text-stone-50 md:text-6xl lg:text-7xl">
                See the signal before the noise arrives.
              </h1>
              <p className="max-w-[42ch] text-base leading-relaxed text-stone-300 md:text-lg">
                DCK Dashboard turns live intelligence feeds into a single
                command surface—fast, sharp, and built for decisive teams.
              </p>

              <div className="animate-float relative mt-4 hidden h-[280px] w-full overflow-hidden lg:block">
                <div className="absolute inset-0 bg-[linear-gradient(135deg,rgba(45,212,191,0.18),rgba(7,16,24,0.2)_40%,rgba(251,191,36,0.12))]" />
                <div className="absolute inset-6 border border-white/10" />
                <div className="absolute left-[8%] top-[18%] h-2 w-2 rounded-full bg-teal-300 shadow-[0_0_18px_rgba(45,212,191,0.9)]" />
                <div className="absolute left-[28%] top-[42%] h-1.5 w-1.5 rounded-full bg-amber-300 shadow-[0_0_14px_rgba(251,191,36,0.8)]" />
                <div className="absolute left-[62%] top-[26%] h-2 w-2 rounded-full bg-cyan-200 shadow-[0_0_16px_rgba(165,243,252,0.8)]" />
                <div className="absolute bottom-[18%] left-[12%] right-[12%] h-px bg-gradient-to-r from-transparent via-teal-300/70 to-transparent" />
                <div className="absolute bottom-8 left-8 right-8 flex items-end justify-between gap-3">
                  {[42, 68, 35, 88, 54, 76, 49, 91, 63].map((h, i) => (
                    <span
                      key={i}
                      className="w-full bg-teal-300/70"
                      style={{ height: `${h}%`, opacity: 0.35 + (i % 3) * 0.15 }}
                    />
                  ))}
                </div>
                <p className="absolute left-8 top-8 text-xs uppercase tracking-[0.3em] text-teal-100/80">
                  Live intel mesh
                </p>
              </div>
            </div>

            <div className="animate-rise flex w-full flex-col justify-center border-t border-white/10 pt-8 lg:border-l lg:border-t-0 lg:pl-10 lg:pt-0">
              <p className="mb-6 text-xs uppercase tracking-[0.28em] text-amber-300/80">
                Access portal
              </p>
              <AuthForms />
            </div>
          </section>

          <footer className="flex w-full flex-col gap-2 border-t border-white/10 pt-6 text-xs uppercase tracking-[0.2em] text-stone-500 sm:flex-row sm:items-center sm:justify-between">
            <span>DCK Dashboard · Intelligence OS</span>
            <span>Encrypted session · Local prototype auth</span>
          </footer>
        </div>
      </main>
    </AuthGate>
  );
}
