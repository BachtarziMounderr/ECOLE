import { Link } from "@tanstack/react-router";
import type { LucideIcon } from "lucide-react";
import { LogOut } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Logo, LogoMark } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Button } from "@/components/ui/button";
import type { Me } from "@/features/auth/session";
import { useLogout } from "@/features/auth/use-logout";
import { cn } from "@/lib/cn";

export interface NavItem {
  label: string;
  icon: LucideIcon;
  /** Absent = feature not delivered yet: rendered visibly disabled, never a dead link. */
  to?: string;
}

/** rail: ink sidebar (md+) · bar: staff top nav on mobile · tab: student bottom tab bar. */
type Tone = "rail" | "bar" | "tab";

function NavEntry({ item, tone }: { item: NavItem; tone: Tone }) {
  const { t } = useTranslation();
  const Icon = item.icon;
  const compact = tone === "tab";
  const base = compact
    ? "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 px-1 text-[0.7rem] font-medium"
    : "relative flex min-h-11 items-center gap-3 rounded-[var(--radius-md)] px-3 text-sm font-medium";
  if (!item.to) {
    return (
      <li className={compact ? "flex flex-1" : undefined}>
        <span
          aria-disabled="true"
          title={t("nav.soonLong")}
          className={cn(
            base,
            "cursor-not-allowed",
            tone === "rail" ? "text-sidebar-muted/80" : "text-muted/70",
          )}
        >
          <Icon aria-hidden="true" className="size-5 shrink-0" />
          <span className={compact ? "leading-tight" : "flex-1"}>
            {item.label}
            <span className="sr-only"> — {t("nav.soonLong")}</span>
          </span>
          {compact ? null : (
            <span
              aria-hidden="true"
              className={cn(
                "rounded-full px-2 py-0.5 text-xs",
                tone === "rail"
                  ? "text-sidebar-muted bg-white/10"
                  : "bg-sunken text-muted",
              )}
            >
              {t("nav.soon")}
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
          tone === "rail"
            ? [
                "text-sidebar-fg/85 hover:text-sidebar-fg hover:bg-white/8",
                "data-[status=active]:text-sidebar-fg data-[status=active]:bg-white/12",
                // Saffron marker on the active entry (logical side: RTL-ready).
                "data-[status=active]:before:bg-highlight before:absolute before:inset-y-2.5 before:start-0 before:w-1 before:rounded-full",
              ]
            : "text-fg hover:bg-sunken",
          tone === "tab" && "data-[status=active]:text-primary",
          tone === "bar" &&
            "data-[status=active]:bg-primary/10 data-[status=active]:text-primary",
        )}
      >
        <Icon aria-hidden="true" className="size-5 shrink-0" />
        <span>{item.label}</span>
      </Link>
    </li>
  );
}

export function AppShell({
  me,
  nav,
  variant,
  children,
}: {
  me: Me;
  nav: NavItem[];
  /** student: bottom tab bar on mobile; staff: sidebar from md upward, drawer-less top nav on mobile. */
  variant: "student" | "staff";
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const logout = useLogout();
  const context =
    me.school?.name ?? me.memberships.map((m) => m.school_name).join(", ");
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[16rem_minmax(0,1fr)]">
      {/* The column carries the ink so it runs the full page height; the rail itself stays in view. */}
      <div className="bg-sidebar hidden md:block">
        <aside className="text-sidebar-fg sticky top-0 flex h-dvh flex-col gap-8 p-4">
          <Link to="/" className="px-2 pt-2" aria-label={t("app.name")}>
            <Logo />
          </Link>
          <nav aria-label={t("nav.main")}>
            <ul className="flex flex-col gap-1">
              {nav.map((item) => (
                <NavEntry key={item.label} item={item} tone="rail" />
              ))}
            </ul>
          </nav>
          {context ? (
            <p className="text-sidebar-muted mt-auto border-t border-white/10 px-2 pt-4 text-xs leading-relaxed">
              {context}
            </p>
          ) : null}
        </aside>
      </div>
      <div className="flex min-h-dvh flex-col">
        <header className="border-line bg-surface/90 sticky top-0 z-10 flex items-center gap-3 border-b px-4 py-2 backdrop-blur md:px-8">
          <Link to="/" className="md:hidden" aria-label={t("app.name")}>
            <LogoMark />
          </Link>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold">
              {me.first_name} {me.last_name}
            </p>
            <p className="text-muted truncate text-xs">
              {t(`roles.${me.role}`)}
              {context ? ` · ${context}` : ""}
            </p>
          </div>
          <ThemeToggle />
          <Button
            variant="ghost"
            size="icon"
            onClick={() => logout.mutate()}
            loading={logout.isPending}
            aria-label={t("auth.logout")}
            title={t("auth.logout")}
          >
            {logout.isPending ? null : <LogOut />}
          </Button>
        </header>
        {variant === "staff" ? (
          <nav
            aria-label={t("nav.main")}
            className="border-line overflow-x-auto border-b md:hidden"
          >
            <ul className="flex gap-1 px-2 py-1 [&_li]:shrink-0">
              {nav.map((item) => (
                <NavEntry key={item.label} item={item} tone="bar" />
              ))}
            </ul>
          </nav>
        ) : null}
        <main
          id="main"
          className={cn(
            "flex-1 px-4 py-6 md:px-8 md:py-10",
            variant === "student" && "pb-24 md:pb-10",
          )}
        >
          {children}
        </main>
        {variant === "student" ? (
          <nav
            aria-label={t("nav.main")}
            className="border-line bg-surface fixed inset-x-0 bottom-0 z-10 border-t pb-[env(safe-area-inset-bottom)] md:hidden"
          >
            <ul className="flex">
              {nav.map((item) => (
                <NavEntry key={item.label} item={item} tone="tab" />
              ))}
            </ul>
          </nav>
        ) : null}
      </div>
    </div>
  );
}

export function EmptySpace({ title, body }: { title: string; body: string }) {
  return (
    <section className="border-line-strong flex max-w-2xl flex-col gap-2 rounded-[var(--radius-lg)] border border-dashed p-6">
      <h2 className="font-display text-xl font-semibold">{title}</h2>
      <p className="text-muted">{body}</p>
    </section>
  );
}
