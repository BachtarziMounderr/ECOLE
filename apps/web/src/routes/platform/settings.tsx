import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/platform/settings')({ component: SettingsPage })

const pct = z.coerce.number<string>().min(0).max(100)
const int = (min: number, max: number) => z.coerce.number<string>().int().min(min).max(max)
const schema = z
  .object({
    lesson_pass_threshold: pct.min(1),
    level_up_threshold: pct.min(1),
    level_down_threshold: pct.max(99),
    level_window_lessons: int(1, 50),
    level_window_conversations: int(1, 50),
    level_reinforcement_days: int(1, 90),
    follow_inactive_days: int(1, 90),
    bridge_lookback_days: int(1, 90),
    ai_daily_messages_per_user: int(0, 1000),
    conversation_retention_months: int(1, 60),
    audit_retention_months: int(12, 120),
    placement_up_threshold: pct.min(1),
    placement_down_threshold: pct.max(99),
    srs_daily_new_limit: int(0, 100),
    srs_daily_review_limit: int(1, 1000),
  })
  .refine((v) => v.level_down_threshold < v.lesson_pass_threshold && v.lesson_pass_threshold <= v.level_up_threshold, {
    path: ['lesson_pass_threshold'],
    message: 'platform.settings.coherence',
  })
  .refine((v) => v.placement_down_threshold < v.placement_up_threshold, {
    path: ['placement_up_threshold'],
    message: 'platform.settings.placementCoherence',
  })
type Values = z.output<typeof schema>
type Field = keyof Values

function SettingsPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const settings = useQuery({
    queryKey: ['platform', 'settings'],
    queryFn: () => unwrap(api.GET('/api/v1/platform/settings')),
  })
  const form = useForm<z.input<typeof schema>, unknown, Values>({
    resolver: zodResolver(schema),
    values: settings.data
      ? (Object.fromEntries(Object.entries(settings.data).map(([k, v]) => [k, String(v)])) as z.input<typeof schema>)
      : undefined,
  })
  const save = useMutation({
    mutationFn: (v: Values) => {
      const dirty = form.formState.dirtyFields
      const body = Object.fromEntries((Object.keys(v) as Field[]).filter((k) => dirty[k]).map((k) => [k, v[k]]))
      return unwrap(api.PATCH('/api/v1/platform/settings', { body }))
    },
    onSuccess: (data) => {
      queryClient.setQueryData(['platform', 'settings'], data)
      toast.success(t('common.saved'))
    },
  })
  const { errors, isDirty } = form.formState
  const field = (name: Field, label: string, hint?: string) => (
    <TextField
      label={label}
      hint={hint}
      type="number"
      inputMode="decimal"
      error={errors[name] && t(errors[name]?.message ?? 'form.required')}
      {...form.register(name)}
    />
  )

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <PageHeader title={t('platform.settings.title')} description={t('platform.settings.description')} />
      {settings.isPending ? <Skeleton className="h-96" /> : null}
      {settings.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {settings.data ? (
        <form noValidate onSubmit={form.handleSubmit((v) => save.mutate(v))} className="flex flex-col gap-6">
          {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
          <fieldset className="border-line bg-surface grid gap-4 rounded-[var(--radius-md)] border p-5 sm:grid-cols-3">
            <legend className="px-1 font-medium">{t('platform.settings.thresholds')}</legend>
            {field('lesson_pass_threshold', t('platform.settings.passThreshold'), t('platform.settings.passHint'))}
            {field('level_up_threshold', t('platform.settings.upThreshold'), t('platform.settings.upHint'))}
            {field('level_down_threshold', t('platform.settings.downThreshold'), t('platform.settings.downHint'))}
          </fieldset>
          <fieldset className="border-line bg-surface grid gap-4 rounded-[var(--radius-md)] border p-5 sm:grid-cols-2">
            <legend className="px-1 font-medium">{t('platform.settings.placement')}</legend>
            {field('placement_up_threshold', t('platform.settings.placementUp'), t('platform.settings.placementUpHint'))}
            {field('placement_down_threshold', t('platform.settings.placementDown'), t('platform.settings.placementDownHint'))}
          </fieldset>
          <fieldset className="border-line bg-surface grid gap-4 rounded-[var(--radius-md)] border p-5 sm:grid-cols-2">
            <legend className="px-1 font-medium">{t('platform.settings.srs')}</legend>
            {field('srs_daily_new_limit', t('platform.settings.srsNew'), t('platform.settings.srsNewHint'))}
            {field('srs_daily_review_limit', t('platform.settings.srsReview'), t('platform.settings.srsReviewHint'))}
          </fieldset>
          <fieldset className="border-line bg-surface grid gap-4 rounded-[var(--radius-md)] border p-5 sm:grid-cols-2">
            <legend className="px-1 font-medium">{t('platform.settings.windows')}</legend>
            {field('level_window_lessons', t('platform.settings.windowLessons'))}
            {field('level_window_conversations', t('platform.settings.windowConversations'))}
            {field('bridge_lookback_days', t('platform.settings.bridge'))}
            {field('level_reinforcement_days', t('platform.settings.reinforcementDays'))}
            {field('follow_inactive_days', t('platform.settings.inactiveDays'))}
          </fieldset>
          <fieldset className="border-line bg-surface grid gap-4 rounded-[var(--radius-md)] border p-5 sm:grid-cols-2">
            <legend className="px-1 font-medium">{t('platform.settings.ai')}</legend>
            {field('ai_daily_messages_per_user', t('platform.settings.aiDaily'))}
            {field('conversation_retention_months', t('platform.settings.retention'))}
            {field('audit_retention_months', t('platform.settings.auditRetention'))}
          </fieldset>
          <div className="flex gap-3">
            <Button type="submit" disabled={!isDirty} loading={save.isPending}>
              {t('common.save')}
            </Button>
            <Button type="button" variant="ghost" disabled={!isDirty} onClick={() => form.reset()}>
              {t('common.cancel')}
            </Button>
          </div>
        </form>
      ) : null}
    </div>
  )
}
