import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { Pencil, Plus } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import type { components } from '@lingua/api-client'
import { PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { CATEGORIES } from '@/features/speak/speak'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/platform/situations')({ component: SituationsPage })

type Situation = components['schemas']['SituationAdminOut']
type Category = (typeof CATEGORIES)[number]
const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'] as const
const KEY = ['platform', 'situations'] as const

/** The library of communication situations (§15) used by Parcours 2. */
function SituationsPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState<Situation | 'new' | null>(null)
  const list = useQuery({ queryKey: KEY, queryFn: () => unwrap(api.GET('/api/v1/platform/situations')) })
  const toggle = useMutation({
    mutationFn: (s: Situation) =>
      unwrap(api.PATCH('/api/v1/platform/situations/{situation_id}', { params: { path: { situation_id: s.id } }, body: { is_active: !s.is_active } })),
    onSuccess: async () => {
      toast.success(t('platform.situations.saved'))
      await queryClient.invalidateQueries({ queryKey: KEY })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title={t('platform.situations.title')}
        description={t('platform.situations.description')}
        actions={
          <Button onClick={() => setEditing('new')}>
            <Plus /> {t('platform.situations.add')}
          </Button>
        }
      />
      {list.isPending ? <Skeleton className="h-64" /> : null}
      {list.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {list.data
        ? CATEGORIES.map((category) => {
            const items = list.data.filter((s) => s.category === category)
            if (!items.length) return null
            return (
              <Section key={category} title={t(`speak.category.${category}`)}>
                <Table label={t(`speak.category.${category}`)}>
                  <thead>
                    <tr>
                      <th scope="col">{t('platform.situations.name')}</th>
                      <th scope="col">{t('platform.situations.levels')}</th>
                      <th scope="col">{t('platform.situations.used')}</th>
                      <th scope="col">{t('platform.schools.statusFilter')}</th>
                      <th scope="col">
                        <span className="sr-only">{t('platform.audit.action')}</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((s) => (
                      <tr key={s.id}>
                        <td>
                          <span className="font-medium">{s.title_fr}</span>
                          <span className="text-muted block text-sm">{s.objective_fr}</span>
                        </td>
                        <td className="whitespace-nowrap">
                          <LevelBadge level={s.min_level} /> – <LevelBadge level={s.max_level} />
                        </td>
                        <td>{s.conversations}</td>
                        <td>
                          <StatusBadge status={s.is_active ? 'active' : 'archived'} label={s.is_active ? t('status.active') : t('platform.situations.inactive')} />
                        </td>
                        <td className="text-end whitespace-nowrap">
                          <div className="flex justify-end gap-2">
                            <Button size="sm" variant="secondary" onClick={() => setEditing(s)} aria-label={`${t('common.edit')} : ${s.title_fr}`}>
                              <Pencil /> {t('common.edit')}
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              loading={toggle.isPending && toggle.variables.id === s.id}
                              onClick={() => toggle.mutate(s)}
                              aria-label={`${s.is_active ? t('platform.situations.deactivate') : t('platform.situations.activate')} : ${s.title_fr}`}
                            >
                              {s.is_active ? t('platform.situations.deactivate') : t('platform.situations.activate')}
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </Section>
            )
          })
        : null}
      {editing ? <Editor situation={editing === 'new' ? null : editing} onClose={() => setEditing(null)} /> : null}
    </div>
  )
}

function Editor({ situation, onClose }: { situation: Situation | null; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const scenarioId = useId()
  const save = useMutation({
    mutationFn: (body: components['schemas']['SituationIn']) => {
      if (situation) {
        const patch = { ...body, slug: undefined }
        return unwrap(api.PATCH('/api/v1/platform/situations/{situation_id}', { params: { path: { situation_id: situation.id } }, body: patch }))
      }
      return unwrap(api.POST('/api/v1/platform/situations', { body }))
    },
    onSuccess: async () => {
      toast.success(t('platform.situations.saved'))
      onClose()
      await queryClient.invalidateQueries({ queryKey: KEY })
    },
  })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    const get = (k: string) => String(data.get(k) ?? '').trim()
    save.mutate({
      slug: situation?.slug ?? get('slug'),
      category: get('category') as Category,
      title_fr: get('title_fr'),
      objective_fr: get('objective_fr'),
      scenario: get('scenario'),
      min_level: get('min_level'),
      max_level: get('max_level'),
      keywords: get('keywords')
        .split(',')
        .map((k) => k.trim())
        .filter(Boolean),
      is_active: situation?.is_active ?? true,
    })
  }
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? null : onClose())}
      title={situation ? t('platform.situations.edit') : t('platform.situations.add')}
      description={t('platform.situations.editHint')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="situation-form" loading={save.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form id="situation-form" onSubmit={submit} className="flex flex-col gap-4">
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        {situation ? null : (
          <TextField name="slug" label={t('platform.situations.slug')} hint={t('platform.situations.slugHint')} required pattern="[a-z0-9]+(-[a-z0-9]+)*" minLength={3} maxLength={80} />
        )}
        <SelectField name="category" label={t('platform.situations.category')} defaultValue={situation?.category ?? 'daily_life'}>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {t(`speak.category.${c}`)}
            </option>
          ))}
        </SelectField>
        <TextField name="title_fr" label={t('platform.situations.name')} defaultValue={situation?.title_fr} required minLength={2} maxLength={120} />
        <TextField name="objective_fr" label={t('platform.situations.objective')} defaultValue={situation?.objective_fr} required minLength={5} maxLength={300} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor={scenarioId} className="text-sm font-medium">
            {t('platform.situations.scenario')}
          </label>
          <p id={`${scenarioId}-hint`} className="text-muted text-sm">
            {t('platform.situations.scenarioHint')}
          </p>
          <textarea
            id={scenarioId}
            name="scenario"
            lang="en"
            aria-describedby={`${scenarioId}-hint`}
            defaultValue={situation?.scenario}
            required
            minLength={20}
            maxLength={2000}
            rows={5}
            className="border-line-strong bg-surface rounded-[var(--radius-sm)] border p-3"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <SelectField name="min_level" label={t('platform.situations.minLevel')} defaultValue={situation?.min_level ?? 'A1'}>
            {LEVELS.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </SelectField>
          <SelectField name="max_level" label={t('platform.situations.maxLevel')} defaultValue={situation?.max_level ?? 'C2'}>
            {LEVELS.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </SelectField>
        </div>
        <TextField
          name="keywords"
          label={t('platform.situations.keywords')}
          hint={t('platform.situations.keywordsHint')}
          defaultValue={situation?.keywords.join(', ')}
          maxLength={1500}
        />
      </form>
    </Dialog>
  )
}
