import { useMutation, useQuery } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import type { NotionRef } from './model'

const KINDS = ['vocabulary', 'expression', 'grammar_rule', 'concept', 'sentence_structure', 'natural_phrasing', 'error_pattern'] as const

/** Choose the notions an exercise trains (REQ-CNT-018): search the existing ones, or add one
 * (an identical notion is reused by the server). */
export function NotionPicker({
  language,
  value,
  onChange,
}: {
  language: string
  value: NotionRef[]
  onChange: (notions: NotionRef[]) => void
}) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const [front, setFront] = useState('')
  const [back, setBack] = useState('')
  const [kind, setKind] = useState<(typeof KINDS)[number]>('vocabulary')
  const found = useQuery({
    queryKey: ['content', 'notions', language, q],
    queryFn: () => unwrap(api.GET('/api/v1/content/notions', { params: { query: { language, q: q || undefined, limit: 8 } } })),
    enabled: q.trim().length > 1,
  })
  const create = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/content/notions', { body: { language_code: language, kind, front, back, base_difficulty: 2 } })),
    onSuccess: (notion) => {
      add({ id: notion.id, kind: notion.kind, front: notion.front, back: notion.back })
      setFront('')
      setBack('')
    },
  })
  const add = (notion: NotionRef) => {
    if (!value.some((n) => n.id === notion.id)) onChange([...value, notion])
  }
  const chosen = new Set(value.map((n) => n.id))
  return (
    <fieldset className="border-line flex flex-col gap-3 rounded-[var(--radius-md)] border p-4">
      <legend className="px-1 text-sm font-medium">{t('content.notions.title')}</legend>
      <p className="text-muted text-sm">{t('content.notions.help')}</p>
      {value.length ? (
        <ul className="flex flex-wrap gap-2" aria-label={t('content.notions.chosen')}>
          {value.map((n) => (
            <li key={n.id} className="bg-primary/10 flex items-center gap-1 rounded-full py-1 ps-3 pe-1 text-sm">
              {n.front}
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 w-7 rounded-full p-0"
                aria-label={t('content.notions.remove', { name: n.front })}
                onClick={() => onChange(value.filter((x) => x.id !== n.id))}
              >
                <X />
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      <TextField label={t('content.notions.search')} value={q} onChange={(e) => setQ(e.target.value)} maxLength={100} />
      {found.data?.items.length ? (
        <ul className="flex flex-col gap-1">
          {found.data.items
            .filter((n) => !chosen.has(n.id))
            .map((n) => (
              <li key={n.id}>
                <Button type="button" variant="ghost" size="sm" onClick={() => add({ id: n.id, kind: n.kind, front: n.front, back: n.back })}>
                  <Plus /> {n.front} <span className="text-muted">({n.back})</span>
                </Button>
              </li>
            ))}
        </ul>
      ) : q.trim().length > 1 && found.isSuccess ? (
        <p className="text-muted text-sm">{t('content.notions.noMatch')}</p>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <TextField label={t('content.notions.front')} value={front} onChange={(e) => setFront(e.target.value)} maxLength={200} />
        <TextField label={t('content.notions.back')} value={back} onChange={(e) => setBack(e.target.value)} maxLength={300} />
        <SelectField label={t('content.notions.kind')} value={kind} onChange={(e) => setKind(e.target.value as (typeof KINDS)[number])}>
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {t(`content.notionKind.${k}`)}
            </option>
          ))}
        </SelectField>
      </div>
      <div>
        <Button type="button" variant="secondary" size="sm" disabled={!front.trim() || !back.trim()} loading={create.isPending} onClick={() => create.mutate()}>
          <Plus /> {t('content.notions.add')}
        </Button>
      </div>
      {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
    </fieldset>
  )
}
