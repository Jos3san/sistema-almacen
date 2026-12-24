/** Tests for the rules of the customer and supplier forms. */
import { describe, expect, it } from 'vitest'

import { CoreError, messageFor } from '../api/coreClient'
import {
  changedFields,
  customerBody,
  customerChanges,
  customerDraft,
  customerProblem,
  saveError,
  supplierDraft,
  supplierProblem,
} from './people'

const ANA = { ...customerDraft(), name: 'Ana' }

describe('customerProblem', () => {
  it('accepts a customer without a document (generic customers)', () => {
    expect(customerProblem(ANA)).toBeNull()
  })

  it.each([
    [{ name: '  ' }, 'Falta el nombre.'],
    [{ documentNumber: '12345678' }, 'Elige el tipo de documento.'],
    [{ documentType: 'DNI' as const }, 'Falta el número de documento.'],
    [{ documentType: 'DNI' as const, documentNumber: '1234567' }, 'El DNI tiene 8 dígitos.'],
    [{ documentType: 'RUC' as const, documentNumber: '12345678' }, 'El RUC tiene 11 dígitos.'],
  ])('rejects %o', (change, message) => {
    expect(customerProblem({ ...ANA, ...change })).toBe(message)
  })

  it('accepts a complete DNI, with spaces around it', () => {
    expect(
      customerProblem({ ...ANA, documentType: 'DNI', documentNumber: ' 12345678 ' }),
    ).toBeNull()
  })
})

describe('customerBody', () => {
  it('sends empty fields as null and trims the text', () => {
    expect(customerBody({ ...ANA, name: ' Ana ', phone: ' ' })).toEqual({
      document_type: null,
      document_number: null,
      name: 'Ana',
      phone: null,
      address: null,
    })
  })
})

describe('customerChanges', () => {
  it('sends only what changed', () => {
    expect(customerChanges(ANA, { ...ANA, phone: '999' })).toEqual({ phone: '999' })
    expect(customerChanges(ANA, ANA)).toEqual({})
  })

  it('sends both document fields when one changes', () => {
    const before = { ...ANA, documentType: 'DNI' as const, documentNumber: '12345678' }
    expect(customerChanges(before, { ...before, documentNumber: '87654321' })).toEqual({
      document_type: 'DNI',
      document_number: '87654321',
    })
  })
})

describe('changedFields', () => {
  it('compares lists by their content', () => {
    expect(changedFields({ profiles: ['a'] }, { profiles: ['a'] })).toEqual({})
    expect(changedFields({ profiles: ['a'] }, { profiles: [] as string[] })).toEqual({
      profiles: [],
    })
  })
})

describe('supplierProblem', () => {
  it('needs a RUC of 11 digits and a name', () => {
    const supplier = { ...supplierDraft(), ruc: '20123456789', name: 'Proveedor' }
    expect(supplierProblem(supplier)).toBeNull()
    expect(supplierProblem({ ...supplier, ruc: '2012' })).toBe('El RUC tiene 11 dígitos.')
    expect(supplierProblem({ ...supplier, name: '' })).toBe('Falta el nombre o razón social.')
  })
})

describe('saveError', () => {
  it('explains a duplicate', () => {
    expect(saveError(new CoreError(409, ''), 'Ya existe', true)).toBe('Ya existe')
  })

  it('warns that a new record may be saved when the answer is lost', () => {
    const lost = new CoreError(0, messageFor(0))
    expect(saveError(lost, '', true)).toContain('puede que se haya guardado')
    // Editing twice leaves the same data: the normal message is enough.
    expect(saveError(lost, '', false)).toBe(messageFor(0))
  })
})
