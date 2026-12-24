/** Register goods received from a supplier: the stock goes up now (UC-11, HU-16). */
import { useState } from 'react'

import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Field } from '../components/Field'
import { OneTimeForm } from '../components/OneTimeForm'
import { Card, inputClass } from '../components/Screen'
import { StockLines } from '../components/StockLines'
import { LocationSelect, SupplierSelect } from '../components/StockSelects'
import { type StockLine, linesProblem, productCount, unitsByProduct, unitsOf } from '../lib/stock'
import { withUnit } from '../lib/units'

export function NewReceiptPage() {
  const core = useCore()
  const [supplier, setSupplier] = useState<number | null>(null)
  const [location, setLocation] = useState<{ id: number | null; name: string }>({
    id: null,
    name: '',
  })
  const [document, setDocument] = useState('')
  const [notes, setNotes] = useState('')
  const [lines, setLines] = useState<StockLine[]>([])
  const problem =
    supplier === null
      ? 'Elige el proveedor.'
      : !document.trim()
        ? 'Falta el número de factura o guía.'
        : location.id === null
          ? 'Elige dónde entra la mercadería.'
          : linesProblem(lines)

  return (
    <OneTimeForm
      title="Nuevo ingreso"
      list="/ingresos"
      dirty={lines.length > 0 || document.trim() !== '' || notes.trim() !== ''}
      problem={problem}
      submitLabel="Registrar ingreso"
      confirmation={`¿Registrar ${productCount(unitsByProduct(lines).size)} en ${location.name}? El stock sube ahora y no se puede editar.`}
      refusal="No se pudo registrar: el proveedor, la ubicación o un producto ya no está activo. Recarga la página."
      onSend={(key) =>
        unwrap(
          core.POST('/v1/receipts', {
            params: { header: { 'Idempotency-Key': key } },
            body: {
              location_id: location.id!,
              supplier_id: supplier!,
              document_number: document.trim(),
              notes: notes.trim() || null,
              lines: lines.map((line) => ({
                presentation_id: line.presentationId,
                quantity: Number(line.quantity),
              })),
            },
          }),
        )
      }
    >
      <Card>
        <SupplierSelect value={supplier} onChange={setSupplier} />
        <Field label="Factura o guía">
          <input
            value={document}
            onChange={(event) => setDocument(event.target.value)}
            placeholder="F001-123"
            maxLength={40}
            className={inputClass}
          />
        </Field>
        <LocationSelect
          label="Entra a"
          value={location.id}
          onChange={(id, name) => setLocation({ id, name })}
        />
      </Card>
      <StockLines
        lines={lines}
        onChange={setLines}
        note={(line) => {
          const units = unitsOf(line)
          return units ? `Suma ${withUnit(units, line.product.base_unit)} al stock` : null
        }}
      />
      <Card>
        <Field label="Notas (opcional)">
          <textarea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            maxLength={500}
            rows={2}
            className={inputClass}
          />
        </Field>
      </Card>
    </OneTimeForm>
  )
}
