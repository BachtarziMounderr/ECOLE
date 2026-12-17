import { useTranslation } from 'react-i18next'

/**
 * The product's core idea drawn once on page load (single orchestrated moment):
 * memory decays, each review at the right time lifts it and the decay slows down.
 */
export function ForgettingCurve() {
  const { t } = useTranslation()
  // Each segment: decay after a review; reviews at x = 90, 200, 360.
  const path =
    'M20 40 C 45 120, 70 150, 90 160 L 90 52 C 125 110, 165 128, 200 134 L 200 48 C 260 85, 320 100, 360 104 L 360 44 C 430 60, 500 66, 580 70'
  return (
    <figure className="flex flex-col gap-4">
      <svg
        viewBox="0 0 600 200"
        role="img"
        aria-labelledby="curve-title"
        className="h-auto w-full overflow-visible"
      >
        <title id="curve-title">{t('brand.curveAlt')}</title>
        <path
          d="M20 40 C 80 150, 200 180, 580 190"
          fill="none"
          strokeWidth="1.5"
          strokeDasharray="4 6"
          className="stroke-primary-fg/35"
        />
        <path
          d={path}
          fill="none"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
          pathLength={1}
          className="stroke-primary-fg [stroke-dasharray:1] [stroke-dashoffset:1] motion-safe:animate-[draw_2.4s_var(--ease-ink)_0.2s_forwards] motion-reduce:[stroke-dashoffset:0]"
        />
        {[90, 200, 360].map((x, i) => (
          <circle
            key={x}
            cx={x}
            cy={[52, 48, 44][i]}
            r="7"
            className="fill-highlight opacity-0 motion-safe:animate-[pop_0.3s_ease-out_forwards] motion-reduce:opacity-100"
            style={{ animationDelay: `${0.7 + i * 0.55}s` }}
          />
        ))}
      </svg>
      <figcaption className="text-primary-fg/80 flex justify-between text-sm">
        <span>{t('brand.curveWithout')}</span>
        <span>{t('brand.curveWith')}</span>
      </figcaption>
      <style>{`@keyframes draw{to{stroke-dashoffset:0}}@keyframes pop{from{opacity:0;transform:scale(.4)}to{opacity:1;transform:scale(1)}}circle{transform-box:fill-box;transform-origin:center}`}</style>
    </figure>
  )
}
