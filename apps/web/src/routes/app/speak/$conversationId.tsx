import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, BookmarkPlus, Check, Flag, Lightbulb, Send, ShieldAlert, Target, Trash2, Volume2 } from 'lucide-react'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { useSpeak } from '@/features/content/blocks'
import { MEMORY_KEY } from '@/features/memory/memory'
import { conversationKey, draftKey, SPEAK_KEY, type Conversation, type Message } from '@/features/speak/speak'
import { PROPOSALS_KEY } from '@/features/progress/level'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'
import { speechSupported } from '@/lib/speech'

export const Route = createFileRoute('/app/speak/$conversationId')({ component: ConversationPage })

const MAX_CHARS = 1000

function ConversationPage() {
  const { t } = useTranslation()
  const { conversationId } = Route.useParams()
  const conversation = useQuery({
    queryKey: conversationKey(conversationId),
    queryFn: () => unwrap(api.GET('/api/v1/communication/conversations/{conversation_id}', { params: { path: { conversation_id: conversationId } } })),
  })
  const c = conversation.data
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <Link to="/app/speak" search={c ? { lang: c.language_code } : {}} className="text-primary inline-flex items-center gap-1 self-start text-sm font-medium">
        <ArrowLeft aria-hidden="true" className="size-4" /> {t('speak.back')}
      </Link>
      {conversation.isPending ? <Skeleton className="h-96" /> : null}
      {conversation.isError ? <Alert tone="error">{errorMessage(conversation.error, t)}</Alert> : null}
      {c ? <Chat conversation={c} /> : null}
    </div>
  )
}

function Chat({ conversation: c }: { conversation: Conversation }) {
  const { t } = useTranslation()
  const active = c.status === 'active'
  return (
    <>
      <PageHeader
        title={c.situation?.title_fr ?? t('speak.freeConversation')}
        description={c.situation?.objective_fr}
        actions={<Actions conversation={c} />}
      />
      <div className="text-muted flex flex-wrap items-center gap-3 text-sm">
        <LevelBadge level={c.level} />
        <span>{t('speak.turns', { count: c.user_turns, max: c.max_turns })}</span>
        {c.goal_reached ? (
          <span className="text-success inline-flex items-center gap-1 font-medium">
            <Flag aria-hidden="true" className="size-4" /> {t('speak.goalReached')}
          </span>
        ) : null}
      </div>
      {c.targets.length ? <Targets conversation={c} /> : null}
      {c.result ? <Result conversation={c} /> : null}
      <Thread conversation={c} />
      {active ? <Composer conversation={c} /> : null}
      {!active && !c.messages.length ? <p className="text-muted">{t('speak.purged')}</p> : null}
    </>
  )
}

function Actions({ conversation: c }: { conversation: Conversation }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [confirm, setConfirm] = useState<'end' | 'delete' | null>(null)
  const end = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/communication/conversations/{conversation_id}/end', { params: { path: { conversation_id: c.id } } })),
    onSuccess: async (data) => {
      queryClient.setQueryData(conversationKey(c.id), data)
      setConfirm(null)
      await queryClient.invalidateQueries({ queryKey: SPEAK_KEY })
      await queryClient.invalidateQueries({ queryKey: MEMORY_KEY })
      await queryClient.invalidateQueries({ queryKey: PROPOSALS_KEY })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const remove = useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/v1/communication/conversations/{conversation_id}', { params: { path: { conversation_id: c.id } } })),
    onSuccess: async () => {
      toast.success(t('speak.deleted'))
      await queryClient.invalidateQueries({ queryKey: SPEAK_KEY })
      await navigate({ to: '/app/speak', search: { lang: c.language_code } })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <div className="flex flex-wrap gap-2">
      {c.status === 'active' ? (
        <Button variant="primary" onClick={() => setConfirm('end')}>
          <Check /> {t('speak.end')}
        </Button>
      ) : null}
      <Button variant="ghost" onClick={() => setConfirm('delete')}>
        <Trash2 /> {t('speak.delete')}
      </Button>
      <ConfirmDialog
        open={confirm === 'end'}
        onOpenChange={(open) => setConfirm(open ? 'end' : null)}
        title={t('speak.endConfirm.title')}
        description={t('speak.endConfirm.body')}
        confirmLabel={t('speak.end')}
        loading={end.isPending}
        onConfirm={() => end.mutate()}
      />
      <ConfirmDialog
        open={confirm === 'delete'}
        onOpenChange={(open) => setConfirm(open ? 'delete' : null)}
        title={t('speak.deleteConfirm.title')}
        description={t('speak.deleteConfirm.body')}
        confirmLabel={t('speak.delete')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => remove.mutate()}
      />
    </div>
  )
}

function Targets({ conversation: c }: { conversation: Conversation }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="targets-title" className="border-line bg-surface rounded-[var(--radius-lg)] border p-4">
      <h2 id="targets-title" className="flex items-center gap-2 text-sm font-semibold">
        <Target aria-hidden="true" className="text-primary size-4" /> {t('speak.targetsTitle')}
      </h2>
      <p className="text-muted mt-1 text-sm">{t('speak.targetsHelp')}</p>
      <ul className="mt-3 flex flex-wrap gap-2">
        {c.targets.map((target) => (
          <li
            key={target.learner_notion_id}
            className={cn(
              'rounded-full border px-3 py-1 text-sm',
              target.usage === 'correct' && 'border-success/50 bg-success/10',
              target.usage === 'used_with_error' && 'border-danger/40 bg-danger/8',
              (!target.usage || target.usage === 'not_used') && 'border-line-strong',
            )}
          >
            {target.front}
            <span className="sr-only"> — </span>
            <span className="text-muted ms-2 text-xs">{t(`speak.usage.${target.usage ?? 'not_used'}`)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Result({ conversation: c }: { conversation: Conversation }) {
  const { t } = useTranslation()
  const r = c.result
  if (!r) return null
  return (
    <section aria-labelledby="result-title" className="bg-accent text-white flex flex-col gap-3 rounded-[var(--radius-lg)] p-6">
      <h2 id="result-title" className="text-white/80 text-sm font-medium">
        {t('speak.result.title')}
      </h2>
      <p className="font-display text-4xl font-semibold">{r.score === null ? t('speak.result.noScore') : `${Math.round(r.score)} %`}</p>
      <p>{r.summary_fr}</p>
      {r.notions_to_review.length ? (
        <div className="flex flex-col gap-2">
          <p className="text-white/80 text-sm">{t('speak.result.toReview', { count: r.notions_to_review.length })}</p>
          <ul className="flex flex-wrap gap-2">
            {r.notions_to_review.map((n) => (
              <li key={n.learner_notion_id} className="rounded-full bg-white/10 px-3 py-1 text-sm">
                {n.front}
              </li>
            ))}
          </ul>
          <Link to="/app/review" search={{ lang: c.language_code }} className={`${buttonVariants({ variant: 'highlight' })} mt-2 self-start`}>
            {t('speak.result.review')}
          </Link>
        </div>
      ) : null}
    </section>
  )
}

function Thread({ conversation: c }: { conversation: Conversation }) {
  const { t } = useTranslation()
  const end = useRef<HTMLDivElement>(null)
  const count = c.messages.length
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [count])
  return (
    <Section title={t('speak.thread')}>
      <ol aria-live="polite" className="flex flex-col gap-4">
        {c.messages.map((m) => (
          <li key={m.id} className={cn('flex flex-col gap-2', m.role === 'user' ? 'items-end' : 'items-start')}>
            <Bubble message={m} conversation={c} />
          </li>
        ))}
      </ol>
      <div ref={end} />
    </Section>
  )
}

function Bubble({ message: m, conversation: c }: { message: Message; conversation: Conversation }) {
  const { t } = useTranslation()
  const mine = m.role === 'user'
  const speak = useSpeak()
  const canSpeak = speechSupported()
  return (
    <>
      <div
        className={cn(
          'max-w-[85%] rounded-[var(--radius-lg)] px-4 py-3 whitespace-pre-wrap',
          mine ? 'bg-primary text-primary-fg' : 'border-line bg-surface border',
        )}
      >
        <p className="sr-only">{mine ? t('speak.you') : t('speak.partner')} :</p>
        {/* Plain text only: never interpreted as HTML (AI_ARCHITECTURE §8). */}
        <p lang={mine ? undefined : c.language_code}>{m.content}</p>
      </div>
      {!mine ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            disabled={!canSpeak}
            onClick={() => void speak(m.content, c.language_code, { rate: c.tts_rate, voice: c.tts_voice })}
            title={canSpeak ? undefined : t('content.block.noSpeech')}
          >
            <Volume2 /> {canSpeak ? t('speak.listen') : t('content.block.noSpeech')}
          </Button>
        </div>
      ) : null}
      {m.notice ? (
        <p className="text-muted flex max-w-[85%] items-start gap-2 text-sm">
          <ShieldAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" /> {m.notice}
        </p>
      ) : null}
      {mine && m.feedback.length ? <Feedback message={m} /> : null}
      {!mine && m.new_expressions.length ? <Expressions message={m} conversation={c} /> : null}
    </>
  )
}

function Feedback({ message: m }: { message: Message }) {
  const { t } = useTranslation()
  const correct = m.feedback.every((f) => f.category === 'correct')
  if (correct) {
    return (
      <p className="text-success inline-flex items-center gap-1 text-sm font-medium">
        <Check aria-hidden="true" className="size-4" /> {m.feedback[0]?.explanation_fr || t('speak.feedback.correct')}
      </p>
    )
  }
  return (
    <div className="border-line bg-surface w-full max-w-[85%] rounded-[var(--radius-md)] border p-3 text-sm">
      <p className="mb-2 flex items-center gap-2 font-semibold">
        <Lightbulb aria-hidden="true" className="text-primary size-4" /> {t('speak.feedback.title')}
      </p>
      <ul className="flex flex-col gap-2">
        {m.feedback
          .filter((f) => f.category !== 'correct')
          .map((f, i) => (
            <li key={i} className="flex flex-col gap-0.5">
              <span className="text-muted text-xs">{t(`speak.feedback.${f.category}`)}</span>
              <span>
                <del className="text-danger">{f.original_span}</del>
                {f.correction ? (
                  <>
                    {' → '}
                    <ins className="text-success font-medium no-underline">{f.correction}</ins>
                  </>
                ) : null}
              </span>
              {f.explanation_fr ? <span className="text-muted">{f.explanation_fr}</span> : null}
              {f.natural_alternative ? (
                <span>
                  {t('speak.feedback.natural')} <em>{f.natural_alternative}</em>
                </span>
              ) : null}
            </li>
          ))}
      </ul>
    </div>
  )
}

function Expressions({ message: m, conversation: c }: { message: Message; conversation: Conversation }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const memorize = useMutation({
    mutationFn: (index: number) =>
      unwrap(
        api.POST('/api/v1/communication/conversations/{conversation_id}/messages/{message_id}/expressions/{index}/memorize', {
          params: { path: { conversation_id: c.id, message_id: m.id, index } },
        }),
      ),
    onSuccess: async (data) => {
      toast.success(data.created ? t('speak.memorized') : t('speak.alreadyMemorized'))
      await queryClient.invalidateQueries({ queryKey: conversationKey(c.id) })
      await queryClient.invalidateQueries({ queryKey: MEMORY_KEY })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <ul aria-label={t('speak.expressions')} className="flex max-w-[85%] flex-col gap-2">
      {m.new_expressions.map((e) => (
        <li key={e.index} className="border-line bg-sunken flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border px-3 py-2 text-sm">
          <span>
            <span lang={c.language_code} className="font-medium">
              {e.text}
            </span>{' '}
            <span className="text-muted">— {e.meaning_fr}</span>
          </span>
          {e.memorized ? (
            <span className="text-success inline-flex items-center gap-1 text-xs font-medium">
              <Check aria-hidden="true" className="size-4" /> {t('speak.inMemory')}
            </span>
          ) : (
            <Button
              variant="secondary"
              size="sm"
              loading={memorize.isPending && memorize.variables === e.index}
              onClick={() => memorize.mutate(e.index)}
              aria-label={t('speak.memorizeNamed', { text: e.text })}
            >
              <BookmarkPlus /> {t('speak.memorize')}
            </Button>
          )}
        </li>
      ))}
    </ul>
  )
}

function readDraft(id: string): string {
  try {
    return window.localStorage.getItem(draftKey(id)) ?? ''
  } catch {
    return ''
  }
}

function Composer({ conversation: c }: { conversation: Conversation }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const fieldId = useId()
  const [text, setText] = useState(() => readDraft(c.id))
  // One client id per message written: a retry of the same message is never a second turn.
  const [clientId, setClientId] = useState(() => crypto.randomUUID())
  const atLimit = c.user_turns >= c.max_turns
  const send = useMutation({
    mutationFn: (content: string) =>
      unwrap(
        api.POST('/api/v1/communication/conversations/{conversation_id}/messages', {
          params: { path: { conversation_id: c.id } },
          body: { client_id: clientId, content },
        }),
      ),
    onSuccess: (turn) => {
      setText('')
      setClientId(crypto.randomUUID())
      try {
        window.localStorage.removeItem(draftKey(c.id))
      } catch {
        /* storage unavailable: nothing to clear */
      }
      // Show the turn at once (the learner can write the next message), then resync.
      queryClient.setQueryData<Conversation>(conversationKey(c.id), (old) =>
        old && !old.messages.some((m) => m.id === turn.user_message.id)
          ? { ...old, user_turns: turn.user_turns, goal_reached: turn.goal_reached, messages: [...old.messages, turn.user_message, turn.assistant_message] }
          : old,
      )
      void queryClient.invalidateQueries({ queryKey: SPEAK_KEY })
    },
  })
  const change = (value: string) => {
    setText(value)
    setClientId(crypto.randomUUID())
    try {
      window.localStorage.setItem(draftKey(c.id), value)
    } catch {
      /* storage unavailable: the draft stays in the field */
    }
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const content = text.trim()
    if (content && !send.isPending) send.mutate(content)
  }
  if (atLimit) return <Alert tone="info">{t('speak.turnLimit')}</Alert>
  return (
    <form onSubmit={submit} className="border-line bg-surface sticky bottom-4 flex flex-col gap-2 rounded-[var(--radius-lg)] border p-3 shadow-sm">
      {send.isError ? (
        <Alert tone="error" title={t('speak.sendFailed')}>
          {errorMessage(send.error, t)}
        </Alert>
      ) : null}
      <label htmlFor={fieldId} className="sr-only">
        {t('speak.yourMessage')}
      </label>
      <textarea
        id={fieldId}
        lang={c.language_code}
        value={text}
        maxLength={MAX_CHARS}
        rows={2}
        onChange={(e) => change(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) submit(e)
        }}
        placeholder={t('speak.placeholder')}
        className="border-line-strong bg-canvas focus-visible:outline-primary w-full resize-y rounded-[var(--radius-md)] border p-3"
      />
      <div className="flex items-center justify-between gap-2">
        <span className="text-muted text-xs">
          {t('speak.hint')} · {text.length}/{MAX_CHARS}
        </span>
        <Button type="submit" loading={send.isPending} disabled={!text.trim()}>
          <Send /> {send.isError ? t('speak.retry') : t('speak.send')}
        </Button>
      </div>
    </form>
  )
}
