import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { api } from '@/lib/api'
import { deleteOfflineData } from '@/lib/offline/db'
import { disablePush } from '@/lib/push'
import { clearSnapshot, type Me } from './session'

/** Logout (docs/OFFLINE_SYNC.md §8): this device stops receiving pushes, the session is revoked,
 * and the learner's local data (package, queue, offline profile) is deleted. */
export function useLogout() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: async () => {
      await disablePush()
      await api.POST('/api/v1/auth/logout')
    },
    onSettled: async () => {
      const me = queryClient.getQueryData<Me | null>(['me'])
      clearSnapshot()
      if (me) await deleteOfflineData(me.id).catch(() => undefined)
      queryClient.clear()
      await navigate({ to: '/login', search: { notice: 'loggedOut' } })
    },
  })
}
