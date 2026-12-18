import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { RichText } from './rich-text'

describe('RichText', () => {
  it('renders emphasis and lists as elements', () => {
    const { container } = render(<RichText text={'Read **this** and *that*.\n\n- one\n- two'} />)
    expect(screen.getByText('this').tagName).toBe('STRONG')
    expect(screen.getByText('that').tagName).toBe('EM')
    expect(container.querySelectorAll('li')).toHaveLength(2)
  })

  it('never interprets markup', () => {
    const { container } = render(<RichText text={'<img src=x onerror=alert(1)><script>alert(1)</script>'} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
    expect(container.textContent).toContain('<img src=x')
  })
})
