import { useEffect } from 'react'
import type { components } from '@lingua/api-client'
import { PHOTOS, type PhotoKey } from '@/components/media/photos'
import type { Me } from '@/features/auth/session'

/**
 * Per-school configuration of the interface (docs/DESIGN_SYSTEM.md §Apparence d'école).
 * The school stores two keys (`schools.settings.appearance`); each key maps here to CSS
 * variables set on <html>, so every screen follows the school without knowing about it:
 *   --school-accent   main colour (hex), the hero band and the brand mark
 *   --primary-light   same colour as an "r g b" triplet (Tailwind `bg-primary/10` needs it)
 *   --primary-dark    its light tint; index.css makes --primary the one of the current theme
 *   --school-photo    url() of the welcome photo
 *   --school-name     the school's name as a CSS string (the visible name is rendered as text)
 * Colours are a closed list: white text keeps at least 7:1 on each of them, and their 45 %
 * tint keeps at least 4.5:1 on the dark surface.
 */
export type Appearance = components['schemas']['Appearance']
export type AccentKey = Appearance['accent']
export type SchoolPhotoKey = Appearance['photo']

export const ACCENTS: Record<AccentKey, { hex: string; label: string }> = {
  petrole: { hex: '#0B4F5E', label: 'Pétrole' },
  indigo: { hex: '#3A2F7D', label: 'Indigo' },
  bordeaux: { hex: '#7A2638', label: 'Bordeaux' },
  sapin: { hex: '#1F5A3A', label: 'Sapin' },
  outremer: { hex: '#1B4A9C', label: 'Outremer' },
  ardoise: { hex: '#2B3640', label: 'Ardoise' },
}

/** Licensed, self-hosted photos only (credits in public/images/credits.json). */
export const SCHOOL_PHOTOS: Record<SchoolPhotoKey, PhotoKey> = {
  library: 'hero-student',
  classroom: 'hero-teacher',
  desk: 'cover-default',
}

export const DEFAULT_APPEARANCE: Appearance = { accent: 'petrole', photo: 'library' }

export interface SchoolTheme {
  /** Display name, or null for an autonomous learner / the platform (Lingua AI's own look). */
  name: string | null
  appearance: Appearance
}

/**
 * Staff follow their school. A learner follows their school when they belong to exactly one;
 * with none or several, the neutral Lingua AI look avoids favouring one school over another.
 */
export function themeFor(me: Me | null | undefined): SchoolTheme {
  if (me?.school) return { name: me.school.name, appearance: me.school.appearance }
  const only = me?.memberships.length === 1 ? me.memberships[0] : undefined
  if (only) return { name: only.school_name, appearance: only.appearance }
  return { name: null, appearance: DEFAULT_APPEARANCE }
}

function triplet(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

/** Mix with white in sRGB: enough for a tint whose contrast is checked on the fixed list above. */
function tint([r, g, b]: [number, number, number], share: number): [number, number, number] {
  const mix = (c: number) => Math.round(c * share + 255 * (1 - share))
  return [mix(r), mix(g), mix(b)]
}

export function themeVariables(theme: SchoolTheme): Record<string, string> {
  const accent = ACCENTS[theme.appearance.accent] ?? ACCENTS.petrole
  const rgb = triplet(accent.hex)
  const photo = PHOTOS[SCHOOL_PHOTOS[theme.appearance.photo] ?? 'hero-student']
  return {
    '--school-accent': accent.hex,
    '--primary-light': rgb.join(' '),
    '--primary-dark': tint(rgb, 0.45).join(' '),
    '--school-photo': `url("${photo.src}")`,
    '--school-name': JSON.stringify(theme.name ?? 'Lingua AI'),
  }
}

export function applySchoolTheme(theme: SchoolTheme, root: HTMLElement = document.documentElement): () => void {
  const vars = themeVariables(theme)
  for (const [name, value] of Object.entries(vars)) root.style.setProperty(name, value)
  return () => {
    for (const name of Object.keys(vars)) root.style.removeProperty(name)
  }
}

/** Applies the school's variables while a space is shown; the login pages get the defaults back. */
export function useSchoolTheme(me: Me | null | undefined): SchoolTheme {
  const theme = themeFor(me)
  const { accent, photo } = theme.appearance
  useEffect(
    () => applySchoolTheme({ name: theme.name, appearance: { accent, photo } }),
    [theme.name, accent, photo],
  )
  return theme
}

export function schoolPhotoKey(theme: SchoolTheme): PhotoKey {
  return SCHOOL_PHOTOS[theme.appearance.photo] ?? 'hero-student'
}
