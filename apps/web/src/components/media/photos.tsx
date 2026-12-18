import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/cn'

/**
 * Self-hosted photos (public/images): no third-party request ever leaves the learner's browser.
 * Sources and licences: public/images/credits.json and docs/DESIGN_SYSTEM.md §Photos.
 * CC BY / BY-SA require attribution: always render <PhotoCredits> next to a displayed photo.
 */
/** `focus` (CSS object-position) keeps the subject in frame when a photo is cropped. */
export const PHOTOS: Record<
  | 'hero-student'
  | 'hero-teacher'
  | 'cover-en'
  | 'cover-en-2'
  | 'cover-de'
  | 'cover-de-2'
  | 'cover-default',
  { src: string; author: string; license: string; source: string; focus?: string }
> = {
  'hero-student': {
    src: '/images/hero-student.webp',
    author: 'Carol M. Highsmith',
    license: 'Domaine public',
    source: 'https://commons.wikimedia.org/wiki/File:LOC_Main_Reading_Room_Highsmith.jpg',
  },
  'hero-teacher': {
    src: '/images/hero-teacher.webp',
    author: 'Dobrislava',
    license: 'CC BY-SA 4.0',
    source: 'https://commons.wikimedia.org/wiki/File:Empty_classroom_2020.jpg',
  },
  'cover-en': {
    src: '/images/cover-en.webp',
    author: 'Diliff',
    license: 'CC BY-SA 3.0',
    source: 'https://commons.wikimedia.org/wiki/File:Tower_bridge_London_Twilight_-_November_2006.jpg',
  },
  'cover-de': {
    src: '/images/cover-de.webp',
    author: 'Thomas Wolf',
    license: 'CC BY-SA 3.0',
    source: 'https://commons.wikimedia.org/wiki/File:Brandenburger_Tor_abends.jpg',
  },
  'cover-en-2': {
    src: '/images/cover-en-2.webp',
    focus: 'center 72%',
    author: 'Grizzlyil',
    license: 'CC BY 4.0',
    source: 'https://commons.wikimedia.org/wiki/File:Big_Ben_and_the_Palace_of_Westminster_at_Blue_Hour.jpg',
  },
  'cover-de-2': {
    src: '/images/cover-de-2.webp',
    focus: 'center 45%',
    author: 'Thomas Wolf',
    license: 'CC BY-SA 3.0 DE',
    source: 'https://commons.wikimedia.org/wiki/File:K%C3%B6lner_Dom_nachts_2013.jpg',
  },
  'cover-default': {
    src: '/images/cover-default.webp',
    author: 'Shixart1985',
    license: 'CC BY 2.0',
    source: 'https://commons.wikimedia.org/wiki/File:Desk_with_notebook_pens_and_glasses.jpg',
  },
}

export type PhotoKey = keyof typeof PHOTOS

const COVERS: Record<string, PhotoKey[]> = {
  en: ['cover-en', 'cover-en-2'],
  de: ['cover-de', 'cover-de-2'],
}

/**
 * A class cover is chosen by language (London for English, Berlin or Cologne for German);
 * the class id picks the variant so two classes of one language rarely look alike, and a
 * class always keeps the same cover.
 */
export function coverFor(languageCode: string, seed = ''): PhotoKey {
  const options = COVERS[languageCode]
  if (!options) return 'cover-default'
  let hash = 0
  for (const char of seed) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return options[hash % options.length] ?? 'cover-default'
}

export function PhotoCredits({ keys, className }: { keys: PhotoKey[]; className?: string }) {
  const { t } = useTranslation()
  const unique = [...new Set(keys)]
  if (!unique.length) return null
  return (
    <p className={cn('text-xs', className)}>
      {t('dashboard.photos', { count: unique.length })}{' '}
      {unique.map((key, i) => (
        <span key={key}>
          {i > 0 ? ' ; ' : null}
          <a href={PHOTOS[key].source} target="_blank" rel="noreferrer noopener" className="underline underline-offset-2">
            {PHOTOS[key].author}
          </a>
          , {PHOTOS[key].license}
        </span>
      ))}
    </p>
  )
}
