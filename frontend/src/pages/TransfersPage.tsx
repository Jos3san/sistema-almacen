/** Stock moved between locations, newest first (UC-12, HU-17). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { DocumentLines, DocumentList } from '../components/DocumentList'
import { showMoment } from '../lib/stock'
import { withUnit } from '../lib/units'

export function TransfersPage() {
  const core = useCore()
  return (
    <DocumentList
      title="Transferencias"
      path="/transferencias"
      empty="Todavía no hay transferencias. Registra la primera con «+ Nuevo»."
      load={(query) => unwrap(core.GET('/v1/transfers', { params: { query } }))}
    >
      {(transfer) => (
        <>
          <p className="font-medium text-slate-900">
            {transfer.from_location_name} → {transfer.to_location_name}
          </p>
          <p className="text-xs text-slate-600">
            {showMoment(transfer.transferred_at)} · {transfer.user_name}
          </p>
          {transfer.notes && <p className="text-sm text-slate-700">{transfer.notes}</p>}
          <DocumentLines
            lines={transfer.lines.map((line) => ({
              name: line.product_name,
              quantity: withUnit(line.base_quantity, line.base_unit),
            }))}
          />
        </>
      )}
    </DocumentList>
  )
}
