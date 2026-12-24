/**
 * Propose a stock correction (UC-13, HU-18). The stock changes when the owner approves.
 *
 * The person writes what they know, never a signed number: how many were lost, or how
 * many they counted. The screen works out the difference.
 */
import { useState } from 'react'

import { type Schemas, unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Field } from '../components/Field'
import { OneTimeForm } from '../components/OneTimeForm'
import { Card, inputClass } from '../components/Screen'
import { StockLines } from '../components/StockLines'
import { LocationSelect } from '../components/StockSelects'
import {
  REASON,
  type StockLine,
  countDifference,
  countLines,
  countProblem,
  inPacks,
  linesProblem,
  physicalAt,
  productCount,
  signed,
  unitsByProduct,
} from '../lib/stock'
import { withUnit } from '../lib/units'

type Reason = Schemas['AdjustmentCreate']['reason']

export function NewAdjustmentPage() {
  const core = useCore()
  const [reason, setReason] = useState<Reason>('COUNT')
  const [location, setLocation] = useState<{ id: number | null; name: string }>({
    id: null,
    name: '',
  })
  const [notes, setNotes] = useState('')
  const [lines, setLines] = useState<StockLine[]>([])
  const counting = reason === 'COUNT'
  const problem =
    location.id === null
      ? 'Elige la ubicación.'
      : counting
        ? countProblem(lines, location.id)
        : linesProblem(lines, (line) => physicalAt(line, location.id))
  const body = counting
    ? countLines(lines, location.id)
    : [...unitsByProduct(lines)].map(([product_id, units]) => ({ product_id, quantity: -units }))

  function note(line: StockLine) {
    if (location.id === null) return null
    const physical = `El sistema dice ${inPacks(line, physicalAt(line, location.id))}`
    if (!counting) return physical
    const difference = countDifference(line, location.id)
    if (difference === null) return physical
    return `${physical} · ${difference === 0 ? 'coincide' : `diferencia ${withUnit(difference, line.product.base_unit, signed(difference))}`}`
  }

  return (
    <OneTimeForm
      title="Nuevo ajuste"
      list="/ajustes"
      dirty={lines.length > 0 || notes.trim() !== ''}
      problem={problem}
      submitLabel="Enviar para aprobar"
      confirmation={`¿Proponer el ajuste de ${productCount(body.length)} en ${location.name}? El stock cambia cuando lo apruebe el dueño.`}
      refusal="No se pudo enviar: la ubicación o un producto ya no está activo. Recarga la página."
      onSend={(key) =>
        unwrap(
          core.POST('/v1/adjustments', {
            params: { header: { 'Idempotency-Key': key } },
            body: { location_id: location.id!, reason, notes: notes.trim() || null, lines: body },
          }),
        )
      }
    >
      <Card>
        <Field label="Motivo">
          <select
            value={reason}
            onChange={(event) => {
              // A count and a loss are written differently: the quantities do not carry over.
              setReason(event.target.value as Reason)
              setLines([])
            }}
            className={inputClass}
          >
            {(['COUNT', 'LOSS', 'DAMAGE'] as Reason[]).map((value) => (
              <option key={value} value={value}>
                {REASON[value]}
              </option>
            ))}
          </select>
        </Field>
        <LocationSelect
          label="Ubicación"
          value={location.id}
          onChange={(id, name) => setLocation({ id, name })}
        />
        <p className="text-xs text-slate-600">
          {counting
            ? 'Escribe todo lo que hay, también lo reservado para pedidos. Cuenta y envía en el momento: una venta de por medio cambia la diferencia.'
            : 'Escribe cuántos se perdieron o dañaron: se descuentan del stock.'}
        </p>
      </Card>
      <StockLines key={reason} lines={lines} onChange={setLines} counting={counting} note={note} />
      <Card>
        <Field label="Explicación (opcional)">
          <textarea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            maxLength={500}
            rows={2}
            placeholder="Para que el dueño decida más rápido"
            className={inputClass}
          />
        </Field>
      </Card>
    </OneTimeForm>
  )
}
