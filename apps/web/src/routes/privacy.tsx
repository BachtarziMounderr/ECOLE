import { createFileRoute, Link } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { Logo } from '@/components/brand/logo'
import { ThemeToggle } from '@/components/layout/theme-toggle'
import { Alert } from '@/components/ui/alert'

/**
 * Privacy policy (REQ-PRIV-006, loi 18-07, DEC-081). Public page. Its version is
 * PRIVACY_POLICY_VERSION (apps/api/app/core/legal.py): bump both together, the accepted version is
 * stored at signup. Draft to be validated by a lawyer before production (REQ-PRIV-005).
 */
export const Route = createFileRoute('/privacy')({ component: Privacy })

const SECTIONS = ['controller', 'data', 'purposes', 'ai', 'access', 'retention', 'rights', 'security', 'transfers'] as const

function Privacy() {
  const { t } = useTranslation()
  return (
    <div className="min-h-dvh">
      <header className="border-line flex items-center justify-between border-b px-5 py-3 sm:px-10">
        <Link to="/" aria-label={t('app.name')}>
          <Logo />
        </Link>
        <ThemeToggle />
      </header>
      <main id="main" className="mx-auto flex max-w-3xl flex-col gap-8 px-5 py-10 sm:px-10">
        <div className="flex flex-col gap-2">
          <h1 className="font-display text-3xl font-semibold tracking-tight">{t('privacy.title')}</h1>
          <p className="text-muted">{t('privacy.version', { date: '20/12/2026' })}</p>
        </div>
        <Alert tone="info">{t('privacy.draft')}</Alert>
        <p>{t('privacy.intro')}</p>
        {SECTIONS.map((key) => (
          <section key={key} aria-labelledby={`privacy-${key}`} className="flex flex-col gap-2">
            <h2 id={`privacy-${key}`} className="font-display text-xl font-semibold">
              {t(`privacy.${key}.title`)}
            </h2>
            {(t(`privacy.${key}.body`, { returnObjects: true }) as string[]).map((line) => (
              <p key={line} className="leading-relaxed">
                {line}
              </p>
            ))}
          </section>
        ))}
        <p>
          <Link to="/login" className="text-primary font-medium underline-offset-4 hover:underline">
            {t('privacy.back')}
          </Link>
        </p>
      </main>
    </div>
  )
}
