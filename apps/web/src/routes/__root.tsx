import type { QueryClient } from '@tanstack/react-query'
import { createRootRouteWithContext, Link, Outlet } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { Toaster } from 'sonner'
import { buttonVariants } from '@/components/ui/button'

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: Root,
  notFoundComponent: NotFound,
  errorComponent: ErrorScreen,
})

function Root() {
  const { t } = useTranslation()
  return (
    <>
      <a
        href="#main"
        className="bg-primary text-primary-fg sr-only z-50 rounded-[var(--radius-sm)] px-4 py-2 focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        {t('app.skipToContent')}
      </a>
      <Outlet />
      <Toaster position="top-center" richColors closeButton />
    </>
  )
}

function NotFound() {
  const { t } = useTranslation()
  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="font-display text-3xl font-semibold">{t('notFound.title')}</h1>
      <p className="text-muted">{t('notFound.body')}</p>
      <Link to="/" className={buttonVariants({ variant: 'secondary' })}>
        {t('notFound.back')}
      </Link>
    </main>
  )
}

function ErrorScreen() {
  const { t } = useTranslation()
  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="font-display text-3xl font-semibold">{t('crash.title')}</h1>
      <p className="text-muted">{t('crash.body')}</p>
      <button type="button" onClick={() => window.location.reload()} className={buttonVariants()}>
        {t('crash.reload')}
      </button>
    </main>
  )
}
