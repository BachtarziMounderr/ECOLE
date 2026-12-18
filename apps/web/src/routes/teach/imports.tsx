import { createFileRoute, redirect } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { CsvImport } from '@/features/school/csv-import'
import { can } from '@/features/school/shared'

export const Route = createFileRoute('/teach/imports')({
  beforeLoad: ({ context }) => {
    if (!can(context.me, 'students.import_csv')) throw redirect({ to: '/teach' })
  },
  component: ImportsPage,
})

function ImportsPage() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('school.imports.title')} description={t('teach.imports.description')} />
      <CsvImport />
    </div>
  )
}
