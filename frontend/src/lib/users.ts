/** Rules of the user form (UC-02, HU-04), apart from the screen so they can be tested. */
import type { components } from '../api/auth'
import { CoreError } from '../api/coreClient'
import { MIN_PASSWORD } from './password'
import { SAME_EMAIL, saveError } from './people'

export type AppUser = components['schemas']['UserOut']
export type Profile = components['schemas']['ProfileOut']

export interface UserDraft {
  name: string
  email: string
  profiles: string[]
  /** Extra permissions, on top of the profiles. */
  permissions: string[]
}

export function userDraft(user?: AppUser): UserDraft {
  return {
    name: user?.name ?? '',
    email: user?.email ?? '',
    profiles: user?.profiles ?? [],
    permissions: user?.permissions ?? [],
  }
}

/** The draft as the API wants it. Sorted lists, so ticking and unticking is not a change. */
export function userBody(draft: UserDraft) {
  return {
    name: draft.name.trim(),
    email: draft.email.trim().toLowerCase(),
    profiles: [...draft.profiles].sort(),
    permissions: [...draft.permissions].sort(),
  }
}

/** What is wrong with a user, or null. password is null when it is not being set. */
export function userProblem(draft: UserDraft, password: string | null): string | null {
  if (!draft.name.trim()) return 'Falta el nombre.'
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(draft.email.trim())) return 'Revisa el correo.'
  if (password !== null && password.length < MIN_PASSWORD) {
    return `La contraseña necesita al menos ${MIN_PASSWORD} caracteres.`
  }
  return null
}

/** The permissions that the chosen profiles already include. */
export function includedPermissions(profiles: Profile[], chosen: string[]): Set<string> {
  return new Set(
    profiles.filter((profile) => chosen.includes(profile.code)).flatMap((p) => p.permissions),
  )
}

export function toggle(list: string[], code: string): string[] {
  return list.includes(code) ? list.filter((other) => other !== code) : [...list, code]
}

/**
 * Tick or untick a profile. An extra permission that a profile now includes stops being
 * extra: otherwise, removing the profile later would leave that permission behind.
 */
export function toggleProfile(draft: UserDraft, code: string, profiles: Profile[]): UserDraft {
  const chosen = toggle(draft.profiles, code)
  const included = includedPermissions(profiles, chosen)
  return {
    ...draft,
    profiles: chosen,
    permissions: draft.permissions.filter((permission) => !included.has(permission)),
  }
}

/** The message after a failed save of a user. */
export function userSaveError(caught: unknown, creating: boolean): string {
  // The form already checked the data: what is left is the rule about the last administrator.
  if (!creating && caught instanceof CoreError && caught.status === 422) {
    return 'Debe quedar al menos un usuario activo que pueda gestionar usuarios.'
  }
  return saveError(caught, SAME_EMAIL, creating)
}
