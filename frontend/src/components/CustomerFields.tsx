/** The data of a customer: in their own screen, and inside a new order (UC-07). */
import type { CustomerDraft } from '../lib/people'
import { Field } from './Field'
import { inputClass } from './Screen'

export function CustomerFields({
  value,
  onChange,
}: {
  value: CustomerDraft
  onChange: (value: CustomerDraft) => void
}) {
  const set = (change: Partial<CustomerDraft>) => onChange({ ...value, ...change })
  return (
    <>
      <Field label="Nombre o razón social">
        <input
          value={value.name}
          onChange={(event) => set({ name: event.target.value })}
          maxLength={200}
          className={inputClass}
        />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Documento">
          <select
            value={value.documentType}
            onChange={(event) =>
              set({
                documentType: event.target.value as CustomerDraft['documentType'],
                // "No document" must not leave a hidden number behind.
                documentNumber: event.target.value ? value.documentNumber : '',
              })
            }
            className={inputClass}
          >
            <option value="">Sin documento</option>
            <option value="DNI">DNI</option>
            <option value="RUC">RUC</option>
            <option value="CE">Carné de extranjería</option>
          </select>
        </Field>
        <Field label="Número">
          <input
            value={value.documentNumber}
            onChange={(event) => set({ documentNumber: event.target.value })}
            disabled={!value.documentType}
            inputMode={value.documentType === 'CE' ? 'text' : 'numeric'}
            maxLength={15}
            className={`${inputClass} disabled:bg-slate-100`}
          />
        </Field>
      </div>
      <Field label="Teléfono">
        <input
          value={value.phone}
          onChange={(event) => set({ phone: event.target.value })}
          inputMode="tel"
          maxLength={20}
          className={inputClass}
        />
      </Field>
      <Field label="Dirección" hint="El repartidor la abre en Google Maps: incluye el distrito.">
        <input
          value={value.address}
          onChange={(event) => set({ address: event.target.value })}
          maxLength={250}
          className={inputClass}
        />
      </Field>
    </>
  )
}
