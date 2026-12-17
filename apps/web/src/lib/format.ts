/** Dates are stored in UTC and shown in the viewer's time zone (Algeria by default). */
export function formatDateTime(iso: string | null | undefined, timeZone = 'Africa/Algiers'): string {
  if (!iso) return ''
  return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short', timeZone }).format(
    new Date(iso),
  )
}

export function formatDate(iso: string | null | undefined, timeZone = 'Africa/Algiers'): string {
  if (!iso) return ''
  return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeZone }).format(new Date(iso))
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat('fr-FR').format(n)
}
