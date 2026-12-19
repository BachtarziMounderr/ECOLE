import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Table } from '@/components/layout/page'

const W = 640
const H = 220
const PAD = { top: 14, right: 16, bottom: 28, left: 40 }
const plotW = W - PAD.left - PAD.right
const plotH = H - PAD.top - PAD.bottom

export interface Series {
  label: string
  values: (number | null)[]
  /** Fixed slot of the chart palette: identity follows the series, never its rank. */
  slot: 1 | 2
  dashed?: boolean
}

export function formatWeek(week: string, locale: string): string {
  return new Date(`${week}T12:00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'short' })
}

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '–' : `${Math.round(v)} %`)

/** Average scores (0-100) per week. One or two series on a single 0-100 axis; a missing week is a
 * gap, never a zero. Legend for two series, crosshair tooltip, and the same figures as a table. */
export function WeeklyScores({ weeks, series, title }: { weeks: string[]; series: Series[]; title: string }) {
  const { t, i18n } = useTranslation()
  const [hover, setHover] = useState<number | null>(null)
  const titleId = useId()
  if (weeks.length < 2) return null
  const x = (i: number) => PAD.left + (i / (weeks.length - 1)) * plotW
  const y = (v: number) => PAD.top + (1 - v / 100) * plotH
  const anyValue = series.some((s) => s.values.some((v) => v !== null))

  function segments(values: (number | null)[]): string {
    let d = ''
    let open = false
    values.forEach((v, i) => {
      if (v === null) {
        open = false
        return
      }
      d += `${open ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `
      open = true
    })
    return d.trim()
  }

  function onMove(event: React.PointerEvent<SVGRectElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const ratio = (event.clientX - box.left) / box.width
    setHover(Math.max(0, Math.min(weeks.length - 1, Math.round(ratio * (weeks.length - 1)))))
  }

  const stroke = (s: Series) => (s.slot === 1 ? 'stroke-chart-1' : 'stroke-chart-2')
  const fill = (s: Series) => (s.slot === 1 ? 'fill-chart-1' : 'fill-chart-2')
  const tickEvery = weeks.length > 8 ? 3 : 2

  return (
    <figure className="flex flex-col gap-3" aria-labelledby={titleId}>
      <figcaption id={titleId} className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
        <span className="font-medium">{title}</span>
        {series.length > 1
          ? series.map((s) => (
              <span key={s.label} className="flex items-center gap-2">
                <svg width="22" height="8" aria-hidden="true">
                  <line x1="1" y1="4" x2="21" y2="4" className={stroke(s)} strokeWidth="2.5" strokeDasharray={s.dashed ? '5 4' : undefined} strokeLinecap="round" />
                </svg>
                {s.label}
              </span>
            ))
          : null}
      </figcaption>
      {anyValue ? (
        <div className="relative">
          <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={t('progress.chart.aria', { title })}>
            {[0, 25, 50, 75, 100].map((v) => (
              <g key={v}>
                <line x1={PAD.left} x2={PAD.left + plotW} y1={y(v)} y2={y(v)} className="stroke-line" strokeWidth="1" />
                <text x={PAD.left - 6} y={y(v) + 4} textAnchor="end" className="fill-muted text-[13px]">
                  {v}
                </text>
              </g>
            ))}
            {weeks.map((w, i) =>
              (weeks.length - 1 - i) % tickEvery === 0 ? (
                <text key={w} x={x(i)} y={H - 8} textAnchor="middle" className="fill-muted text-[13px]">
                  {formatWeek(w, i18n.language)}
                </text>
              ) : null,
            )}
            {series.map((s) => (
              <g key={s.label}>
                <path d={segments(s.values)} fill="none" className={stroke(s)} strokeWidth="2" strokeDasharray={s.dashed ? '6 5' : undefined} strokeLinejoin="round" strokeLinecap="round" />
                {s.values.map((v, i) =>
                  v === null ? null : <circle key={i} cx={x(i)} cy={y(v)} r="4" className={`${fill(s)} stroke-surface`} strokeWidth="2" />,
                )}
              </g>
            ))}
            {hover !== null ? (
              <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + plotH} className="stroke-line-strong" strokeWidth="1" pointerEvents="none" />
            ) : null}
            <rect x={PAD.left} y={PAD.top} width={plotW} height={plotH} fill="transparent" onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
          </svg>
          {hover !== null ? (
            <div
              className="border-line bg-surface pointer-events-none absolute top-2 rounded-[var(--radius-md)] border px-3 py-2 text-sm shadow-[var(--shadow-1)]"
              style={{ insetInlineStart: `${Math.min((x(hover) / W) * 100, 66)}%` }}
            >
              <p className="font-medium">{t('progress.chart.weekOf', { date: formatWeek(weeks[hover] ?? '', i18n.language) })}</p>
              {series.map((s) => (
                <p key={s.label}>
                  {s.label} : {pct(s.values[hover])}
                </p>
              ))}
            </div>
          ) : null}
        </div>
      ) : (
        <p className="text-muted p-4">{t('progress.chart.empty')}</p>
      )}
      <details className="text-sm">
        <summary className="text-primary cursor-pointer">{t('progress.chart.table')}</summary>
        <div className="mt-2 max-h-64 overflow-y-auto">
          <Table label={title}>
            <thead>
              <tr>
                <th scope="col">{t('progress.chart.week')}</th>
                {series.map((s) => (
                  <th key={s.label} scope="col">
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {weeks.map((w, i) => (
                <tr key={w}>
                  <td>{formatWeek(w, i18n.language)}</td>
                  {series.map((s) => (
                    <td key={s.label} className="tabular-nums">
                      {pct(s.values[i])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </details>
    </figure>
  )
}

/** A count per week (reviews, exercises). Single series: no legend; value in each bar's label. */
export function WeeklyCounts({ weeks, values, label, bar }: { weeks: string[]; values: number[]; label: string; bar: (count: number, week: string) => string }) {
  const { i18n } = useTranslation()
  const max = Math.max(1, ...values)
  return (
    <ol className="flex h-32 items-end gap-1.5" aria-label={label}>
      {weeks.map((week, i) => {
        const count = values[i] ?? 0
        const text = bar(count, formatWeek(week, i18n.language))
        return (
          <li key={week} className="group flex h-full flex-1 flex-col items-center justify-end gap-1" title={text}>
            <span className="sr-only">{text}</span>
            <span aria-hidden="true" className="text-muted text-xs tabular-nums opacity-0 group-hover:opacity-100">
              {count}
            </span>
            <span
              aria-hidden="true"
              className="bg-chart-1 w-full rounded-t-[4px]"
              style={{ blockSize: count ? `${Math.max(6, (count / max) * 100)}%` : '2px', opacity: count ? 1 : 0.25 }}
            />
          </li>
        )
      })}
    </ol>
  )
}
