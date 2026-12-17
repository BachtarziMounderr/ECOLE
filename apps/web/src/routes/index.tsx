import { createFileRoute, redirect } from '@tanstack/react-router'
import { homeFor, meQuery } from '@/features/auth/session'

/** Entry point: send each person to their own space, or to the login page. */
export const Route = createFileRoute('/')({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    throw redirect({ to: me ? homeFor(me) : '/login' })
  },
})
