/** What a user may do: profiles, and extra permissions on top of them (docs/06 D2). */
import type { components } from '../api/auth'
import {
  type Profile,
  type UserDraft,
  includedPermissions,
  toggle,
  toggleProfile,
} from '../lib/users'

export function AccessFields({
  value,
  onChange,
  profiles,
  permissions,
}: {
  value: UserDraft
  onChange: (value: UserDraft) => void
  profiles: Profile[]
  permissions: components['schemas']['PermissionOut'][]
}) {
  const included = includedPermissions(profiles, value.profiles)
  return (
    <>
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-slate-700">Perfiles</legend>
        {profiles.map((profile) => (
          <label key={profile.code} className="flex items-center gap-3 py-2 text-slate-900">
            <input
              type="checkbox"
              className="size-5"
              checked={value.profiles.includes(profile.code)}
              onChange={() => onChange(toggleProfile(value, profile.code, profiles))}
            />
            {profile.name}
          </label>
        ))}
      </fieldset>
      <details>
        <summary className="cursor-pointer py-2 text-sm font-medium text-slate-700">
          Permisos adicionales ({value.permissions.length})
        </summary>
        <p className="text-xs text-slate-600">
          Se suman a los del perfil. Los que el perfil ya incluye aparecen marcados y fijos.
        </p>
        {permissions.map((permission) => {
          const fixed = included.has(permission.code)
          return (
            <label
              key={permission.code}
              className={`flex items-center gap-3 py-2 text-sm ${
                fixed ? 'text-slate-500' : 'text-slate-900'
              }`}
            >
              <input
                type="checkbox"
                className="size-5 shrink-0"
                disabled={fixed}
                checked={fixed || value.permissions.includes(permission.code)}
                onChange={() =>
                  onChange({ ...value, permissions: toggle(value.permissions, permission.code) })
                }
              />
              {permission.description}
            </label>
          )
        })}
      </details>
      {value.profiles.length === 0 && value.permissions.length === 0 && (
        <p className="text-sm text-amber-800">
          Sin perfil ni permisos podrá entrar, pero no verá ninguna opción.
        </p>
      )}
    </>
  )
}
