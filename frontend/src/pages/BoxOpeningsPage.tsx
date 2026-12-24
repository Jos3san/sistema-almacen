/** Closed boxes that someone opened, newest first: who, when and where (RF-49). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { DocumentList } from '../components/DocumentList'
import { showMoment } from '../lib/stock'
import { withUnit } from '../lib/units'

export function BoxOpeningsPage() {
  const core = useCore()
  return (
    <DocumentList
      title="Cajones abiertos"
      path="/cajones"
      creatable={false}
      empty="Nadie avisó que abrió un cajón. Se avisa desde Consultar stock."
      load={(query) => unwrap(core.GET('/v1/box-openings', { params: { query } }))}
    >
      {(opening) => (
        <>
          <p className="font-medium text-slate-900">
            {withUnit(opening.quantity, opening.presentation_name)} · {opening.product_name}
          </p>
          <p className="text-xs text-slate-600">
            {opening.location_name} · {opening.sku}
          </p>
          <p className="text-xs text-slate-600">
            {showMoment(opening.opened_at)} · {opening.user_name}
          </p>
        </>
      )}
    </DocumentList>
  )
}
