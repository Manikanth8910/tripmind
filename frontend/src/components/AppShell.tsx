"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  Bell,
  ChevronDown,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  SlidersHorizontal,
  User as UserIcon,
  X,
} from "lucide-react";
import { GlobalCommandPalette } from "@/components/GlobalCommandPalette";
import { InlineEditorialTabs } from "@/components/InlineEditorialTabs";
import {
  apiRequest,
  clearAuthSession,
  getStoredUser,
  getToken,
} from "@/lib/api";
import {
  ACCOUNT_NAV_ITEMS,
  PRIMARY_NAV_CATEGORIES,
  isSecondaryItemActive,
  resolveActiveCategory,
} from "@/lib/navigation";
import { cn } from "@/lib/utils";

function HybridNavContent({
  userName,
  homeCity,
  isAuthed,
  hindsightMode,
  isWindowsOrLinux,
  onOpenSearch,
  onLogout,
}: {
  userName: string;
  homeCity: string;
  isAuthed: boolean;
  hindsightMode: string;
  isWindowsOrLinux: boolean;
  onOpenSearch: () => void;
  onLogout: () => void;
}) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const activeGroup = resolveActiveCategory(pathname);

  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [alertsCount, setAlertsCount] = useState<number>(0);

  const notifRef = useRef<HTMLDivElement>(null);
  const accountRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMobileOpen(false);
    setNotifOpen(false);
    setAccountOpen(false);
  }, [pathname, searchParams]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (accountRef.current && !accountRef.current.contains(e.target as Node)) {
        setAccountOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setNotifOpen(false);
        setAccountOpen(false);
        setMobileOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  useEffect(() => {
    if (!isAuthed) return;
    apiRequest<{ stats?: { active_disruptions_count?: number } }>("/api/dashboard")
      .then((res) => {
        setAlertsCount(res.stats?.active_disruptions_count ?? 0);
      })
      .catch(() => {});
  }, [isAuthed, pathname]);

  return (
    <>
      <header className="sticky top-0 z-40 w-full bg-[#F8F4EA]/95 backdrop-blur-md border-b border-[#D5C5AA]/80">
        {/* Primary Horizontal Navigation */}
        <div className="max-w-[1380px] mx-auto px-4 sm:px-6 lg:px-10 h-14 flex items-center justify-between gap-4">
          {/* LEFT: Editorial Wordmark -> Dashboard */}
          <div className="flex items-center gap-3 shrink-0">
            <Link
              href="/dashboard"
              className="group inline-flex items-baseline gap-2.5 focus:outline-none"
              title="Open Journal Overview (Dashboard)"
            >
              <span className="font-editorial text-[26px] tracking-[-0.03em] text-[#30251F] leading-none group-hover:text-[#241B16] transition-colors">
                tripmind
              </span>
              <span
                className={cn(
                  "hidden sm:inline-block text-[10px] uppercase tracking-[0.16em] transition-colors",
                  pathname === "/dashboard"
                    ? "text-[#A77B55] font-medium"
                    : "text-[#9A8C7F] group-hover:text-[#75675A]"
                )}
              >
                Journal
              </span>
            </Link>
          </div>

          {/* CENTER: 4 Primary Categories */}
          <nav
            aria-label="Primary navigation"
            className="hidden md:flex items-center justify-center gap-6 lg:gap-9 h-full"
          >
            {PRIMARY_NAV_CATEGORIES.map((cat) => {
              const isActive = activeGroup === cat.key;
              return (
                <Link
                  key={cat.key}
                  href={cat.defaultHref}
                  className={cn(
                    "relative h-full inline-flex items-center font-sans font-medium text-[14px] tracking-[0.005em] transition-colors whitespace-nowrap",
                    isActive
                      ? "text-[#30251F]"
                      : "text-[#75675A] hover:text-[#30251F]"
                  )}
                >
                  <span>{cat.label}</span>
                  <span
                    className={cn(
                      "absolute inset-x-0 bottom-0 h-[2px] transition-all duration-200",
                      isActive ? "bg-[#A77B55] opacity-100" : "bg-transparent opacity-0"
                    )}
                  />
                </Link>
              );
            })}
          </nav>

          {/* RIGHT: Universal Search, Notifications & Profile Menu */}
          <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
            {/* Universal Search (Cmd+K / Ctrl+K) */}
            <button
              type="button"
              onClick={onOpenSearch}
              className="inline-flex items-center gap-2 px-2.5 sm:px-3 py-1.5 rounded-full border border-[#D5C5AA] bg-[#FFFCF5] text-xs text-[#75675A] hover:text-[#30251F] hover:border-[#A77B55] transition-colors cursor-pointer"
              aria-label="Search destinations, features, and trips"
            >
              <Search className="h-3.5 w-3.5 text-[#A77B55]" />
              <span className="hidden lg:inline text-[13px]">Search…</span>
              <kbd className="hidden sm:inline-block text-[10px] font-mono text-[#75675A] bg-[#F1EBDD] border border-[#D5C5AA] rounded px-1.5 py-0.5 leading-none">
                {isWindowsOrLinux ? "Ctrl+K" : "⌘K"}
              </kbd>
            </button>

            {/* Notifications Popover */}
            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setAccountOpen(false);
                }}
                className={cn(
                  "p-2 rounded-full border transition-colors relative cursor-pointer",
                  notifOpen || pathname.startsWith("/notifications")
                    ? "border-[#A77B55] bg-[#F1EBDD] text-[#30251F]"
                    : "border-[#D5C5AA] bg-[#FFFCF5] text-[#75675A] hover:text-[#30251F] hover:bg-[#F1EBDD]"
                )}
                aria-label="Notifications"
                aria-expanded={notifOpen}
              >
                <Bell className="h-4 w-4" />
                <span
                  className={cn(
                    "absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full",
                    alertsCount > 0 ? "bg-[#8F4133]" : "bg-[#A77B55]"
                  )}
                />
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-[#D5C5AA] bg-[#FFFCF5] shadow-[0_14px_38px_rgba(48,37,31,0.14)] p-4 z-50 accordion-enter">
                  <div className="flex items-center justify-between pb-2.5 border-b border-[#D5C5AA]/75">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#A77B55]">
                      Intelligence Feed
                    </p>
                    <Link
                      href="/notifications"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                    >
                      View all →
                    </Link>
                  </div>
                  <div className="pt-3 space-y-2.5 text-xs text-[#30251F]">
                    <Link
                      href="/intelligence?view=memory"
                      onClick={() => setNotifOpen(false)}
                      className="block p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 hover:border-[#A77B55] transition-colors"
                    >
                      <div className="flex items-center justify-between">
                        <p className="font-semibold">Hindsight Memory Engine</p>
                        <span
                          className={cn(
                            "h-2 w-2 rounded-full",
                            hindsightMode === "live_hindsight" ? "bg-[#777A60]" : "bg-[#A77B55]"
                          )}
                        />
                      </div>
                      <p className="text-[#75675A] mt-0.5">
                        {hindsightMode === "live_hindsight"
                          ? "Connected to Vectorize Hindsight Cloud."
                          : "Structured Local Demo Adapter active."}
                      </p>
                    </Link>

                    <Link
                      href="/rescue"
                      onClick={() => setNotifOpen(false)}
                      className="block p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 hover:border-[#A77B55] transition-colors"
                    >
                      <p className="font-semibold">
                        {alertsCount > 0
                          ? `${alertsCount} Active Disruption Alert${alertsCount > 1 ? "s" : ""}`
                          : "Disruption & Route Monitors"}
                      </p>
                      <p className="text-[#75675A] mt-0.5">
                        {alertsCount > 0
                          ? "Open Rescue Centre to compare recovery plans."
                          : "Inspect buffers, delays, or simulated disruptions."}
                      </p>
                    </Link>
                  </div>
                </div>
              )}
            </div>

            {/* Profile / Account Menu */}
            {isAuthed ? (
              <div ref={accountRef} className="relative pl-1.5 border-l border-[#E6DDCF]">
                <button
                  type="button"
                  onClick={() => {
                    setAccountOpen((v) => !v);
                    setNotifOpen(false);
                  }}
                  className={cn(
                    "flex items-center gap-2 px-1.5 py-1 rounded-full transition-colors cursor-pointer",
                    accountOpen || activeGroup === "account"
                      ? "bg-[#F1EBDD]"
                      : "hover:bg-[#F1EBDD]"
                  )}
                  aria-label="Open account menu"
                  aria-expanded={accountOpen}
                >
                  <div className="h-7 w-7 rounded-full bg-[#30251F] text-[#F8F4EA] text-[11px] font-medium flex items-center justify-center tracking-wide shrink-0">
                    {userName.slice(0, 2).toUpperCase()}
                  </div>
                  <div className="hidden xl:block text-left pr-0.5">
                    <p className="text-xs font-medium text-[#30251F] leading-tight">
                      {userName}
                    </p>
                  </div>
                  <ChevronDown className="hidden sm:block h-3.5 w-3.5 text-[#75675A]" />
                </button>

                {accountOpen && (
                  <div className="absolute right-0 mt-2 w-60 rounded-2xl border border-[#E6DDCF] bg-[#FFFCF5] shadow-[0_14px_38px_rgba(48,37,31,0.14)] py-2 z-50 accordion-enter text-xs">
                    <div className="px-4 py-2.5 border-b border-[#E6DDCF]">
                      <p className="font-medium text-[#30251F] truncate">{userName}</p>
                      <p className="text-[11px] text-[#75675A] mt-0.5">Home Base · {homeCity}</p>
                    </div>
                    <div className="py-1.5">
                      <Link
                        href="/dashboard"
                        onClick={() => setAccountOpen(false)}
                        className="flex items-center gap-2.5 px-4 py-2 text-[#30251F] hover:bg-[#F8F4EA] transition-colors"
                      >
                        <LayoutDashboard className="h-3.5 w-3.5 text-[#A77B55]" />
                        <span>Journal Overview</span>
                      </Link>
                      <Link
                        href="/settings"
                        onClick={() => setAccountOpen(false)}
                        className="flex items-center gap-2.5 px-4 py-2 text-[#30251F] hover:bg-[#F8F4EA] transition-colors"
                      >
                        <UserIcon className="h-3.5 w-3.5 text-[#A77B55]" />
                        <span>Profile</span>
                      </Link>
                      <Link
                        href="/settings?tab=preferences"
                        onClick={() => setAccountOpen(false)}
                        className="flex items-center gap-2.5 px-4 py-2 text-[#30251F] hover:bg-[#F8F4EA] transition-colors"
                      >
                        <SlidersHorizontal className="h-3.5 w-3.5 text-[#A77B55]" />
                        <span>Travel Preferences</span>
                      </Link>
                      <Link
                        href="/settings?tab=settings"
                        onClick={() => setAccountOpen(false)}
                        className="flex items-center gap-2.5 px-4 py-2 text-[#30251F] hover:bg-[#F8F4EA] transition-colors"
                      >
                        <Settings className="h-3.5 w-3.5 text-[#A77B55]" />
                        <span>Settings &amp; Integrations</span>
                      </Link>
                    </div>
                    <div className="pt-1.5 border-t border-[#E6DDCF]">
                      <button
                        type="button"
                        onClick={() => {
                          setAccountOpen(false);
                          onLogout();
                        }}
                        className="w-full flex items-center gap-2.5 px-4 py-2 text-[#8F4133] hover:bg-[#F8EAE6] transition-colors cursor-pointer text-left"
                      >
                        <LogOut className="h-3.5 w-3.5" />
                        <span>Sign Out</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <Link
                href="/auth"
                className="px-3.5 py-1.5 rounded-full bg-[#30251F] text-[#F8F4EA] text-xs font-medium hover:bg-[#241B16] transition-colors"
              >
                Sign In
              </Link>
            )}

            {/* Mobile Hamburger Button */}
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="md:hidden p-2 rounded-full border border-[#E6DDCF] bg-[#FFFCF5] text-[#30251F] hover:bg-[#F1EBDD] cursor-pointer"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Full-Height Editorial Navigation Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex justify-end">
          <div
            className="fixed inset-0 bg-[#241B16]/45 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 w-80 max-w-[88vw] h-full bg-[#F8F4EA] border-l border-[#E6DDCF] flex flex-col">
            <div className="px-5 h-14 border-b border-[#E6DDCF] flex items-center justify-between bg-[#F1EBDD]/70">
              <Link
                href="/dashboard"
                onClick={() => setMobileOpen(false)}
                className="font-editorial text-2xl text-[#30251F]"
              >
                tripmind
              </Link>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="p-1.5 rounded-full hover:bg-[#E6DDCF]/60 text-[#30251F] cursor-pointer"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-5 py-5 space-y-6 text-sm">
              <div>
                <Link
                  href="/dashboard"
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    "flex items-center justify-between py-2 border-b border-[#E6DDCF]/70 font-medium",
                    pathname === "/dashboard" ? "text-[#A77B55]" : "text-[#30251F]"
                  )}
                >
                  <span>Journal Overview</span>
                  <LayoutDashboard className="h-4 w-4 text-[#A77B55]" />
                </Link>
              </div>

              {PRIMARY_NAV_CATEGORIES.map((cat) => (
                <div key={cat.key} className="space-y-2">
                  <p className="text-[10px] font-medium uppercase tracking-[0.18em] text-[#9A8C7F]">
                    {cat.label}
                  </p>
                  <div className="space-y-1 pl-2 border-l border-[#E6DDCF]">
                    {cat.items.map((item) => {
                      const active = isSecondaryItemActive(item, pathname, searchParams);
                      return (
                        <Link
                          key={item.id}
                          href={item.href}
                          onClick={() => setMobileOpen(false)}
                          className={cn(
                            "block py-1.5 pl-3 text-[13px] transition-colors",
                            active
                              ? "text-[#30251F] font-medium border-l-2 border-[#A77B55] -ml-[1px]"
                              : "text-[#75675A] hover:text-[#30251F]"
                          )}
                        >
                          {item.label}
                        </Link>
                      );
                    })}
                  </div>
                </div>
              ))}

              <div className="space-y-2 pt-2 border-t border-[#E6DDCF]">
                <p className="text-[10px] font-medium uppercase tracking-[0.18em] text-[#9A8C7F]">
                  Account &amp; Alerts
                </p>
                <div className="space-y-1">
                  <Link
                    href="/notifications"
                    onClick={() => setMobileOpen(false)}
                    className="block py-1.5 text-[13px] text-[#75675A] hover:text-[#30251F]"
                  >
                    Notifications &amp; Feed
                  </Link>
                  {ACCOUNT_NAV_ITEMS.map((item) => (
                    <Link
                      key={item.id}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className="block py-1.5 text-[13px] text-[#75675A] hover:text-[#30251F]"
                    >
                      {item.label}
                    </Link>
                  ))}
                </div>
                {isAuthed && (
                  <button
                    type="button"
                    onClick={() => {
                      setMobileOpen(false);
                      onLogout();
                    }}
                    className="mt-2 inline-flex items-center gap-2 text-xs font-medium text-[#8F4133] pt-2 cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5" /> Sign Out
                  </button>
                )}
              </div>
            </div>
          </aside>
        </div>
      )}
    </>
  );
}

export function AppShell({
  title,
  subtitle,
  children,
  requireAuth = false,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  requireAuth?: boolean;
}) {
  const router = useRouter();
  const [userName, setUserName] = useState<string>("Guest Traveller");
  const [homeCity, setHomeCity] = useState<string>("Hyderabad");
  const [isAuthed, setIsAuthed] = useState<boolean>(false);
  const [hindsightMode, setHindsightMode] = useState<string>("demo_memory");
  const [commandOpen, setCommandOpen] = useState(false);
  const [isWindowsOrLinux, setIsWindowsOrLinux] = useState(false);

  useEffect(() => {
    setIsWindowsOrLinux(
      typeof navigator !== "undefined" &&
        !navigator.userAgent.toLowerCase().includes("mac")
    );

    const token = getToken();
    const stored = getStoredUser<{ name?: string; home_city?: string }>();
    if (token && stored) {
      setIsAuthed(true);
      setUserName(stored.name || "Traveller");
      setHomeCity(stored.home_city || "Hyderabad");
    } else if (requireAuth) {
      router.push("/auth");
    }

    apiRequest<{ hindsight_mode?: string }>("/api/integrations/status", {
      auth: false,
    })
      .then((res) => {
        if (res.hindsight_mode) setHindsightMode(res.hindsight_mode);
      })
      .catch(() => {});
  }, [requireAuth, router]);

  // Global Cmd+K (macOS) / Ctrl+K (Windows/Linux) shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleLogout = () => {
    clearAuthSession();
    router.push("/auth");
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F8F4EA] text-[#30251F]">
      <Suspense
        fallback={
          <header className="sticky top-0 z-40 w-full h-14 bg-[#F8F4EA]/95 border-b border-[#E6DDCF]" />
        }
      >
        <HybridNavContent
          userName={userName}
          homeCity={homeCity}
          isAuthed={isAuthed}
          hindsightMode={hindsightMode}
          isWindowsOrLinux={isWindowsOrLinux}
          onOpenSearch={() => setCommandOpen(true)}
          onLogout={handleLogout}
        />
      </Suspense>

      <main className="flex-1 w-full max-w-[1380px] mx-auto px-4 sm:px-6 lg:px-10 pt-7 pb-10 sm:pt-9 sm:pb-12 editorial-enter">
        <div className="mb-7 sm:mb-8 border-b border-[#D5C5AA]/85">
          <div className="flex flex-wrap items-end justify-between gap-4 pb-4">
            <div className="min-w-0 max-w-3xl">
              <h1 className="type-page-title text-[#30251F]">
                {title}
              </h1>
              {subtitle && (
                <p className="text-[14px] text-[#75675A] mt-2 leading-relaxed">
                  {subtitle}
                </p>
              )}
            </div>
            <span className="hidden lg:inline-flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.14em] text-[#75675A]">
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  hindsightMode === "live_hindsight" ? "bg-[#777A60]" : "bg-[#A77B55]"
                )}
              />
              {hindsightMode === "live_hindsight"
                ? "Hindsight Active"
                : "Demo Memory"}
            </span>
          </div>

          <Suspense fallback={null}>
            <InlineEditorialTabs />
          </Suspense>
        </div>

        {children}
      </main>

      <GlobalCommandPalette
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
      />
    </div>
  );
}
