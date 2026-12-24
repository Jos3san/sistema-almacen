/** Tests for the leave guard: unsaved work asks before leaving the screen. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { navigate, useLeaveGuard, useRoute } from './router'

// Tell React this is a test, so act() waits for effects.
;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function Draft({ dirty }: { dirty: boolean }) {
  const route = useRoute()
  useLeaveGuard(dirty ? 'Hay cambios sin guardar' : null)
  return <p>{route.name}</p>
}

let root: Root
let container: HTMLElement

function show(dirty: boolean) {
  act(() => root.render(<Draft dirty={dirty} />))
}

beforeEach(() => {
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {}) // jsdom has no scrolling
  window.history.replaceState(null, '', '/pedidos/nuevo')
  container = document.createElement('div')
  root = createRoot(container)
})

afterEach(() => {
  act(() => root.unmount())
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('useLeaveGuard', () => {
  it('stays on the screen when the person does not want to lose the draft', () => {
    show(true)
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    act(() => navigate('/'))
    expect(window.location.pathname).toBe('/pedidos/nuevo')
    expect(container.textContent).toBe('newOrder')
  })

  it('leaves when the person accepts', () => {
    show(true)
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    act(() => navigate('/'))
    expect(window.location.pathname).toBe('/')
    expect(container.textContent).toBe('home')
  })

  it('puts the address back when the phone back button is refused', () => {
    show(true)
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    act(() => {
      window.history.pushState(null, '', '/') // what the browser does on "back"
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(window.location.pathname).toBe('/pedidos/nuevo')
    expect(container.textContent).toBe('newOrder')
  })

  it('still asks when one of two forms was saved, and asks only once', () => {
    function TwoForms({ first }: { first: boolean }) {
      return (
        <>
          <Draft dirty={first} />
          <Draft dirty />
        </>
      )
    }
    act(() => root.render(<TwoForms first />))
    act(() => root.render(<TwoForms first={false} />))
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    act(() => navigate('/'))
    expect(window.location.pathname).toBe('/pedidos/nuevo')
    act(() => root.render(<TwoForms first />))
    confirm.mockClear().mockReturnValue(true)
    act(() => navigate('/'))
    expect(window.location.pathname).toBe('/')
    expect(confirm).toHaveBeenCalledOnce()
  })

  it('does not ask without unsaved work, nor when forced after saving', () => {
    const confirm = vi.spyOn(window, 'confirm')
    show(false)
    act(() => navigate('/stock'))
    window.history.replaceState(null, '', '/pedidos/nuevo')
    show(true)
    act(() => navigate('/pedidos/1', { force: true }))
    expect(confirm).not.toHaveBeenCalled()
    expect(window.location.pathname).toBe('/pedidos/1')
  })
})
