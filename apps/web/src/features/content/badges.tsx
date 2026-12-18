import { useTranslation } from 'react-i18next'
import { Badge } from '@/components/ui/badge'
import type { Scope } from './model'

const STATUS: Record<string, string> = {
  draft: 'border-info/50 bg-info/10',
  published: 'border-success/50 bg-success/10',
  archived: 'border-line-strong bg-sunken',
}

/** REQ-CNT-010: personal/class content and shared content are told apart in words. */
export function ScopeBadge({ scope }: { scope: Scope }) {
  const { t } = useTranslation()
  return <Badge className={scope === 'global' ? 'border-highlight/60 bg-highlight/15' : undefined}>{t(`content.scope.${scope}`)}</Badge>
}

export function PublicationBadge({ status }: { status: string }) {
  const { t } = useTranslation()
  return <Badge className={STATUS[status]}>{t(`content.status.${status}`)}</Badge>
}
