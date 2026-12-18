import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { FileText, Trash2, Upload } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import type { DocumentOut } from '@/features/content/model'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDate, formatNumber } from '@/lib/format'

export const Route = createFileRoute('/content/documents')({ component: DocumentsPage })

const MAX_MB = 20
const STATUS_STYLE: Record<DocumentOut['extraction_status'], string> = {
  pending: 'border-info/50 bg-info/10',
  processing: 'border-info/50 bg-info/10',
  done: 'border-success/50 bg-success/10',
  no_text: 'border-warning/50 bg-warning/10',
  failed: 'border-danger/50 bg-danger/10',
}

/** REQ-CNT-006: course PDFs. The server reads their text (for the AI drafts) in an isolated
 * process; files are private and opened through short-lived signed links. */
function DocumentsPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const inputId = useId()
  const fileRef = useRef<HTMLInputElement>(null)
  const [deleting, setDeleting] = useState<DocumentOut | null>(null)
  const documents = useQuery({
    queryKey: ['content', 'documents'],
    queryFn: () => unwrap(api.GET('/api/v1/content/documents')),
    refetchInterval: (q) => (q.state.data?.some((d) => d.extraction_status === 'pending' || d.extraction_status === 'processing') ? 2000 : false),
  })
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData()
      body.append('file', file)
      // openapi-fetch would JSON-encode: send the multipart body ourselves.
      return unwrap(
        api.POST('/api/v1/content/documents', {
          body: body as unknown as { file: string },
          bodySerializer: (b) => b as unknown as FormData,
        }),
      )
    },
    onSuccess: async () => {
      toast.success(t('content.documents.uploaded'))
      await queryClient.invalidateQueries({ queryKey: ['content', 'documents'] })
    },
    onSettled: () => {
      if (fileRef.current) fileRef.current.value = ''
    },
  })
  const open = useMutation({
    mutationFn: (id: string) => unwrap(api.GET('/api/v1/content/documents/{document_id}/download-url', { params: { path: { document_id: id } } })),
    onSuccess: ({ url }) => window.open(url, '_blank', 'noopener,noreferrer'),
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const remove = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE('/api/v1/content/documents/{document_id}', { params: { path: { document_id: id } } })),
    onSuccess: async () => {
      toast.success(t('content.documents.deleted'))
      setDeleting(null)
      await queryClient.invalidateQueries({ queryKey: ['content', 'documents'] })
    },
    onError: (err) => {
      setDeleting(null)
      toast.error(errorMessage(err, t))
    },
  })
  function choose(file: File | undefined) {
    if (!file) return
    if (file.size > MAX_MB * 1024 * 1024) {
      toast.error(t('content.documents.tooLarge', { max: MAX_MB }))
      if (fileRef.current) fileRef.current.value = ''
      return
    }
    upload.mutate(file)
  }
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={t('content.documents.title')} description={t('content.documents.help')} />
      <Section title={t('content.documents.uploadTitle')} description={t('content.documents.rules', { max: MAX_MB })}>
        <div className="border-line bg-surface flex flex-wrap items-center gap-3 rounded-[var(--radius-md)] border p-5">
          <label htmlFor={inputId} className="sr-only">
            {t('content.documents.choose')}
          </label>
          <input
            id={inputId}
            ref={fileRef}
            type="file"
            accept="application/pdf,.pdf"
            className="sr-only"
            onChange={(e) => choose(e.target.files?.[0])}
          />
          <Button loading={upload.isPending} onClick={() => fileRef.current?.click()}>
            <Upload /> {t('content.documents.choose')}
          </Button>
          {upload.isError ? <Alert tone="error">{errorMessage(upload.error, t)}</Alert> : null}
        </div>
      </Section>
      <Section title={t('content.documents.listTitle')}>
        {documents.isPending ? (
          <Skeleton className="h-40" />
        ) : documents.isError ? (
          <Alert tone="error">{t('common.loadError')}</Alert>
        ) : documents.data.length === 0 ? (
          <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('content.documents.empty')}</p>
        ) : (
          <Table label={t('content.documents.listTitle')}>
            <thead>
              <tr>
                <th scope="col">{t('content.documents.file')}</th>
                <th scope="col">{t('content.documents.size')}</th>
                <th scope="col">{t('content.documents.text')}</th>
                <th scope="col">{t('content.documents.added')}</th>
                <th scope="col">
                  <span className="sr-only">{t('common.actions')}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {documents.data.map((d) => (
                <tr key={d.id}>
                  <td>
                    <span className="flex items-center gap-2 font-medium">
                      <FileText className="text-primary size-4 shrink-0" aria-hidden="true" />
                      {d.original_filename}
                    </span>
                  </td>
                  <td className="tabular-nums">
                    {t('content.documents.pages', { count: d.page_count })}, {formatNumber(Math.max(1, Math.round(d.size_bytes / 1024)))}&nbsp;Ko
                  </td>
                  <td>
                    <Badge className={STATUS_STYLE[d.extraction_status]}>{t(`content.documents.status.${d.extraction_status}`)}</Badge>
                  </td>
                  <td>{formatDate(d.created_at)}</td>
                  <td>
                    <div className="flex justify-end gap-1">
                      <Button size="sm" variant="secondary" loading={open.isPending && open.variables === d.id} onClick={() => open.mutate(d.id)}>
                        {t('content.documents.open')}
                      </Button>
                      {d.can_delete ? (
                        <Button size="icon" variant="ghost" aria-label={t('content.documents.deleteN', { name: d.original_filename })} onClick={() => setDeleting(d)}>
                          <Trash2 />
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={t('content.documents.deleteTitle')}
        description={t('content.documents.deleteHelp', { name: deleting?.original_filename ?? '' })}
        confirmLabel={t('content.documents.delete')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </div>
  )
}
