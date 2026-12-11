/** Tests for blockEnterSubmit: Enter in a text field does not send the order. */
import type { KeyboardEvent } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { blockEnterSubmit } from './forms'

function press(key: string, target: Element) {
  const event = { key, target, preventDefault: vi.fn() }
  blockEnterSubmit(event as unknown as KeyboardEvent<HTMLFormElement>)
  return event.preventDefault
}

describe('blockEnterSubmit', () => {
  it('stops Enter in a text field', () => {
    expect(press('Enter', document.createElement('input'))).toHaveBeenCalled()
  })

  it('keeps Enter in a text area (new line) and on a button', () => {
    expect(press('Enter', document.createElement('textarea'))).not.toHaveBeenCalled()
    expect(press('Enter', document.createElement('button'))).not.toHaveBeenCalled()
  })

  it('does not touch other keys', () => {
    expect(press('a', document.createElement('input'))).not.toHaveBeenCalled()
  })
})
