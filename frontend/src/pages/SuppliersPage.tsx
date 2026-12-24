/** The suppliers of the store (UC-08, HU-13). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Directory } from '../components/Directory'

export function SuppliersPage() {
  const core = useCore()
  return (
    <Directory
      title="Proveedores"
      path="/proveedores"
      searchLabel="Nombre o RUC completo"
      load={(query) => unwrap(core.GET('/v1/suppliers', { params: { query } }))}
    >
      {(supplier) => (
        <>
          <p className="font-medium text-slate-900">{supplier.business_name}</p>
          <p className="text-xs text-slate-600">
            {[`RUC ${supplier.ruc}`, supplier.contact, supplier.phone].filter(Boolean).join(' · ')}
          </p>
        </>
      )}
    </Directory>
  )
}
