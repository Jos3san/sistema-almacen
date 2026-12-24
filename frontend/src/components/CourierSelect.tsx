/** Choose who delivers, from the active users of auth who can do it. */
import { type Schemas, unwrap } from '../api/coreClient'
import { useAuthApi } from '../api/useAuthApi'
import { useLoad } from '../lib/useLoad'
import { ErrorMessage, inputClass } from './Screen'

type Courier = Schemas['CourierIn']

export function CourierSelect({
  value,
  onChange,
}: {
  value: Courier | null
  onChange: (courier: Courier | null) => void
}) {
  const auth = useAuthApi()
  const { data, error } = useLoad('couriers', () => unwrap(auth.GET('/v1/couriers')))
  const couriers = data ?? []
  return (
    <div className="space-y-1">
      <select
        value={value?.id ?? ''}
        onChange={(event) =>
          onChange(couriers.find((courier) => courier.id === event.target.value) ?? null)
        }
        aria-label="Repartidor"
        className={inputClass}
      >
        <option value="">Elige al repartidor…</option>
        {couriers.map((courier) => (
          <option key={courier.id} value={courier.id}>
            {courier.name}
          </option>
        ))}
      </select>
      <ErrorMessage message={error} />
      {data?.length === 0 && (
        <p className="text-sm text-amber-800">
          Ningún usuario activo puede repartir. El dueño debe darle el perfil de repartidor.
        </p>
      )}
    </div>
  )
}
