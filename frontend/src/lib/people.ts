/** Rules of the customer, supplier and user forms, apart from the screens so they can be tested. */
import { CoreError, type Schemas, mayHaveBeenSaved } from '../api/coreClient'

/** A customer as the form edits it: every field is text, empty = no data. */
export interface CustomerDraft {
  documentType: '' | 'DNI' | 'RUC' | 'CE'
  documentNumber: string
  name: string
  phone: string
  address: string
}

/** A supplier as the form edits it. */
export interface SupplierDraft {
  ruc: string
  name: string
  contact: string
  phone: string
}

export function customerDraft(customer?: Schemas['CustomerOut'], name = ''): CustomerDraft {
  return {
    documentType: (customer?.document_type ?? '') as CustomerDraft['documentType'],
    documentNumber: customer?.document_number ?? '',
    name: customer?.name ?? name,
    phone: customer?.phone ?? '',
    address: customer?.address ?? '',
  }
}

export function supplierDraft(supplier?: Schemas['SupplierOut']): SupplierDraft {
  return {
    ruc: supplier?.ruc ?? '',
    name: supplier?.business_name ?? '',
    contact: supplier?.contact ?? '',
    phone: supplier?.phone ?? '',
  }
}

/** What is wrong with a customer, or null. The API checks the same rules (docs/09). */
export function customerProblem(draft: CustomerDraft): string | null {
  if (!draft.name.trim()) return 'Falta el nombre.'
  const number = draft.documentNumber.trim()
  if (!draft.documentType) return number ? 'Elige el tipo de documento.' : null
  if (!number) return 'Falta el número de documento.'
  if (draft.documentType === 'DNI' && !/^\d{8}$/.test(number)) return 'El DNI tiene 8 dígitos.'
  if (draft.documentType === 'RUC' && !/^\d{11}$/.test(number)) return 'El RUC tiene 11 dígitos.'
  return null
}

export function supplierProblem(draft: SupplierDraft): string | null {
  if (!/^\d{11}$/.test(draft.ruc.trim())) return 'El RUC tiene 11 dígitos.'
  return draft.name.trim() ? null : 'Falta el nombre o razón social.'
}

export function customerBody(draft: CustomerDraft) {
  return {
    document_type: draft.documentType || null,
    document_number: (draft.documentType && draft.documentNumber.trim()) || null,
    name: draft.name.trim(),
    phone: draft.phone.trim() || null,
    address: draft.address.trim() || null,
  }
}

export function supplierBody(draft: SupplierDraft) {
  return {
    business_name: draft.name.trim(),
    contact: draft.contact.trim() || null,
    phone: draft.phone.trim() || null,
  }
}

/**
 * Only the fields that changed: if two people edit the same record, saving a phone
 * does not put back the address the other one just corrected.
 */
export function changedFields<T extends object>(before: T, after: T): Partial<T> {
  const changes: Partial<T> = {}
  for (const key of Object.keys(after) as (keyof T)[]) {
    if (JSON.stringify(before[key]) !== JSON.stringify(after[key])) changes[key] = after[key]
  }
  return changes
}

/** The changes of a customer. The API wants the two document fields together. */
export function customerChanges(before: CustomerDraft, after: CustomerDraft) {
  const body = customerBody(after)
  const changes = changedFields(customerBody(before), body)
  if ('document_type' in changes || 'document_number' in changes) {
    changes.document_type = body.document_type
    changes.document_number = body.document_number
  }
  return changes
}

/** The message after a failed save; duplicate explains what a 409 means in this form. */
export function saveError(caught: unknown, duplicate: string, creating: boolean): string {
  if (!(caught instanceof CoreError)) return 'Algo salió mal.'
  if (caught.status === 409) return duplicate
  if (creating && mayHaveBeenSaved(caught)) {
    return 'No llegó la respuesta y puede que se haya guardado. Búscalo en la lista antes de intentar otra vez.'
  }
  return caught.message
}

export const SAME_DOCUMENT = 'Ya existe un cliente con ese documento (puede estar inactivo).'
export const SAME_RUC = 'Ya existe un proveedor con ese RUC (puede estar inactivo).'
export const SAME_EMAIL = 'Ya existe un usuario con ese correo (puede estar inactivo).'
