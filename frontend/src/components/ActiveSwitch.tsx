/** Deactivate or reactivate a record. Nothing is deleted: old orders keep pointing to it. */
import { Card, secondaryButtonClass } from './Screen'

export function ActiveSwitch({
  active,
  busy,
  explanation,
  onChange,
}: {
  active: boolean
  busy: boolean
  /** What deactivating means for this kind of record. */
  explanation: string
  onChange: (active: boolean) => void
}) {
  return (
    <Card>
      <p className="text-sm text-slate-700">
        {active ? explanation : 'Está inactivo. Sus datos y su historial se conservan.'}
      </p>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          if (!active || window.confirm(`¿Desactivar? ${explanation}`)) onChange(!active)
        }}
        className={secondaryButtonClass}
      >
        {active ? 'Desactivar' : 'Volver a activar'}
      </button>
    </Card>
  )
}
