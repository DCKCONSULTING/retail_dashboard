"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { AtSign, Eye, EyeOff, Lock, Mail, UserRound } from "lucide-react";
import { useAuthStore } from "@/lib/auth-store";

type Mode = "login" | "register";

export function AuthForms() {
  const router = useRouter();
  const login = useAuthStore((s) => s.login);
  const register = useAuthStore((s) => s.register);

  const [mode, setMode] = useState<Mode>("login");
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  function switchMode(next: Mode) {
    setMode(next);
    setError(null);
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);

    const result =
      mode === "login"
        ? await login(identifier, password)
        : await register(name, username, email, password);

    setPending(false);

    if (!result.ok) {
      setError(result.error);
      return;
    }

    router.push("/dashboard");
  }

  return (
    <section className="w-[90%] min-w-[90%]">
      <div className="mb-8 flex w-full gap-2 border-b border-white/10 pb-1">
        <button
          type="button"
          onClick={() => switchMode("login")}
          className={`relative flex-1 py-3 text-sm font-semibold tracking-wide transition ${
            mode === "login" ? "text-teal-200" : "text-stone-400 hover:text-stone-200"
          }`}
        >
          Sign in
          {mode === "login" ? (
            <span className="absolute inset-x-8 -bottom-[5px] h-0.5 rounded-full bg-teal-300" />
          ) : null}
        </button>
        <button
          type="button"
          onClick={() => switchMode("register")}
          className={`relative flex-1 py-3 text-sm font-semibold tracking-wide transition ${
            mode === "register" ? "text-teal-200" : "text-stone-400 hover:text-stone-200"
          }`}
        >
          Create account
          {mode === "register" ? (
            <span className="absolute inset-x-8 -bottom-[5px] h-0.5 rounded-full bg-teal-300" />
          ) : null}
        </button>
      </div>

      <form onSubmit={onSubmit} className="flex w-full flex-col gap-5">
        {mode === "register" ? (
          <>
            <label className="flex w-full flex-col gap-2">
              <span className="text-xs font-medium uppercase tracking-[0.18em] text-stone-400">
                Full name
              </span>
              <div className="flex w-full items-center gap-3 border-b border-white/15 pb-3 focus-within:border-teal-300/70">
                <UserRound className="h-4 w-4 shrink-0 text-teal-300/80" />
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Morgan"
                  className="w-full bg-transparent text-base text-stone-50 outline-none placeholder:text-stone-500"
                />
              </div>
            </label>

            <label className="flex w-full flex-col gap-2">
              <span className="text-xs font-medium uppercase tracking-[0.18em] text-stone-400">
                Username
              </span>
              <div className="flex w-full items-center gap-3 border-b border-white/15 pb-3 focus-within:border-teal-300/70">
                <AtSign className="h-4 w-4 shrink-0 text-teal-300/80" />
                <input
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="alex.ops"
                  autoComplete="username"
                  className="w-full bg-transparent text-base text-stone-50 outline-none placeholder:text-stone-500"
                />
              </div>
            </label>

            <label className="flex w-full flex-col gap-2">
              <span className="text-xs font-medium uppercase tracking-[0.18em] text-stone-400">
                Email
              </span>
              <div className="flex w-full items-center gap-3 border-b border-white/15 pb-3 focus-within:border-teal-300/70">
                <Mail className="h-4 w-4 shrink-0 text-teal-300/80" />
                <input
                  required
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@agency.io"
                  className="w-full bg-transparent text-base text-stone-50 outline-none placeholder:text-stone-500"
                />
              </div>
            </label>
          </>
        ) : (
          <label className="flex w-full flex-col gap-2">
            <span className="text-xs font-medium uppercase tracking-[0.18em] text-stone-400">
              Email or username
            </span>
            <div className="flex w-full items-center gap-3 border-b border-white/15 pb-3 focus-within:border-teal-300/70">
              <AtSign className="h-4 w-4 shrink-0 text-teal-300/80" />
              <input
                required
                type="text"
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="you@agency.io or alex.ops"
                className="w-full bg-transparent text-base text-stone-50 outline-none placeholder:text-stone-500"
              />
            </div>
          </label>
        )}

        <label className="flex w-full flex-col gap-2">
          <span className="text-xs font-medium uppercase tracking-[0.18em] text-stone-400">
            Password
          </span>
          <div className="flex w-full items-center gap-3 border-b border-white/15 pb-3 focus-within:border-teal-300/70">
            <Lock className="h-4 w-4 shrink-0 text-teal-300/80" />
            <input
              required
              type={showPassword ? "text" : "password"}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full bg-transparent text-base text-stone-50 outline-none placeholder:text-stone-500"
            />
            <button
              type="button"
              onClick={() => setShowPassword((v) => !v)}
              className="text-stone-400 transition hover:text-stone-200"
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </label>

        {error ? (
          <p className="w-full text-sm text-amber-300" role="alert">
            {error}
          </p>
        ) : null}

        <div className="mt-2 flex w-full flex-col gap-3 sm:flex-row sm:items-center">
          <button
            type="submit"
            disabled={pending}
            className="w-full bg-teal-300 px-6 py-4 text-sm font-bold uppercase tracking-[0.2em] text-slate-950 transition hover:bg-amber-300 disabled:opacity-60 sm:flex-1"
          >
            {pending ? "Connecting…" : mode === "login" ? "Enter dashboard" : "Register & enter"}
          </button>
          <p className="w-full text-sm text-stone-400 sm:max-w-[40%] sm:text-right">
            {mode === "login"
              ? "New here? Switch to Create account."
              : "Already enrolled? Switch to Sign in."}
          </p>
        </div>
      </form>
    </section>
  );
}
