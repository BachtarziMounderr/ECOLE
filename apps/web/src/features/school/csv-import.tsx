import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileUp } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Figure, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDateTime, formatNumber } from '@/lib/format'
import { refreshSchool, type ImportOut } from './shared'

type Row = ImportOut['rows'][number]

const ROW_STYLE: Record<Row['status'], string> = {
  valid: 'border-success/50 bg-success/10',
  existing_account_will_link: 'border-info/50 bg-info/10',
  error: 'border-danger/50 bg-danger/10',
  duplicate_in_file: 'border-warning/50 bg-warning/10',
}

async function download(path: string, filename: string) {
  const response = await fetch(path, { credentials: 'same-origin' })
  if (!response.ok) throw new Error(String(response.status))
  const url = URL.createObjectURL(await response.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export function CsvImport() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const inputId = useId()
  const fileRef = useRef<HTMLInputElement>(null)
  const [importId, setImportId] = useState<string | null>(null)
  const [skipErrors, setSkipErrors] = useState(false)
  const [consent, setConsent] = useState(false)

  const current = useQuery({
    queryKey: ['school', 'imports', importId],
    enabled: Boolean(importId),
    queryFn: () => unwrap(api.GET('/api/v1/school/imports/{import_id}', { params: { path: { import_id: importId ?? '' } } })),
    // The worker creates the accounts: follow its progress.
    refetchInterval: (q) => (q.state.data?.status === 'processing' ? 1500 : false),
  })
  const history = useQuery({
    queryKey: ['school', 'imports', 'list'],
    queryFn: () => unwrap(api.GET('/api/v1/school/imports', { params: { query: { limit: 10 } } })),
  })
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData()
      body.append('file', file)
      // openapi-fetch would JSON-encode: send the multipart body ourselves.
      return unwrap(
        api.POST('/api/v1/school/imports', {
          body: body as unknown as { file: string },
          bodySerializer: (b) => b as unknown as FormData,
        }),
      )
    },
    onSuccess: async (data) => {
      setImportId(data.id)
      setSkipErrors(false)
      setConsent(false)
      queryClient.setQueryData(['school', 'imports', data.id], data)
      await queryClient.invalidateQueries({ queryKey: ['school', 'imports', 'list'] })
    },
    onSettled: () => {
      if (fileRef.current) fileRef.current.value = ''
    },
  })
  const confirm = useMutation({
    mutationFn: (id: string) =>
      unwrap(api.POST('/api/v1/school/imports/{import_id}/confirm', { params: { path: { import_id: id } }, body: { skip_error_rows: skipErrors, guardian_consent_attested: consent } })),
    onSuccess: async (data) => {
      queryClient.setQueryData(['school', 'imports', data.id], data)
      toast.success(t('school.imports.started'))
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })

  const report = current.data
  return (
    <div className="flex flex-col gap-8">
      <Section title={t('school.imports.uploadTitle')} description={t('school.imports.uploadHelp')}>
        <div className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5">
          <ul className="text-muted list-disc ps-5 text-sm leading-6">
            <li>{t('school.imports.ruleColumns')}</li>
            <li>{t('school.imports.ruleClass')}</li>
            <li>{t('school.imports.ruleLimits')}</li>
            <li>{t('school.imports.ruleExisting')}</li>
          </ul>
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor={inputId} className="sr-only">
              {t('school.imports.choose')}
            </label>
            <input
              id={inputId}
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              className="sr-only"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) upload.mutate(file)
              }}
            />
            <Button onClick={() => fileRef.current?.click()} loading={upload.isPending}>
              <FileUp /> {t('school.imports.choose')}
            </Button>
            <Button
              variant="secondary"
              onClick={() => download('/api/v1/school/imports/template', 'modele-import-eleves.csv').catch(() => toast.error(t('errors.generic')))}
            >
              <Download /> {t('school.imports.template')}
            </Button>
          </div>
          {upload.isError ? <Alert tone="error">{errorMessage(upload.error, t)}</Alert> : null}
        </div>
      </Section>

      {report ? (
        <Section
          title={t('school.imports.reportTitle', { file: report.filename })}
          actions={
            <Button
              variant="secondary"
              onClick={() => download(`/api/v1/school/imports/${report.id}/report`, 'rapport-import.csv').catch(() => toast.error(t('errors.generic')))}
            >
              <Download /> {t('school.imports.downloadReport')}
            </Button>
          }
        >
          <dl className="grid gap-4 sm:grid-cols-3">
            <Figure label={t('school.imports.total')} value={formatNumber(report.total_rows)} />
            <Figure label={t('school.imports.valid')} value={formatNumber(report.valid_rows)} />
            <Figure label={t('school.imports.errors')} value={formatNumber(report.error_rows)} />
          </dl>
          <ImportStatusPanel
            report={report}
            skipErrors={skipErrors}
            setSkipErrors={setSkipErrors}
            consent={consent}
            setConsent={setConsent}
            confirming={confirm.isPending}
            onConfirm={() => confirm.mutate(report.id)}
          />
          <Table label={t('school.imports.rows')}>
            <thead>
              <tr>
                <th scope="col">{t('school.imports.line')}</th>
                <th scope="col">{t('school.person.name')}</th>
                <th scope="col">{t('school.students.class')}</th>
                <th scope="col">{t('school.imports.rowStatus')}</th>
              </tr>
            </thead>
            <tbody>
              {report.rows.map((row) => (
                <tr key={row.line}>
                  <td className="tabular-nums">{row.line}</td>
                  <td>
                    <div className="font-medium">
                      {row.data.first_name} {row.data.last_name}
                    </div>
                    <div className="text-muted text-xs">{row.data.email}</div>
                  </td>
                  <td>
                    {row.data.class}
                    {row.data.group ? <span className="text-muted"> · {row.data.group}</span> : null}
                  </td>
                  <td>
                    <Badge className={ROW_STYLE[row.status]}>{t(`school.imports.status.${row.status}`)}</Badge>
                    {row.errors.length ? (
                      <ul className="text-danger mt-1 text-xs">
                        {row.errors.map((e) => (
                          <li key={`${e.column}-${e.code}`}>{t(`school.imports.error.${e.code}`, { defaultValue: e.code, column: e.column })}</li>
                        ))}
                      </ul>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Section>
      ) : null}

      <Section title={t('school.imports.history')}>
        {history.isPending ? <Skeleton className="h-20" /> : null}
        {history.data?.items.length === 0 ? <p className="text-muted">{t('school.imports.noHistory')}</p> : null}
        {history.data?.items.length ? (
          <Table label={t('school.imports.history')}>
            <thead>
              <tr>
                <th scope="col">{t('school.imports.file')}</th>
                <th scope="col">{t('school.imports.date')}</th>
                <th scope="col">{t('school.imports.valid')}</th>
                <th scope="col">{t('school.codes.status')}</th>
                <th scope="col">
                  <span className="sr-only">{t('school.common.actions')}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {history.data.items.map((i) => (
                <tr key={i.id}>
                  <td className="font-medium">{i.filename}</td>
                  <td>{formatDateTime(i.created_at)}</td>
                  <td className="tabular-nums">
                    {i.valid_rows} / {i.total_rows}
                  </td>
                  <td>{t(`school.imports.state.${i.status}`)}</td>
                  <td className="text-end">
                    <Button size="sm" variant="ghost" onClick={() => setImportId(i.id)}>
                      {t('school.imports.open')}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : null}
      </Section>
    </div>
  )
}

function ImportStatusPanel({
  report,
  skipErrors,
  setSkipErrors,
  consent,
  setConsent,
  confirming,
  onConfirm,
}: {
  report: ImportOut
  skipErrors: boolean
  setSkipErrors: (v: boolean) => void
  consent: boolean
  setConsent: (v: boolean) => void
  confirming: boolean
  onConfirm: () => void
}) {
  const { t } = useTranslation()
  if (report.status === 'processing') {
    return (
      <Alert tone="info">
        <span role="status">{t('school.imports.processing')}</span>
      </Alert>
    )
  }
  if (report.status === 'completed') {
    const r = report.result
    return (
      <Alert tone="success">
        <span role="status">
          {t('school.imports.done', {
            created: r.created ?? 0,
            linked: r.linked ?? 0,
            already: r.already_enrolled ?? 0,
            failed: r.failed ?? 0,
          })}
        </span>
      </Alert>
    )
  }
  if (report.status === 'failed') return <Alert tone="error">{t('school.imports.failed')}</Alert>
  const hasErrors = report.status === 'has_errors'
  return (
    <div className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-md)] border p-5">
      <p>{hasErrors ? t('school.imports.hasErrors') : t('school.imports.allValid', { count: report.valid_rows })}</p>
      {hasErrors && report.valid_rows > 0 ? (
        <Checkbox
          label={t('school.imports.skipErrors', { count: report.valid_rows })}
          checked={skipErrors}
          onChange={(e) => setSkipErrors(e.target.checked)}
        />
      ) : null}
      <Checkbox label={t('school.imports.consent')} checked={consent} onChange={(e) => setConsent(e.target.checked)} />
      <Button
        className="self-start"
        loading={confirming}
        disabled={report.valid_rows === 0 || (hasErrors && !skipErrors) || !consent}
        onClick={onConfirm}
      >
        {t('school.imports.confirm', { count: report.valid_rows })}
      </Button>
    </div>
  )
}
