import { Link, useRouterState } from "@tanstack/react-router";
import { ACCOUNT_PATH } from "@/features/account/page";
import type { LucideIcon } from "lucide-react";
import { LogOut } from "lucide-react";
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import type { Me, Role } from "@/features/auth/session";
import { useLogout } from "@/features/auth/use-logout";
import { NotificationBell } from "@/features/notifications/bell";
import { OfflineStatus } from "@/features/offline/status";
import { cn } from "@/lib/cn";
import { offlineDb } from "@/lib/offline/db";
import { useOnline, usePendingCount } from "@/lib/offline/hooks";
import { flush } from "@/lib/offline/sync";
import { useSchoolTheme } from "@/lib/school-theme";

export interface NavItem {
  label: string;
  icon: LucideIcon;
  /** Absent = feature not delivered yet: rendered visibly disabled, never a dead link. */
  to?: string;
  /** Works without a connection; otherwise disabled while offline ("Nécessite une connexion"). */
  offlineReady?: boolean;
}

/** pill: header band (desktop, and staff on mobile) · tab: student bottom tab bar on mobile. */
type Tone = "pill" | "tab";

/** Spaces' home pages: the welcome photo runs under the header band. */
const HOMES = new Set(["/app", "/teach", "/school", "/platform"]);

/** Same width and gutters as the header, for every page of a space. */
export const PAGE_CONTAINER =
  "mx-auto w-full max-w-[1360px] px-[clamp(16px,2.8vw,40px)]";

/** Icon buttons of the header band: white on the school colour. */
const ON_ACCENT = "text-white hover:bg-white/15 hover:text-white";

function NavEntry({
  item,
  tone,
  online,
}: {
  item: NavItem;
  tone: Tone;
  online: boolean;
}) {
  const { t } = useTranslation();
  const unavailable = !item.to || (!online && !item.offlineReady);
  const reason = item.to ? t("offline.needsConnection") : t("nav.soonLong");
  const tag = item.to ? t("offline.offlineTag") : t("nav.soon");
  const Icon = item.icon;
  const compact = tone === "tab";
  const base = compact
    ? "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 px-1 text-[0.7rem] font-semibold"
    : "flex h-11 items-center gap-2 rounded-full px-4 text-[0.9375rem] font-semibold whitespace-nowrap";
  if (unavailable || !item.to) {
    return (
      <li className={compact ? "flex flex-1" : undefined}>
        <span
          aria-disabled="true"
          title={reason}
          className={cn(
            base,
            "cursor-not-allowed",
            compact ? "text-muted/70" : "text-white/65",
          )}
        >
          {compact ? <Icon aria-hidden="true" className="size-5 shrink-0" /> : null}
          <span className={compact ? "leading-tight" : undefined}>
            {item.label}
            <span className="sr-only"> — {reason}</span>
          </span>
          {compact ? null : (
            <span
              aria-hidden="true"
              className="rounded-full bg-white/15 px-2 py-0.5 text-xs font-medium"
            >
              {tag}
            </span>
          )}
        </span>
      </li>
    );
  }
  return (
    <li className={compact ? "flex flex-1" : undefined}>
      <Link
        to={item.to}
        // The space's home is active only on itself; other entries also cover their sub-pages.
        activeOptions={{ exact: item.to.split("/").length <= 2 }}
        className={cn(
          base,
          compact
            ? "text-fg data-[status=active]:text-primary"
            : "text-white transition-colors hover:bg-white/15 data-[status=active]:bg-white data-[status=active]:text-[rgb(18_25_29)]",
        )}
      >
        {compact ? <Icon aria-hidden="true" className="size-5 shrink-0" /> : null}
        <span>{item.label}</span>
      </Link>
    </li>
  );
}

function initials(me: Me): string {
  return `${me.first_name.charAt(0)}${me.last_name.charAt(0)}`.toUpperCase() || "?";
}

export function AppShell({
  me,
  nav,
  variant,
  children,
}: {
  me: Me;
  nav: NavItem[];
  /** student: bottom tab bar on mobile; staff: navigation kept in the header band on mobile. */
  variant: "student" | "staff";
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const logout = useLogout();
  const online = useOnline();
  const pending = usePendingCount();
  const [confirmLogout, setConfirmLogout] = useState(false);
  const isStudent = me.role === "student";
  const db = offlineDb();
  const theme = useSchoolTheme(me);
  const pathname = useRouterState({ select: (s) => s.location.pathname.replace(/\/$/, "") });
  const home = HOMES.has(pathname);
  const band = useRef<HTMLElement>(null);
  // The band's height lets a home page slide its welcome photo underneath (--band-h).
  useLayoutEffect(() => {
    const node = band.current;
    if (!node || typeof ResizeObserver === "undefined") return;
    const root = document.documentElement;
    const observer = new ResizeObserver(() => root.style.setProperty("--band-h", `${node.offsetHeight}px`));
    observer.observe(node);
    return () => {
      observer.disconnect();
      root.style.removeProperty("--band-h");
    };
  }, []);
  function requestLogout() {
    if (pending > 0) setConfirmLogout(true);
    else logout.mutate();
  }
  const fullName = `${me.first_name} ${me.last_name}`.trim();
  const accountLabel = `${fullName} · ${t("nav.account")}`;
  return (
    <div className="bg-bg flex min-h-dvh flex-col">
      <header
        ref={band}
        className={cn("relative z-20 text-white", home ? "bg-transparent" : "bg-accent")}
      >
        <div className={cn(PAGE_CONTAINER, "flex flex-wrap items-center gap-x-7 gap-y-3 py-4 md:py-6")}>
          <div className="flex min-w-0 items-center gap-3">
            <Link to="/" aria-label={t("app.name")} className="flex min-h-11 items-center rounded-[var(--radius-sm)]">
              <Logo onAccent />
            </Link>
            {theme.name ? (
              <p className="hidden max-w-56 truncate border-s border-white/30 ps-3 text-sm font-semibold text-white/90 lg:block">
                {theme.name}
              </p>
            ) : null}
          </div>
          <nav
            aria-label={t("nav.main")}
            className={cn("order-last w-full md:order-none md:w-auto md:flex-[1_1_520px]", variant === "student" && "hidden md:block")}
          >
            <ul className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1 md:flex-wrap md:overflow-visible md:pb-0 [&_li]:shrink-0">
              {nav.map((item) => (
                <NavEntry key={item.label} item={item} tone="pill" online={online} />
              ))}
            </ul>
          </nav>
          <div className="ms-auto flex items-center gap-1 rounded-full bg-[color-mix(in_oklab,var(--school-accent)_82%,transparent)] p-1 ps-2 sm:ps-3">
            {isStudent ? <OfflineStatus onAccent /> : null}
            <NotificationBell role={me.role as Role} enabled={online} className={ON_ACCENT} />
            <ThemeToggle className={ON_ACCENT} />
            <Button
              variant="ghost"
              size="icon"
              className={ON_ACCENT}
              onClick={requestLogout}
              loading={logout.isPending}
              aria-label={t("auth.logout")}
              title={t("auth.logout")}
            >
              {logout.isPending ? null : <LogOut />}
            </Button>
            {/* The initials open the account settings (REQ-AUTH-011); offline they need a connection. */}
            {online ? (
              <Link
                to={ACCOUNT_PATH[me.role as Role]}
                aria-label={accountLabel}
                title={`${accountLabel} (${t(`roles.${me.role}`)})`}
                className="bg-highlight text-highlight-fg grid size-11 place-items-center rounded-full text-[0.9375rem] font-bold motion-safe:transition-transform motion-safe:hover:-translate-y-0.5"
              >
                <span aria-hidden="true">{initials(me)}</span>
              </Link>
            ) : (
              <span
                aria-label={`${fullName} — ${t("offline.needsConnection")}`}
                role="img"
                className="bg-highlight/70 text-highlight-fg grid size-11 place-items-center rounded-full text-[0.9375rem] font-bold"
              >
                <span aria-hidden="true">{initials(me)}</span>
              </span>
            )}
          </div>
        </div>
      </header>
      <main
        id="main"
        className={cn(
          "flex-1",
          home ? "pb-16" : cn(PAGE_CONTAINER, "py-8 md:py-12"),
          variant === "student" && "pb-28 md:pb-16",
        )}
      >
        {isStudent && !online ? (
          <Alert tone="info" className={cn("mb-6 max-w-3xl", home && cn(PAGE_CONTAINER, "mt-6"))}>
            {t("offline.banner")}
          </Alert>
        ) : null}
        {children}
      </main>
      <Dialog
        open={confirmLogout}
        onOpenChange={setConfirmLogout}
        title={t("offline.logoutTitle")}
        description={t("offline.logoutBody", { count: pending })}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmLogout(false)}>
              {t("common.cancel")}
            </Button>
            <Button
              variant="secondary"
              disabled={!online || !db}
              onClick={() => {
                if (db) void flush(db).catch(() => undefined);
                setConfirmLogout(false);
              }}
            >
              {t("offline.syncNow")}
            </Button>
            <Button variant="danger" loading={logout.isPending} onClick={() => logout.mutate()}>
              {t("offline.logoutAnyway")}
            </Button>
          </>
        }
      />
      {variant === "student" ? (
        <nav
          aria-label={t("nav.main")}
          className="border-line bg-surface fixed inset-x-0 bottom-0 z-30 border-t pb-[env(safe-area-inset-bottom)] md:hidden"
        >
          <ul className="flex">
            {nav.map((item) => (
              <NavEntry key={item.label} item={item} tone="tab" online={online} />
            ))}
          </ul>
        </nav>
      ) : null}
    </div>
  );
}

export function EmptySpace({ title, body }: { title: string; body: string }) {
  return (
    <section className="border-line-strong flex max-w-2xl flex-col gap-2 rounded-[var(--radius-lg)] border border-dashed p-7">
      <h2 className="font-display text-xl font-semibold">{title}</h2>
      <p className="text-muted">{body}</p>
    </section>
  );
}
