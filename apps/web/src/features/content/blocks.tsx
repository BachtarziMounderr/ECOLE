import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { FileText, Volume2 } from 'lucide-react'
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { BLOCK_KINDS, fieldErrors, refreshContent, type BlockKind, type BlockOut } from './model'
import { RichText } from './rich-text'

type Json = Record<string, unknown>
type VocabularyItem = { term: string; translation: string; example?: string }
const str = (v: unknown) => (typeof v === 'string' ? v : '')

/** Speech synthesis voices are matched on the course language (REQ-CNT-008: audio by TTS).
 * `voice` is the language's default voice set by the platform (a voice name or a BCP 47 tag);
 * `rate` follows the learner's level in conversations (AI_ARCHITECTURE §6). */
export function speak(text: string, language: string, options: { rate?: number; voice?: string | null } = {}) {
  if (!('speechSynthesis' in window)) return false
  window.speechSynthesis.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = language === 'de' ? 'de-DE' : 'en-GB'
  const wanted = options.voice?.toLowerCase()
  if (wanted) {
    const voices = window.speechSynthesis.getVoices()
    const voice = voices.find((v) => v.name.toLowerCase() === wanted) ?? voices.find((v) => v.lang.toLowerCase() === wanted)
    if (voice) {
      utterance.voice = voice
      utterance.lang = voice.lang
    } else if (/^[a-z]{2,3}-[a-z]{2}$/.test(wanted)) {
      utterance.lang = options.voice ?? utterance.lang
    }
  }
  if (options.rate) utterance.rate = options.rate
  window.speechSynthesis.speak(utterance)
  return true
}

export function ListenButton({ text, language }: { text: string; language: string }) {
  const { t } = useTranslation()
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window
  return (
    <Button type="button" variant="secondary" size="sm" disabled={!supported} onClick={() => speak(text, language)}>
      <Volume2 /> {supported ? t('content.block.listen') : t('content.block.noSpeech')}
    </Button>
  )
}

function DocumentLink({ documentId }: { documentId: string }) {
  const { t } = useTranslation()
  const doc = useQuery({
    queryKey: ['content', 'document', documentId],
    queryFn: () => unwrap(api.GET('/api/v1/content/documents/{document_id}', { params: { path: { document_id: documentId } } })),
  })
  const open = useMutation({
    mutationFn: () => unwrap(api.GET('/api/v1/content/documents/{document_id}/download-url', { params: { path: { document_id: documentId } } })),
    onSuccess: ({ url }) => window.open(url, '_blank', 'noopener,noreferrer'),
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <div className="flex flex-wrap items-center gap-3">
      <FileText className="text-primary size-5" aria-hidden="true" />
      <span className="font-medium">{doc.data?.original_filename ?? t('content.block.documentUnavailable')}</span>
      {doc.data ? <span className="text-muted text-sm">{t('content.documents.pages', { count: doc.data.page_count })}</span> : null}
      <Button type="button" variant="secondary" size="sm" disabled={!doc.data} loading={open.isPending} onClick={() => open.mutate()}>
        {t('content.documents.open')}
      </Button>
    </div>
  )
}

/** A lesson block as the learner reads it. `renderDocument` lets each space open PDFs through
 * its own API (authors and learners do not use the same routes). */
export function BlockView({
  block,
  language,
  renderDocument = (id) => <DocumentLink documentId={id} />,
}: {
  block: BlockOut
  language: string
  renderDocument?: (documentId: string) => ReactNode
}) {
  const { t } = useTranslation()
  const b = block.body as Json
  switch (block.kind) {
    case 'text':
      return <RichText text={str(b.text)} />
    case 'example':
      return (
        <figure className="border-primary flex flex-col gap-1 border-s-4 ps-4">
          <p className="font-display text-lg" lang={language}>
            {str(b.text)}
          </p>
          {b.translation ? <figcaption className="text-muted">{str(b.translation)}</figcaption> : null}
        </figure>
      )
    case 'vocabulary_list': {
      const items = (Array.isArray(b.items) ? b.items : []) as VocabularyItem[]
      return (
        <table className="w-full max-w-2xl text-sm [&_td]:py-1.5 [&_td]:pe-4 [&_th]:pe-4 [&_th]:pb-1 [&_th]:text-start [&_th]:font-medium [&_tr+tr]:border-line [&_tr+tr]:border-t">
          <thead className="text-muted">
            <tr>
              <th scope="col">{t('content.block.term')}</th>
              <th scope="col">{t('content.block.translation')}</th>
              <th scope="col">{t('content.block.example')}</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, i) => (
              <tr key={i}>
                <td className="font-medium" lang={language}>
                  {item.term}
                </td>
                <td>{item.translation}</td>
                <td className="text-muted" lang={language}>
                  {item.example}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )
    }
    case 'audio_tts':
      return (
        <div className="flex flex-col items-start gap-2">
          <p lang={language}>{str(b.text)}</p>
          <ListenButton text={str(b.text)} language={language} />
        </div>
      )
    case 'document':
      return renderDocument(str(b.document_id))
  }
}

function vocabularyToText(items: VocabularyItem[]) {
  return items.map((i) => [i.term, i.translation, i.example].filter(Boolean).join(' | ')).join('\n')
}

/** One item per line: "term | translation | example (optional)". Exported for tests. */
export function parseVocabulary(text: string): VocabularyItem[] {
  return text
    .split('\n')
    .map((line) => line.split('|').map((part) => part.trim()))
    .flatMap(([term, translation = '', example]) => (term ? [example ? { term, translation, example } : { term, translation }] : []))
}

function bodyOf(kind: BlockKind, v: { text: string; translation: string; vocabulary: string; documentId: string }): Json {
  switch (kind) {
    case 'text':
    case 'audio_tts':
      return { text: v.text }
    case 'example':
      return v.translation.trim() ? { text: v.text, translation: v.translation } : { text: v.text }
    case 'vocabulary_list':
      return { items: parseVocabulary(v.vocabulary) }
    case 'document':
      return { document_id: v.documentId }
  }
}

/** Add or edit a lesson block. A PDF block can only point to a document whose text was read. */
export function BlockDialog({ lessonId, block, open, onOpenChange }: { lessonId: string; block?: BlockOut; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const textId = useId()
  const b = (block?.body ?? {}) as Json
  const [kind, setKind] = useState<BlockKind>(block?.kind ?? 'text')
  const [text, setText] = useState(str(b.text))
  const [translation, setTranslation] = useState(str(b.translation))
  const [vocabulary, setVocabulary] = useState(vocabularyToText((Array.isArray(b.items) ? b.items : []) as VocabularyItem[]))
  const [documentId, setDocumentId] = useState(str(b.document_id))
  const documents = useQuery({
    queryKey: ['content', 'documents'],
    queryFn: () => unwrap(api.GET('/api/v1/content/documents')),
    enabled: kind === 'document',
  })
  const usable = documents.data?.filter((d) => d.extraction_status === 'done' || d.id === documentId) ?? []
  const save = useMutation({
    mutationFn: () => {
      const body = bodyOf(kind, { text, translation, vocabulary, documentId })
      return block
        ? unwrap(api.PATCH('/api/v1/content/blocks/{block_id}', { params: { path: { block_id: block.id } }, body: { body } }))
        : unwrap(api.POST('/api/v1/content/lessons/{lesson_id}/blocks', { params: { path: { lesson_id: lessonId } }, body: { kind, body } }))
    },
    onSuccess: async () => {
      toast.success(block ? t('content.block.saved') : t('content.block.created'))
      onOpenChange(false)
      await refreshContent(queryClient)
    },
  })
  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate()
  }
  const multiline = kind === 'text' || kind === 'vocabulary_list'
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={block ? t('content.block.edit') : t('content.block.add')} wide>
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        {save.isError ? (
          <Alert tone="error" title={errorMessage(save.error, t)}>
            {fieldErrors(save.error).length ? (
              <ul className="list-disc ps-5">
                {fieldErrors(save.error).map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            ) : null}
          </Alert>
        ) : null}
        <SelectField label={t('content.block.kind')} value={kind} disabled={Boolean(block)} onChange={(e) => setKind(e.target.value as BlockKind)}>
          {BLOCK_KINDS.map((k) => (
            <option key={k} value={k}>
              {t(`content.blockKind.${k}`)}
            </option>
          ))}
        </SelectField>
        {kind === 'document' ? (
          documents.isPending ? null : usable.length ? (
            <SelectField label={t('content.block.document')} value={documentId} onChange={(e) => setDocumentId(e.target.value)} hint={t('content.block.documentHint')}>
              <option value="">{t('content.block.chooseDocument')}</option>
              {usable.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename}
                </option>
              ))}
            </SelectField>
          ) : (
            <Alert tone="info">
              {t('content.block.noDocument')}{' '}
              <Link to="/content/documents" className="text-primary font-medium underline underline-offset-4">
                {t('content.documents.title')}
              </Link>
            </Alert>
          )
        ) : multiline ? (
          <div className="flex flex-col gap-1.5">
            <label htmlFor={textId} className="text-sm font-medium">
              {kind === 'text' ? t('content.block.text') : t('content.block.vocabulary')}
            </label>
            <textarea
              id={textId}
              rows={kind === 'text' ? 10 : 8}
              aria-describedby={`${textId}-hint`}
              className="border-line-strong bg-surface rounded-[var(--radius-sm)] border p-3"
              value={kind === 'text' ? text : vocabulary}
              onChange={(e) => (kind === 'text' ? setText(e.target.value) : setVocabulary(e.target.value))}
            />
            <p id={`${textId}-hint`} className="text-muted text-sm">
              {kind === 'text' ? t('content.block.textHint') : t('content.block.vocabularyHint')}
            </p>
          </div>
        ) : (
          <>
            <TextField
              label={kind === 'audio_tts' ? t('content.block.spoken') : t('content.block.sentence')}
              hint={kind === 'audio_tts' ? t('content.block.spokenHint') : undefined}
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={1000}
            />
            {kind === 'example' ? (
              <TextField label={t('content.block.translation')} optional value={translation} onChange={(e) => setTranslation(e.target.value)} maxLength={1000} />
            ) : null}
          </>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" loading={save.isPending}>
            {block ? t('common.save') : t('content.block.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
