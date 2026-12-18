import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { EmptySpace } from '@/components/layout/app-shell'
import { Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { languageName } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/app/')({
  validateSearch: (search: Record<string, unknown>): { join?: string } =>
    typeof search.join === 'string' && search.join.length <= 40 ? { join: search.join } : {},
  component: Home,
})

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const memberships = useQuery({ queryKey: ['me', 'memberships'], queryFn: () => unwrap(api.GET('/api/v1/me/memberships')) })
  const schools = memberships.data ?? []
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <h1 className="font-display text-3xl font-semibold tracking-tight">{t('home.student.hello', { name: me.first_name })}</h1>
        <p className="text-muted">
          {schools.length
            ? t('home.student.schools', { count: schools.length, list: schools.map((m) => m.school_name).join(', ') })
            : t('home.student.autonomous')}
        </p>
      </div>
      {schools.length ? (
        <Section title={t('home.student.classes')}>
          <ul className="grid gap-4 sm:grid-cols-2">
            {schools.flatMap((m) =>
              m.classes.map((c) => (
                <li key={c.id} className="border-line bg-surface flex flex-col gap-1.5 rounded-[var(--radius-md)] border p-4">
                  <div className="flex items-center gap-2">
                    <LevelBadge level={c.cefr_level} />
                    <span className="text-muted text-sm">{languageName(c.language_code)}</span>
                  </div>
                  <span className="font-display text-lg font-semibold">{c.name}</span>
                  <span className="text-muted text-sm">
                    {m.school_name}
                    {c.teachers.length ? ` · ${c.teachers.join(', ')}` : ''}
                  </span>
                </li>
              )),
            )}
          </ul>
        </Section>
      ) : null}
      <JoinClass />
      <EmptySpace title={t('home.student.emptyTitle')} body={t('home.student.emptyBody')} />
    </div>
  )
}

function JoinClass() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { join } = Route.useSearch()
  const [code, setCode] = useState(join ?? '')
  const mutation = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/me/join-class', { body: { code: code.trim() } })),
    onSuccess: async (data) => {
      toast.success(t('home.student.joined', { class: data.class_name, school: data.school_name }))
      setCode('')
      await queryClient.invalidateQueries({ queryKey: ['me'] })
    },
  })
  return (
    <Section title={t('home.student.joinTitle')} description={t('home.student.joinHelp')}>
      <form
        noValidate
        className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-md)] border p-5 sm:flex-row sm:items-end"
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
      >
        <TextField
          label={t('join.code')}
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          autoComplete="off"
          spellCheck={false}
          maxLength={40}
          className="flex-1 [&_input]:font-mono [&_input]:tracking-wider"
        />
        <Button type="submit" disabled={code.trim().length < 4} loading={mutation.isPending}>
          {t('home.student.join')}
        </Button>
      </form>
      {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
    </Section>
  )
}
