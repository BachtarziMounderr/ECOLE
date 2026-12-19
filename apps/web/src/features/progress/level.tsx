import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { components } from '@lingua/api-client'
import { TrendingDown, TrendingUp } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { LANGUAGES_KEY } from '@/features/learn/languages'
import { SPEAK_KEY } from '@/features/speak/speak'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export type LevelProposal = components['schemas']['LevelProposalOut']

export const PROPOSALS_KEY = ['progress', 'level-proposals'] as const

export function useLevelProposals() {
  return useQuery({ queryKey: PROPOSALS_KEY, queryFn: () => unwrap(api.GET('/api/v1/progress/level-proposals')) })
}

function useRefreshLevel() {
  const queryClient = useQueryClient()
  return async () => {
    await queryClient.invalidateQueries({ queryKey: PROPOSALS_KEY })
    await queryClient.invalidateQueries({ queryKey: LANGUAGES_KEY })
    await queryClient.invalidateQueries({ queryKey: SPEAK_KEY })
    await queryClient.invalidateQueries({ queryKey: ['progress'] })
  }
}

/** §21, DEC-012/021: what the activity windows suggest. Nothing changes until the learner
 * decides; "reinforce the lower level" keeps the level unless they choose to lower it. */
export function LevelProposals({ lang }: { lang?: string }) {
  const proposals = useLevelProposals()
  const items = (proposals.data ?? []).filter((p) => !lang || p.language_code === lang)
  if (!items.length) return null
  return (
    <div className="flex flex-col gap-3">
      {items.map((p) => (
        <ProposalCard key={p.id} proposal={p} />
      ))}
    </div>
  )
}

function ProposalCard({ proposal: p }: { proposal: LevelProposal }) {
  const { t } = useTranslation()
  const refresh = useRefreshLevel()
  const [open, setOpen] = useState(false)
  const [lower, setLower] = useState(false)
  const up = p.direction === 'up'
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const language = languages.data?.languages.find((l) => l.language_code === p.language_code)?.name_fr ?? p.language_code.toUpperCase()
  const accept = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/progress/level-proposals/{proposal_id}/accept', {
          params: { path: { proposal_id: p.id } },
          body: { lower_level_change: !up && lower },
        }),
      ),
    onSuccess: async (state) => {
      setOpen(false)
      toast.success(
        state.outcome === 'reinforcement'
          ? t('level.done.reinforcement', { level: p.to_level })
          : t('level.done.changed', { level: state.level ?? p.to_level }),
      )
      await refresh()
    },
    onError: async (err) => {
      toast.error(errorMessage(err, t))
      setOpen(false)
      await refresh()
    },
  })
  const decline = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/progress/level-proposals/{proposal_id}/decline', { params: { path: { proposal_id: p.id } } })),
    onSuccess: async () => {
      toast.success(t('level.done.declined', { level: p.from_level }))
      await refresh()
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const Icon = up ? TrendingUp : TrendingDown
  const span = t(p.path === 'school' ? 'level.window.lessons' : 'level.window.conversations', { count: p.window_size })
  return (
    <section
      aria-labelledby={`proposal-${p.id}`}
      className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5 sm:flex-row sm:items-center"
    >
      <span className={`${up ? 'bg-primary/10 text-primary' : 'bg-sunken text-fg'} grid size-11 shrink-0 place-items-center rounded-full`} aria-hidden="true">
        <Icon className="size-5" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <h2 id={`proposal-${p.id}`} className="font-display text-lg font-semibold">
          {t(up ? 'level.up.title' : 'level.down.title', { level: p.to_level, language })}
        </h2>
        <p className="text-muted text-sm">
          {t(up ? 'level.up.body' : 'level.down.body', { window: span, avg: Math.round(p.window_avg), from: p.from_level })}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => setOpen(true)}>{t(up ? 'level.up.cta' : 'level.down.cta', { level: p.to_level })}</Button>
        <Button variant="ghost" loading={decline.isPending} onClick={() => decline.mutate()}>
          {t('level.decline', { level: p.from_level })}
        </Button>
      </div>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t(up ? 'level.up.title' : 'level.down.title', { level: p.to_level, language })}
        description={t(up ? 'level.up.confirm' : 'level.down.confirm', { from: p.from_level, to: p.to_level })}
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button loading={accept.isPending} onClick={() => accept.mutate()}>
              {up ? t('level.up.accept', { level: p.to_level }) : lower ? t('level.down.acceptLower', { level: p.to_level }) : t('level.down.acceptReinforce')}
            </Button>
          </>
        }
      >
        {up ? (
          <p className="flex items-center gap-2 text-sm">
            <LevelBadge level={p.from_level} /> → <LevelBadge level={p.to_level} />
          </p>
        ) : (
          <fieldset className="flex flex-col gap-3">
            <legend className="sr-only">{t('level.down.choice')}</legend>
            <label className="border-line has-[:checked]:border-primary flex cursor-pointer gap-3 rounded-[var(--radius-md)] border p-4">
              <input type="radio" name={`choice-${p.id}`} checked={!lower} onChange={() => setLower(false)} className="mt-1" />
              <span className="flex flex-col gap-1">
                <span className="font-medium">{t('level.down.reinforce', { level: p.to_level, days: p.reinforcement_days ?? 14 })}</span>
                <span className="text-muted text-sm">{t('level.down.reinforceHelp', { from: p.from_level })}</span>
              </span>
            </label>
            <label className="border-line has-[:checked]:border-primary flex cursor-pointer gap-3 rounded-[var(--radius-md)] border p-4">
              <input type="radio" name={`choice-${p.id}`} checked={lower} onChange={() => setLower(true)} className="mt-1" />
              <span className="flex flex-col gap-1">
                <span className="font-medium">{t('level.down.lower', { level: p.to_level })}</span>
                <span className="text-muted text-sm">{t('level.down.lowerHelp')}</span>
              </span>
            </label>
          </fieldset>
        )}
      </Dialog>
    </section>
  )
}

/** A running reinforcement of the lower level (DEC-012), with a way to stop it. */
export function ReinforcementNotice({ lang, level, until }: { lang: string; level: string; until: string }) {
  const { t } = useTranslation()
  const refresh = useRefreshLevel()
  const stop = useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/v1/progress/{lang}/reinforcement', { params: { path: { lang } } })),
    onSuccess: async () => {
      toast.success(t('level.reinforcement.stopped'))
      await refresh()
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <div className="border-line bg-sunken flex flex-col gap-3 rounded-[var(--radius-lg)] border p-4 sm:flex-row sm:items-center sm:justify-between" role="status">
      <p className="text-sm">
        {t('level.reinforcement.active', { level, date: new Date(until).toLocaleDateString(undefined, { day: 'numeric', month: 'long' }) })}
      </p>
      <Button variant="secondary" size="sm" loading={stop.isPending} onClick={() => stop.mutate()}>
        {t('level.reinforcement.stop')}
      </Button>
    </div>
  )
}
