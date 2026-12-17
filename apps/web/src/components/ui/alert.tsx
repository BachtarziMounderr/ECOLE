import { CircleAlert, CircleCheck, Info } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

type Tone = 'error' | 'success' | 'info'

const tones: Record<Tone, { cls: string; Icon: typeof Info }> = {
  error: { cls: 'border-danger/40 bg-danger/8 text-fg [&>svg]:text-danger', Icon: CircleAlert },
  success: { cls: 'border-success/40 bg-success/8 text-fg [&>svg]:text-success', Icon: CircleCheck },
  info: { cls: 'border-info/40 bg-info/8 text-fg [&>svg]:text-info', Icon: Info },
}

export function Alert({
  tone = 'info',
  title,
  children,
  className,
}: {
  tone?: Tone
  title?: string
  children?: ReactNode
  className?: string
}) {
  const { cls, Icon } = tones[tone]
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('flex gap-3 rounded-[var(--radius-md)] border p-3 text-sm', cls, className)}
    >
      <Icon aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
      <div className="flex flex-col gap-0.5">
        {title ? <p className="font-semibold">{title}</p> : null}
        {children ? <div>{children}</div> : null}
      </div>
    </div>
  )
}
