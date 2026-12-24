/** The customers of the store (UC-07, HU-12). */
import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Directory } from '../components/Directory'

export function CustomersPage() {
  const core = useCore()
  return (
    <Directory
      title="Clientes"
      path="/clientes"
      searchLabel="Nombre o DNI/RUC completo"
      load={(query) => unwrap(core.GET('/v1/customers', { params: { query } }))}
    >
      {(customer) => (
        <>
          <p className="font-medium text-slate-900">{customer.name}</p>
          <p className="text-xs text-slate-600">
            {[
              customer.document_number && `${customer.document_type} ${customer.document_number}`,
              customer.phone,
              customer.address,
            ]
              .filter(Boolean)
              .join(' · ') || 'Sin más datos'}
          </p>
        </>
      )}
    </Directory>
  )
}
