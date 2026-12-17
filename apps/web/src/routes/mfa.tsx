import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { AuthLayout } from '@/components/layout/auth-layout'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { homeFor, meQuery, type Me } from '@/features/auth/session'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

/** Login step 2 (DEC-033): TOTP verification, or mandatory first-time setup. */
export const Route = createFileRoute('/mfa')({
  validateSearch: z.object({ setup: z.boolean().optional().catch(false) }),
  component: MfaPage,
})

function useFinish() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  return async (user: Me | null | undefined) => {
    // The cache still holds the pre-login "anonymous" answer: replace it, never just invalidate.
    if (user) queryClient.setQueryData(meQuery.queryKey, user)
    const me = user ?? (await queryClient.fetchQuery({ ...meQuery, staleTime: 0 }))
    await navigate({ to: me ? homeFor(me) : '/login' })
  }
}

function MfaPage() {
  const { setup } = Route.useSearch()
  return setup ? <MfaSetup /> : <MfaVerify />
}

function expired(err: unknown) {
  return err instanceof ApiError && err.status === 401 && err.code !== 'invalid_totp'
}

function MfaVerify() {
  const { t } = useTranslation()
  const finish = useFinish()
  const [mode, setMode] = useState<'totp' | 'recovery'>('totp')
  const [value, setValue] = useState('')
  const mutation = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/auth/mfa/verify', {
          body: mode === 'totp' ? { totp: value.replace(/\s/g, '') } : { recovery_code: value.trim() },
        }),
      ),
    onSuccess: (r) => finish(r.user),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (value.trim()) mutation.mutate()
  }
  return (
    <AuthLayout title={t('auth.mfa.title')} intro={mode === 'totp' ? t('auth.mfa.intro') : undefined}>
      {mutation.isError ? (
        <Alert tone="error">{expired(mutation.error) ? t('auth.mfa.expired') : errorMessage(mutation.error, t)}</Alert>
      ) : null}
      {expired(mutation.error) ? (
        <Button asChild variant="secondary">
          <Link to="/login">{t('auth.login.submit')}</Link>
        </Button>
      ) : (
        <form noValidate onSubmit={submit} className="flex flex-col gap-4">
          {mode === 'totp' ? (
            <TextField
              key="totp"
              label={t('auth.mfa.code')}
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              pattern="[0-9]*"
              className="[&_input]:font-mono [&_input]:text-xl [&_input]:tracking-[0.4em]"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              autoFocus
            />
          ) : (
            <TextField
              key="recovery"
              label={t('auth.mfa.recovery')}
              autoComplete="off"
              autoCapitalize="none"
              className="[&_input]:font-mono"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              autoFocus
            />
          )}
          <Button type="submit" size="lg" loading={mutation.isPending}>
            {t('auth.mfa.submit')}
          </Button>
          <Button
            type="button"
            variant="link"
            className="self-start"
            onClick={() => {
              setMode(mode === 'totp' ? 'recovery' : 'totp')
              setValue('')
              mutation.reset()
            }}
          >
            {mode === 'totp' ? t('auth.mfa.useRecovery') : t('auth.mfa.useTotp')}
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}

function MfaSetup() {
  const { t } = useTranslation()
  const finish = useFinish()
  const [code, setCode] = useState('')
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null)
  const secret = useQuery({
    queryKey: ['mfa-setup'],
    queryFn: async () => {
      const data = await unwrap(api.POST('/api/v1/auth/mfa/setup'))
      return { ...data, qr: await (await import('qrcode')).toDataURL(data.otpauth_uri, { margin: 1, width: 220 }) }
    },
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  })
  const enable = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/auth/mfa/enable', { body: { totp: code.replace(/\s/g, '') } })),
    onSuccess: (r) => setRecoveryCodes(r.recovery_codes),
  })

  if (recoveryCodes) {
    return (
      <AuthLayout title={t('auth.mfa.codesTitle')} intro={t('auth.mfa.codesIntro')}>
        <ul className="bg-sunken grid grid-cols-2 gap-2 rounded-[var(--radius-md)] p-4 font-mono text-base">
          {recoveryCodes.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-3">
          <Button
            variant="secondary"
            onClick={() =>
              void navigator.clipboard
                .writeText(recoveryCodes.join('\n'))
                .then(() => toast.success(t('auth.mfa.copied')))
                .catch(() => toast.error(t('errors.generic')))
            }
          >
            {t('auth.mfa.copy')}
          </Button>
          <Button onClick={() => void finish(null)}>{t('auth.mfa.continue')}</Button>
        </div>
      </AuthLayout>
    )
  }

  const failed = secret.error ?? enable.error
  return (
    <AuthLayout title={t('auth.mfa.setupTitle')} intro={t('auth.mfa.setupIntro')}>
      {failed ? <Alert tone="error">{expired(failed) ? t('auth.mfa.expired') : errorMessage(failed, t)}</Alert> : null}
      {expired(secret.error) ? (
        <Button asChild variant="secondary">
          <Link to="/login">{t('auth.login.submit')}</Link>
        </Button>
      ) : (
        <>
          {secret.data ? (
            <div className="flex flex-col items-start gap-3">
              <img src={secret.data.qr} alt={t('auth.mfa.qrAlt')} width={220} height={220} className="rounded-[var(--radius-md)] bg-white p-2" />
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">{t('auth.mfa.manual')}</summary>
                <code className="bg-sunken mt-2 block rounded-[var(--radius-sm)] p-2 font-mono break-all">{secret.data.secret}</code>
              </details>
            </div>
          ) : (
            !secret.isError && <Skeleton className="size-[220px]" />
          )}
          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault()
              if (code.trim()) enable.mutate()
            }}
            className="flex flex-col gap-4"
          >
            <TextField
              label={t('auth.mfa.code')}
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              className="[&_input]:font-mono [&_input]:text-xl [&_input]:tracking-[0.4em]"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            <Button type="submit" size="lg" loading={enable.isPending} disabled={!secret.data}>
              {t('auth.mfa.enable')}
            </Button>
          </form>
        </>
      )}
    </AuthLayout>
  )
}
