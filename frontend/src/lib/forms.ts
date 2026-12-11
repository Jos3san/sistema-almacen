/** Small helpers for forms on the phone. */
import type { KeyboardEvent } from 'react'

/**
 * Stop Enter (the "Go" key of a phone keyboard) in a text field from sending the
 * whole form: in a long form, Enter in a search box must not confirm an order.
 * Text areas (new line) and buttons keep their normal Enter.
 */
export function blockEnterSubmit(event: KeyboardEvent<HTMLFormElement>) {
  if (event.key === 'Enter' && event.target instanceof HTMLInputElement) {
    event.preventDefault()
  }
}
