import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { Bell, LogOut, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog } from '@/components/ui/dialog'
import { PasswordField, TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { clearSnapshot, meQuery, type Me, type Role } from '@/features/auth/session'
import { NOTIFICATIONS_PATH } from '@/features/notifications/notifications'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { deleteOfflineData } from '@/lib/offline/db'
import { useOnline } from '@/lib/offline/hooks'
import { disablePush } from '@/lib/push'

/** Account settings, the same page in every space (REQ-AUTH-011, REQ-PRIV-004, DEC-053). */
export const ACCOUNT_PATH = {
  student: '/app/account',
  teacher: '/teach/account',
  school_admin: '/school/account',
  super_admin: '/platform/account',
} as const satisfies Record<Role, string>

const card = 'border-line bg-surface flex max-w-xl flex-col gap-4 rounded-[var(--radius-md)] border p-5'

/** IANA zones known to the browser; the server checks the zone again. */
function timezoneOptions(current: string): string[] {
  const zones = typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : []
  return zones.includes(current) ? zones : [current, ...zones]
}

export function AccountPage({ me }: { me: Me }) {
  const { t } = useTranslation()
  const online = useOnline()
  return (
    <div className="flex flex-col gap-10">
      <PageHeader title={t('account.title')} description={t('account.description')} />
      {online ? null : <Alert tone="info" className="max-w-xl">{t('account.offline')}</Alert>}
      <ProfileSection me={me} disabled={!online} />
      <PasswordSection disabled={!online} />
      <Section title={t('account.notifications.title')} description={t('account.notifications.description')}>
        <div>
          <Button asChild variant="secondary">
            <Link to={NOTIFICATIONS_PATH[me.role as Role]}>
              <Bell /> {t('account.notifications.open')}
            </Link>
          </Button>
        </div>
      </Section>
      <DevicesSection disabled={!online} />
      {me.role === 'student' ? <DeleteSection me={me} disabled={!online} /> : null}
    </div>
  )
}

const profileSchema = z.object({
  first_name: z.string().trim().min(1, 'form.required').max(100),
  last_name: z.string().trim().min(1, 'form.required').max(100),
  timezone: z.string().min(1, 'form.required'),
})
type Profile = z.infer<typeof profileSchema>

function ProfileSection({ me, disabled }: { me: Me; disabled: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const form = useForm<Profile>({
    resolver: zodResolver(profileSchema),
    values: { first_name: me.first_name, last_name: me.last_name, timezone: me.timezone },
  })
  const save = useMutation({
    mutationFn: (v: Profile) => unwrap(api.PATCH('/api/v1/me', { body: v })),
    onSuccess: (user) => {
      queryClient.setQueryData(meQuery.queryKey, user)
      toast.success(t('common.saved'))
    },
  })
  const { errors, isDirty } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  return (
    <Section title={t('account.profile.title')}>
      <form noValidate onSubmit={form.handleSubmit((v) => save.mutate(v))} className={card}>
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('account.profile.firstName')} autoComplete="given-name" error={err(errors.first_name)} {...form.register('first_name')} />
          <TextField label={t('account.profile.lastName')} autoComplete="family-name" error={err(errors.last_name)} {...form.register('last_name')} />
        </div>
        <TextField label={t('account.profile.email')} value={me.email} readOnly disabled hint={t('account.profile.emailHint')} />
        <SelectField label={t('account.profile.timezone')} hint={t('account.profile.timezoneHint')} {...form.register('timezone')}>
          {timezoneOptions(me.timezone).map((zone) => (
            <option key={zone} value={zone}>
              {zone}
            </option>
          ))}
        </SelectField>
        {/* Only French is translated in the MVP (DEC-050): shown, clearly not selectable. */}
        <SelectField label={t('account.profile.locale')} hint={t('account.profile.localeHint')} value="fr" disabled onChange={() => undefined}>
          <option value="fr">{t('account.profile.french')}</option>
        </SelectField>
        <div>
          <Button type="submit" disabled={disabled || !isDirty} loading={save.isPending}>
            {t('common.save')}
          </Button>
        </div>
      </form>
    </Section>
  )
}

const passwordSchema = z
  .object({
    current: z.string().min(1, 'form.required'),
    password: z.string().min(10, 'errors.password_too_short').max(128, 'errors.password_too_long'),
    confirm: z.string().min(1, 'form.required'),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'form.passwordsDiffer' })
type Passwords = z.infer<typeof passwordSchema>

function PasswordSection({ disabled }: { disabled: boolean }) {
  const { t } = useTranslation()
  const form = useForm<Passwords>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current: '', password: '', confirm: '' },
  })
  const change = useMutation({
    mutationFn: (v: Passwords) =>
      unwrap(api.POST('/api/v1/auth/change-password', { body: { current_password: v.current, new_password: v.password } })),
    onSuccess: () => {
      form.reset()
      toast.success(t('account.password.changed'))
    },
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  return (
    <Section title={t('account.password.title')} description={t('account.password.description')}>
      <form noValidate onSubmit={form.handleSubmit((v) => change.mutate(v))} className={card}>
        {change.isError ? <Alert tone="error">{errorMessage(change.error, t)}</Alert> : null}
        <PasswordField label={t('account.password.current')} autoComplete="current-password" error={err(errors.current)} {...form.register('current')} />
        <PasswordField label={t('account.password.new')} autoComplete="new-password" hint={t('form.passwordHint')} error={err(errors.password)} {...form.register('password')} />
        <PasswordField label={t('account.password.confirm')} autoComplete="new-password" error={err(errors.confirm)} {...form.register('confirm')} />
        <div>
          <Button type="submit" disabled={disabled} loading={change.isPending}>
            {t('account.password.submit')}
          </Button>
        </div>
      </form>
    </Section>
  )
}

function DevicesSection({ disabled }: { disabled: boolean }) {
  const { t } = useTranslation()
  const [confirm, setConfirm] = useState(false)
  const others = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/auth/logout-others')),
    onSuccess: () => {
      setConfirm(false)
      toast.success(t('account.devices.done'))
    },
    onError: (e) => {
      setConfirm(false)
      toast.error(errorMessage(e, t))
    },
  })
  return (
    <Section title={t('account.devices.title')} description={t('account.devices.description')}>
      <div>
        <Button variant="secondary" disabled={disabled} onClick={() => setConfirm(true)}>
          <LogOut /> {t('account.devices.action')}
        </Button>
      </div>
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('account.devices.confirmTitle')}
        description={t('account.devices.confirmBody')}
        confirmLabel={t('account.devices.action')}
        loading={others.isPending}
        onConfirm={() => others.mutate()}
      />
    </Section>
  )
}

function DeleteSection({ me, disabled }: { me: Me; disabled: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const remove = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/me/delete-account', { body: { password } })),
    onSuccess: async () => {
      // Only once deleted: a wrong password must not silently turn this device's pushes off.
      await disablePush()
      clearSnapshot()
      await deleteOfflineData(me.id).catch(() => undefined)
      queryClient.clear()
      await navigate({ to: '/login', search: { notice: 'accountDeleted' } })
    },
  })
  function close(next: boolean) {
    setOpen(next)
    if (!next) {
      setPassword('')
      remove.reset()
    }
  }
  return (
    <Section title={t('account.delete.title')} description={t('account.delete.description')}>
      <div>
        <Button variant="danger" disabled={disabled} onClick={() => setOpen(true)}>
          <Trash2 /> {t('account.delete.action')}
        </Button>
      </div>
      <Dialog
        open={open}
        onOpenChange={close}
        title={t('account.delete.confirmTitle')}
        description={t('account.delete.confirmBody')}
        footer={
          <>
            <Button variant="secondary" onClick={() => close(false)}>
              {t('common.cancel')}
            </Button>
            <Button variant="danger" form="delete-account" type="submit" loading={remove.isPending} disabled={!password}>
              {t('account.delete.confirm')}
            </Button>
          </>
        }
      >
        <form
          id="delete-account"
          noValidate
          onSubmit={(e) => {
            e.preventDefault()
            if (password) remove.mutate()
          }}
          className="flex flex-col gap-3"
        >
          {remove.isError ? <Alert tone="error">{errorMessage(remove.error, t)}</Alert> : null}
          <PasswordField
            label={t('account.delete.password')}
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </form>
      </Dialog>
    </Section>
  )
}
