import { createFileRoute } from '@tanstack/react-router'
import { AccountPage } from '@/features/account/page'

export const Route = createFileRoute('/school/account')({ component: Account })

function Account() {
  const { me } = Route.useRouteContext()
  return <AccountPage me={me} />
}
