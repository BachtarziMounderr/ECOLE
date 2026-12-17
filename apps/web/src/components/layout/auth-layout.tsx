import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { ForgettingCurve } from '@/components/brand/forgetting-curve'
import { Logo } from '@/components/brand/logo'
import { ThemeToggle } from '@/components/layout/theme-toggle'

export function AuthLayout({
  title,
  intro,
  children,
}: {
  title: string
  intro?: ReactNode
  children: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="bg-primary text-primary-fg dark:bg-[#1C1840] dark:[--color-primary-fg:rgb(243_241_250)] hidden flex-col justify-between p-10 lg:flex xl:p-14">
        <span className="font-display text-2xl font-semibold">Lingua AI</span>
        <div className="flex max-w-xl flex-col gap-8">
          <p className="font-display text-4xl leading-tight font-medium xl:text-5xl">
            {t('brand.promise')}
          </p>
          <ForgettingCurve />
        </div>
        <p className="text-primary-fg/75 max-w-md text-sm">{t('brand.footer')}</p>
      </aside>
      <main id="main" className="flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <span className="lg:invisible">
            <Logo />
          </span>
          <ThemeToggle />
        </div>
        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center gap-6 py-10">
          <div className="flex flex-col gap-2">
            <h1 className="font-display text-3xl font-semibold tracking-tight">{title}</h1>
            {intro ? <div className="text-muted">{intro}</div> : null}
          </div>
          {children}
        </div>
      </main>
    </div>
  )
}
