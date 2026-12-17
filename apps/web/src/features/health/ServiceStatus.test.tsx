import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import '@/lib/i18n'
import { ServiceStatus } from './ServiceStatus'

function renderWithClient() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ServiceStatus />
    </QueryClientProvider>,
  )
}

describe('ServiceStatus', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows available when the API health check succeeds', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ status: 'ok' })))
    renderWithClient()
    expect(await screen.findByText('Service disponible')).toBeInTheDocument()
  })

  it('shows unavailable when the API is down', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('', { status: 503 }))
    renderWithClient()
    expect(await screen.findByText('Service indisponible')).toBeInTheDocument()
  })
})
