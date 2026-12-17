import { z } from 'zod'

/** Shared client-side checks; the server remains the authority on password policy. */
export const passwordPair = z
  .object({
    password: z.string().min(10, 'errors.password_too_short').max(128, 'errors.password_too_long'),
    confirm: z.string().min(1, 'form.required'),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'form.passwordsDiffer' })
