/** The boleta or factura issued in the other system: type and number (RF-36). */
import type { ReceiptDraft } from '../lib/receipt'
import { inputClass } from './Screen'

export function ReceiptFields({
  value,
  onChange,
}: {
  value: ReceiptDraft
  onChange: (value: ReceiptDraft) => void
}) {
  return (
    <div className="flex gap-2">
      <select
        value={value.type}
        onChange={(event) =>
          onChange({ ...value, type: event.target.value as ReceiptDraft['type'] })
        }
        aria-label="Tipo de comprobante"
        className={inputClass}
      >
        <option value="">Comprobante…</option>
        <option value="BOLETA">Boleta</option>
        <option value="FACTURA">Factura</option>
      </select>
      <input
        value={value.number}
        onChange={(event) => onChange({ ...value, number: event.target.value })}
        placeholder="Número"
        aria-label="Número de comprobante"
        maxLength={30}
        className={inputClass}
      />
    </div>
  )
}
