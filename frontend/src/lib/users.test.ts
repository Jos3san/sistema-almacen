/** Tests for the rules of the user form. */
import { describe, expect, it } from 'vitest'

import { CoreError } from '../api/coreClient'
import { changedFields } from './people'
import { toggleProfile, userBody, userDraft, userProblem, userSaveError } from './users'

const PROFILES = [
  { code: 'seller', name: 'Vendedor', permissions: ['order.create', 'stock.read'] },
  { code: 'courier', name: 'Repartidor', permissions: ['dispatch.deliver', 'stock.read'] },
]
const ANA = { ...userDraft(), name: 'Ana', email: 'ana@example.com' }

describe('userProblem', () => {
  it('needs a name, an email and a password of 12 characters when it is set', () => {
    expect(userProblem(ANA, null)).toBeNull()
    expect(userProblem(ANA, 'x'.repeat(12))).toBeNull()
    expect(userProblem(ANA, 'x'.repeat(11))).toContain('12 caracteres')
    expect(userProblem({ ...ANA, name: ' ' }, null)).toBe('Falta el nombre.')
    expect(userProblem({ ...ANA, email: 'ana@example' }, null)).toBe('Revisa el correo.')
  })
})

describe('userBody', () => {
  it('sends the email in lower case, like the API keeps it', () => {
    expect(userBody({ ...ANA, email: ' Ana@Example.com ' }).email).toBe('ana@example.com')
  })

  it('ticking and unticking is not a change', () => {
    const before = { ...ANA, profiles: ['courier', 'seller'] }
    const after = { ...ANA, profiles: ['seller', 'courier'] }
    expect(changedFields(userBody(before), userBody(after))).toEqual({})
  })
})

describe('toggleProfile', () => {
  it('drops the extra permissions that the profile already includes', () => {
    const draft = { ...ANA, permissions: ['order.create', 'report.view'] }
    const seller = toggleProfile(draft, 'seller', PROFILES)
    expect(seller).toMatchObject({ profiles: ['seller'], permissions: ['report.view'] })
    // Without the profile, the permission is gone too.
    expect(toggleProfile(seller, 'seller', PROFILES)).toMatchObject({
      profiles: [],
      permissions: ['report.view'],
    })
  })
})

describe('userSaveError', () => {
  it('explains the last administrator and the repeated email', () => {
    expect(userSaveError(new CoreError(422, ''), false)).toContain('al menos un usuario activo')
    expect(userSaveError(new CoreError(409, ''), true)).toContain('ese correo')
  })
})
