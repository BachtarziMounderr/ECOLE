import type { TFunction } from 'i18next'
import { ApiError } from '@/lib/api'

/** User-facing message for any thrown error. Server problem details are already in French. */
export function errorMessage(err: unknown, t: TFunction): string {
  if (err instanceof ApiError) {
    const fieldCode = err.problem.errors?.[0]?.code
    if (err.code === 'weak_password' && fieldCode && t(`errors.${fieldCode}`) !== `errors.${fieldCode}`) {
      return t(`errors.${fieldCode}`)
    }
    if (err.code === 'rate_limited') return t('errors.rate_limited')
    if (err.problem.detail) return err.problem.detail
    if (err.code === 'validation_error') {
      const msg = err.problem.errors?.find((e) => t(`errors.${e.message}`) !== `errors.${e.message}`)
      if (msg) return t(`errors.${msg.message}`)
    }
    return t('errors.generic')
  }
  if (err instanceof TypeError) return t('errors.network')
  return t('errors.generic')
}
