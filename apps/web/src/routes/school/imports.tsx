import { createFileRoute } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { CsvImport } from '@/features/school/csv-import'

export const Route = createFileRoute('/school/imports')({ component: ImportsPage })

function ImportsPage() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('school.imports.title')} description={t('school.imports.description')} />
      <CsvImport />
    </div>
  )
}
