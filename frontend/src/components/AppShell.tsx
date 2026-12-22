"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Database,
  FileSpreadsheet,
  FileText,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  Palette,
  Settings2,
  Shield,
  Sparkles,
  UserRound,
  Users,
  X,
} from "lucide-react";
import { AuthGate } from "@/components/AuthGate";
import { BrandMark } from "@/components/BrandMark";
import { TemplateGallery } from "@/components/dashboard/TemplateGallery";
import { useAuthStore } from "@/lib/auth-store";
import { useTemplateStore } from "@/lib/template-store";

type NavItem = { href: string; label: string; icon: React.ElementType };
type NavSection = {
  id: string;
  label: string;
  items: NavItem[];
  collapsible?: boolean;
};

const OVERVIEW: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/ai-analyst", label: "AI Analyst", icon: Sparkles },
  { href: "/reports", label: "Reports", icon: FileText },
];

const SECTIONS: NavSection[] = [
  {
    id: "data",
    label: "Data",
    collapsible: true,
    items: [
      { href: "/data-sources", label: "Data Sources", icon: FileSpreadsheet },
      { href: "/datasets", label: "Datasets", icon: Database },
      { href: "/relationships", label: "Relationships", icon: GitBranch },
      { href: "/metrics", label: "Metrics", icon: LayoutDashboard },
    ],
  },
  {
    id: "settings",
    label: "Settings",
    collapsible: true,
    items: [
      { href: "/profile", label: "Business Profile", icon: UserRound },
      { href: "/settings/account", label: "Account Settings", icon: Settings2 },
      {
        href: "/settings/users",
        label: "Users & Permissions",
        icon: Users,
      },
    ],
  },
];

function isActive(pathname: string, href: string) {
  if (href === "/dashboard") return pathname === "/dashboard";
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({
  children,
  title,
  subtitle,
  actions,
  dense = false,
  wide = false,
}: {
  children: React.ReactNode;
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
  /** Wider canvas with tighter chrome — used by dashboard. */
  dense?: boolean;
  /** Full-bleed content width (no max-width clamp). */
  wide?: boolean;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const token = useAuthStore((s) => s.token);
  const galleryOpen = useTemplateStore((s) => s.galleryOpen);
  const setGalleryOpen = useTemplateStore((s) => s.setGalleryOpen);
  const previewTemplate = useTemplateStore((s) => s.previewTemplate);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    data: true,
    settings: true,
  });

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  async function handleLogout() {
    await logout();
    router.replace("/");
  }

  function toggleSection(id: string) {
    setOpenSections((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  const sidebar = (
    <aside
      className={`dashboard-shell-sidebar flex h-full flex-col border-r border-[var(--border)] text-[var(--sidebar-text)] transition-all ${
        collapsed ? "!w-[84px]" : ""
      }`}
      style={{ background: "var(--sidebar)" }}
    >
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border)] px-4 py-4">
        {!collapsed ? <BrandMark size="sm" /> : <Shield className="h-5 w-5 text-[var(--signal)]" />}
        <button
          type="button"
          className="hidden rounded border border-[var(--border)] p-1.5 text-[var(--muted)] lg:inline-flex"
          onClick={() => setCollapsed((v) => !v)}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? (
            <ChevronRight className="h-4 w-4" />
          ) : (
            <ChevronLeft className="h-4 w-4" />
          )}
        </button>
        <button
          type="button"
          className="inline-flex rounded border border-[var(--border)] p-1.5 text-[var(--muted)] lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-label="Close menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <p
          className={`mb-2 px-2 text-[10px] uppercase tracking-[0.22em] text-[var(--muted)] ${
            collapsed ? "text-center" : ""
          }`}
        >
          {collapsed ? "•••" : "Overview"}
        </p>
        <div className="mb-5 space-y-1">
          {OVERVIEW.map((item) => {
            const Icon = item.icon;
            const active = isActive(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                title={item.label}
                className={`flex items-center gap-3 rounded px-3 py-2.5 text-sm transition ${
                  active
                    ? "bg-[var(--signal)] text-white"
                    : "text-[var(--sidebar-text)] hover:bg-[var(--signal-soft)] hover:text-[var(--signal-fg)]"
                } ${collapsed ? "justify-center" : ""}`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed ? <span>{item.label}</span> : null}
              </Link>
            );
          })}
        </div>

        {SECTIONS.map((section) => {
          const open = openSections[section.id] ?? true;
          return (
            <div key={section.id} className="mb-5">
              <button
                type="button"
                onClick={() => toggleSection(section.id)}
                className={`mb-2 flex w-full items-center gap-2 px-2 text-[10px] uppercase tracking-[0.22em] text-[var(--muted)] ${
                  collapsed ? "justify-center" : "justify-between"
                }`}
              >
                <span>{collapsed ? section.label[0] : section.label}</span>
                {!collapsed ? (
                  <ChevronDown
                    className={`h-3.5 w-3.5 transition ${open ? "rotate-0" : "-rotate-90"}`}
                  />
                ) : null}
              </button>
              {(collapsed || open) && (
                <div className="space-y-1">
                  {section.items.map((item) => {
                    const Icon = item.icon;
                    const active = isActive(pathname, item.href);
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        title={item.label}
                        className={`flex items-center gap-3 rounded px-3 py-2.5 text-sm transition ${
                          active
                            ? "bg-[var(--signal)] text-white"
                            : "text-[var(--sidebar-text)] hover:bg-[var(--signal-soft)] hover:text-[var(--signal-fg)]"
                        } ${collapsed ? "justify-center" : ""}`}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        {!collapsed ? <span>{item.label}</span> : null}
                      </Link>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </nav>

      <div className="border-t border-[var(--border)] p-3">
        {!collapsed ? (
          <div className="mb-3 px-2">
            <p className="text-[10px] uppercase tracking-[0.2em] text-[var(--muted)]">
              Signed in
            </p>
            <p className="truncate text-sm text-[var(--foreground)]">{user?.name}</p>
          </div>
        ) : null}
        <button
          type="button"
          onClick={handleLogout}
          className={`flex w-full items-center gap-2 rounded border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.16em] text-[var(--muted-strong)] transition hover:border-[var(--amber)] hover:text-[var(--amber)] ${
            collapsed ? "justify-center" : ""
          }`}
        >
          <LogOut className="h-3.5 w-3.5" />
          {!collapsed ? "Sign out" : null}
        </button>
      </div>
    </aside>
  );

  return (
    <AuthGate mode="protected">
      <div className="flex min-h-screen w-full bg-[var(--background)] text-[var(--foreground)]">
        <div className="hidden lg:block">{sidebar}</div>
        {mobileOpen ? (
          <div className="fixed inset-0 z-40 flex lg:hidden">
            <div className="h-full">{sidebar}</div>
            <button
              type="button"
              className="flex-1 bg-[var(--overlay)]"
              aria-label="Close overlay"
              onClick={() => setMobileOpen(false)}
            />
          </div>
        ) : null}

        <div className="flex min-w-0 flex-1 flex-col">
          <header
            className={`dashboard-shell-header flex items-center justify-between gap-4 border-b border-[var(--border)] backdrop-blur ${
              dense ? "px-3 py-3 md:px-4" : "px-4 py-4 md:px-6"
            }`}
            style={{
              background: "var(--header)",
              minHeight: "var(--header-height)",
            }}
          >
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                className="inline-flex rounded border border-[var(--border)] p-2 text-[var(--muted)] lg:hidden"
                onClick={() => setMobileOpen(true)}
                aria-label="Open menu"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="min-w-0">
                {title ? (
                  <>
                    <h1
                      className={`truncate font-[family-name:var(--font-display)] font-bold tracking-tight ${
                        dense ? "text-xl md:text-2xl" : "text-2xl md:text-3xl"
                      }`}
                    >
                      {title}
                    </h1>
                    {subtitle ? (
                      <p className="mt-0.5 truncate text-sm text-[var(--muted)]">
                        {subtitle}
                      </p>
                    ) : null}
                  </>
                ) : (
                  <p className="text-sm text-[var(--muted)]">DCK Dashboard</p>
                )}
              </div>
            </div>
            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setGalleryOpen(true)}
                className="inline-flex items-center gap-2 border border-[var(--border)] px-3 py-2 text-xs uppercase tracking-[0.14em] text-[var(--muted-strong)] hover:border-[var(--signal)] hover:text-[var(--signal-fg)]"
                aria-label="Dashboard templates"
                title="Dashboard appearance"
              >
                <Palette className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Templates</span>
              </button>
              {actions}
            </div>
          </header>
          <div
            className={`flex-1 overflow-auto ${
              dense ? "px-2 py-3 md:px-3 md:py-4" : "px-4 py-6 md:px-6 md:py-8"
            }`}
            style={
              dense
                ? { padding: "var(--page-pad)" }
                : undefined
            }
          >
            <div
              className={`mx-auto w-full min-w-0 ${
                dense || wide ? "max-w-none" : "max-w-[1600px]"
              }`}
            >
              {children}
            </div>
          </div>
        </div>
      </div>
      <TemplateGallery
        token={token}
        open={galleryOpen}
        onClose={() => {
          previewTemplate(null);
          setGalleryOpen(false);
        }}
      />
    </AuthGate>
  );
}
