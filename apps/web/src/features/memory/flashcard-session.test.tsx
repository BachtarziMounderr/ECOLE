import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FlashcardSession } from './flashcard-session'
import type { Card } from './memory'

const card: Card = {
  learner_notion_id: '0190a0a0-0000-7000-8000-000000000001',
  language_code: 'en',
  kind: 'expression',
  front: 'have breakfast',
  back: 'prendre le petit-déjeuner',
  explanation: null,
  examples: ['They have breakfast at 7.'],
  status: 'learning',
  due_at: null,
  interval_days: 1,
  is_new: false,
  personal: false,
  sources: [],
}

describe('FlashcardSession (REQ-SRS-008: recall before reveal)', () => {
  it('hides the answer and the self-ratings until the card is turned', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <FlashcardSession cards={[card]} language="en" />
      </QueryClientProvider>,
    )
    expect(screen.getByText('have breakfast')).toBeInTheDocument()
    expect(screen.queryByText('prendre le petit-déjeuner')).toBeNull()
    expect(screen.queryByText('memory.rating.good')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: /memory.session.reveal/ }))
    expect(screen.getByText('prendre le petit-déjeuner')).toBeInTheDocument()
    expect(screen.getByText('They have breakfast at 7.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /memory.rating/ })).toHaveLength(4)
  })
})
