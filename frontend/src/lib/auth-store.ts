"use client";

import { create } from "zustand";
import { apiRequest, type ApiUser, type AuthResponse } from "@/lib/api";

export type DckUser = {
  id: string;
  name: string;
  username: string;
  email: string;
};

type AuthState = {
  user: DckUser | null;
  token: string | null;
  hydrated: boolean;
  hydrate: () => Promise<void>;
  login: (
    identifier: string,
    password: string,
  ) => Promise<{ ok: true } | { ok: false; error: string }>;
  register: (
    name: string,
    username: string,
    email: string,
    password: string,
  ) => Promise<{ ok: true } | { ok: false; error: string }>;
  logout: () => Promise<void>;
};

const SESSION_KEY = "dck-dashboard-session";
const TOKEN_KEY = "dck-dashboard-token";

function toUser(user: ApiUser): DckUser {
  return {
    id: String(user.id),
    name: user.name,
    username: user.username,
    email: user.email,
  };
}

function persistSession(user: DckUser, token: string) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(user));
  localStorage.setItem(TOKEN_KEY, token);
}

function clearSession() {
  localStorage.removeItem(SESSION_KEY);
  localStorage.removeItem(TOKEN_KEY);
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  token: null,
  hydrated: false,

  hydrate: async () => {
    if (typeof window === "undefined") return;

    const token = localStorage.getItem(TOKEN_KEY);

    if (!token) {
      clearSession();
      set({ user: null, token: null, hydrated: true });
      return;
    }

    const me = await apiRequest<{ user: ApiUser }>("/account/me/", {
      method: "GET",
      token,
    });

    if (!me.ok) {
      clearSession();
      set({ user: null, token: null, hydrated: true });
      return;
    }

    const user = toUser(me.data.user);
    persistSession(user, token);
    set({ user, token, hydrated: true });
  },

  login: async (identifier, password) => {
    const result = await apiRequest<AuthResponse>("/account/login/", {
      method: "POST",
      body: JSON.stringify({
        identifier: identifier.trim(),
        password,
      }),
    });

    if (!result.ok) {
      return { ok: false, error: result.error };
    }

    const user = toUser(result.data.user);
    persistSession(user, result.data.token);
    set({ user, token: result.data.token });
    return { ok: true };
  },

  register: async (name, username, email, password) => {
    const result = await apiRequest<AuthResponse>("/account/register/", {
      method: "POST",
      body: JSON.stringify({
        name: name.trim(),
        username: username.trim(),
        email: email.trim(),
        password,
      }),
    });

    if (!result.ok) {
      return { ok: false, error: result.error };
    }

    const user = toUser(result.data.user);
    persistSession(user, result.data.token);
    set({ user, token: result.data.token });
    return { ok: true };
  },

  logout: async () => {
    const token = get().token || localStorage.getItem(TOKEN_KEY);
    if (token) {
      await apiRequest("/account/logout/", {
        method: "POST",
        token,
      });
    }
    clearSession();
    set({ user: null, token: null });
  },
}));
