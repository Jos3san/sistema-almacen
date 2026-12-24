/** Goods received from suppliers, newest first (UC-11, HU-16). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { DocumentLines, DocumentList } from '../components/DocumentList'
import { showMoment } from '../lib/stock'

export function ReceiptsPage() {
  const core = useCore()
  return (
    <DocumentList
      title="Ingresos"
      path="/ingresos"
      empty="Todavía no hay ingresos. Registra el primero con «+ Nuevo»."
      load={(query) => unwrap(core.GET('/v1/receipts', { params: { query } }))}
    >
      {(receipt) => (
        <>
          <p className="font-medium text-slate-900">{receipt.supplier_name}</p>
          <p className="text-xs text-slate-600">
            {receipt.document_number} · entró a {receipt.location_name}
          </p>
          <p className="text-xs text-slate-600">
            {showMoment(receipt.received_at)} · {receipt.user_name}
          </p>
          {receipt.notes && <p className="text-sm text-slate-700">{receipt.notes}</p>}
          <DocumentLines
            lines={receipt.lines.map((line) => ({
              name: line.product_name,
              quantity: `${line.quantity} ${line.presentation_name.toLowerCase()}`,
            }))}
          />
        </>
      )}
    </DocumentList>
  )
}
