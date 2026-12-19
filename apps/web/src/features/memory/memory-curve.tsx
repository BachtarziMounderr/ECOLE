import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Table } from '@/components/layout/page'
import type { Curve } from './memory'

const W = 640
const H = 240
const PAD = { top: 16, right: 150, bottom: 30, left: 40 }
const plotW = W - PAD.left - PAD.right
const plotH = H - PAD.top - PAD.bottom

const pct = (v: number) => `${Math.round(v * 100)} %`

function formatDay(value: string, locale: string) {
  return new Date(`${value}T12:00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'short' })
}

/** Estimated memory over the next 30 days (REQ-SRS-012): "if you follow your reviews" vs "if you
 * stop". A pedagogical estimate, labelled as such. Two series: legend + direct end labels, a
 * crosshair tooltip and the same figures as a table. */
export function MemoryCurve({ curve }: { curve: Curve }) {
  const { t, i18n } = useTranslation()
  const [hover, setHover] = useState<number | null>(null)
  const titleId = useId()
  const points = curve.forecast
  const x = (i: number) => PAD.left + (i / (points.length - 1)) * plotW
  const y = (v: number) => PAD.top + (1 - v) * plotH
  const path = (key: 'if_you_review' | 'if_you_stop') =>
    points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join(' ')
  const last = points.length > 1 ? points[points.length - 1] : undefined
  if (!last) return null
  const active = hover === null ? null : points[hover]
  let reviewLabelY = y(last.if_you_review)
  let stopLabelY = y(last.if_you_stop)
  if (Math.abs(reviewLabelY - stopLabelY) < 16) {
    reviewLabelY = Math.min(reviewLabelY, stopLabelY) - 8
    stopLabelY = reviewLabelY + 16
  }

  function onMove(event: React.PointerEvent<SVGRectElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const ratio = (event.clientX - box.left) / box.width
    setHover(Math.max(0, Math.min(points.length - 1, Math.round(ratio * (points.length - 1)))))
  }

  return (
    <figure className="flex flex-col gap-3" aria-labelledby={titleId}>
      <figcaption id={titleId} className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
        <span className="font-medium">{t('memory.curve.title')}</span>
        <span className="flex items-center gap-2">
          <svg width="22" height="8" aria-hidden="true">
            <line x1="1" y1="4" x2="21" y2="4" className="stroke-chart-1" strokeWidth="2.5" strokeLinecap="round" />
          </svg>
          {t('memory.curve.review')}
        </span>
        <span className="flex items-center gap-2">
          <svg width="22" height="8" aria-hidden="true">
            <line x1="1" y1="4" x2="21" y2="4" className="stroke-chart-2" strokeWidth="2.5" strokeDasharray="5 4" strokeLinecap="round" />
          </svg>
          {t('memory.curve.stop')}
        </span>
      </figcaption>
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={t('memory.curve.aria', { review: pct(last.if_you_review), stop: pct(last.if_you_stop) })}>
          {[0, 0.25, 0.5, 0.75, 1].map((v) => (
            <g key={v}>
              <line x1={PAD.left} x2={PAD.left + plotW} y1={y(v)} y2={y(v)} className="stroke-line" strokeWidth="1" />
              <text x={PAD.left - 6} y={y(v) + 4} textAnchor="end" className="fill-muted text-[13px]">
                {Math.round(v * 100)}
              </text>
            </g>
          ))}
          {[0, 10, 20, 30].map((d) =>
            points[d] ? (
              <text key={d} x={x(d)} y={H - 8} textAnchor="middle" className="fill-muted text-[13px]">
                {d === 0 ? t('memory.curve.today') : formatDay(points[d].date, i18n.language)}
              </text>
            ) : null,
          )}
          <path d={path('if_you_stop')} fill="none" className="stroke-chart-2" strokeWidth="2" strokeDasharray="6 5" strokeLinecap="round" />
          <path d={path('if_you_review')} fill="none" className="stroke-chart-1" strokeWidth="2" strokeLinejoin="round" />
          <text x={x(points.length - 1) + 8} y={reviewLabelY + 4} className="fill-fg text-[14px] font-medium">
            {t('memory.curve.reviewShort', { value: pct(last.if_you_review) })}
          </text>
          <text x={x(points.length - 1) + 8} y={stopLabelY + 4} className="fill-fg text-[14px] font-medium">
            {t('memory.curve.stopShort', { value: pct(last.if_you_stop) })}
          </text>
          {active && hover !== null ? (
            <g pointerEvents="none">
              <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + plotH} className="stroke-line-strong" strokeWidth="1" />
              <circle cx={x(hover)} cy={y(active.if_you_review)} r="4.5" className="fill-chart-1 stroke-surface" strokeWidth="2" />
              <circle cx={x(hover)} cy={y(active.if_you_stop)} r="4.5" className="fill-chart-2 stroke-surface" strokeWidth="2" />
            </g>
          ) : null}
          <rect
            x={PAD.left}
            y={PAD.top}
            width={plotW}
            height={plotH}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
          />
        </svg>
        {active && hover !== null ? (
          <div
            className="border-line bg-surface pointer-events-none absolute top-2 rounded-[var(--radius-md)] border px-3 py-2 text-sm shadow-[var(--shadow-1)]"
            style={{ insetInlineStart: `${Math.min((x(hover) / W) * 100, 62)}%` }}
          >
            <p className="font-medium">{formatDay(active.date, i18n.language)}</p>
            <p>{t('memory.curve.reviewShort', { value: pct(active.if_you_review) })}</p>
            <p>{t('memory.curve.stopShort', { value: pct(active.if_you_stop) })}</p>
          </div>
        ) : null}
      </div>
      <p className="text-muted text-xs">{t('memory.curve.estimate')}</p>
      <details className="text-sm">
        <summary className="text-primary cursor-pointer">{t('memory.curve.table')}</summary>
        <div className="mt-2 max-h-64 overflow-y-auto">
          <Table label={t('memory.curve.title')}>
            <thead>
              <tr>
                <th scope="col">{t('memory.curve.date')}</th>
                <th scope="col">{t('memory.curve.review')}</th>
                <th scope="col">{t('memory.curve.stop')}</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.date}>
                  <td>{formatDay(p.date, i18n.language)}</td>
                  <td className="tabular-nums">{pct(p.if_you_review)}</td>
                  <td className="tabular-nums">{pct(p.if_you_stop)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </details>
    </figure>
  )
}

/** Reviews falling due on each of the next 14 days. Single series: no legend, value on hover and
 * in the accessible label of each bar. */
export function UpcomingBars({ days }: { days: Curve['upcoming'] }) {
  const { t, i18n } = useTranslation()
  const max = Math.max(1, ...days.map((d) => d.count))
  return (
    <ol className="flex h-36 items-end gap-1.5" aria-label={t('memory.upcoming.title')}>
      {days.map((day, index) => (
        <li key={day.date} className="group flex h-full flex-1 flex-col items-center justify-end gap-1" title={t('memory.upcoming.bar', { count: day.count, date: formatDay(day.date, i18n.language) })}>
          <span className="sr-only">{t('memory.upcoming.bar', { count: day.count, date: formatDay(day.date, i18n.language) })}</span>
          <span aria-hidden="true" className="text-muted text-xs tabular-nums opacity-0 group-hover:opacity-100">
            {day.count}
          </span>
          <span
            aria-hidden="true"
            className={index === 0 ? 'bg-chart-2 w-full rounded-t-[4px]' : 'bg-chart-1 w-full rounded-t-[4px]'}
            style={{ blockSize: day.count ? `${Math.max(6, (day.count / max) * 100)}%` : '2px', opacity: day.count ? 1 : 0.25 }}
          />
          <span aria-hidden="true" className="text-muted text-[10px]">
            {index === 0 ? t('memory.curve.today') : new Date(`${day.date}T12:00:00`).toLocaleDateString(i18n.language, { weekday: 'narrow' })}
          </span>
        </li>
      ))}
    </ol>
  )
}
