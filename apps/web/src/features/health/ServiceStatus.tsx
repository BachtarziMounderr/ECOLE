import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { apiGet } from '@/lib/api'

export function ServiceStatus() {
  const { t } = useTranslation()
  const { isPending, isError } = useQuery({
    queryKey: ['health'],
    queryFn: () => apiGet<{ status: 'ok' }>('/health'),
  })
  const label = isPending ? t('status.checking') : isError ? t('status.down') : t('status.ok')
  return (
    <p role="status" className="text-sm">
      {label}
    </p>
  )
}
