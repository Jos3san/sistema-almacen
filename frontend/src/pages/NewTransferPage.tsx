/** Move available stock from one location to another, at once (UC-12, HU-17). */
import { useState } from 'react'

import { unwrap } from '../api/coreClient'
import { useCore } from '../api/useCore'
import { Field } from '../components/Field'
import { OneTimeForm } from '../components/OneTimeForm'
import { Card, inputClass } from '../components/Screen'
import { StockLines } from '../components/StockLines'
import { LocationSelect } from '../components/StockSelects'
import {
  type StockLine,
  availableAt,
  inPacks,
  linesProblem,
  productCount,
  unitsByProduct,
} from '../lib/stock'

interface Place {
  id: number | null
  name: string
}

export function NewTransferPage() {
  const core = useCore()
  const [from, setFrom] = useState<Place>({ id: null, name: '' })
  const [to, setTo] = useState<Place>({ id: null, name: '' })
  const [notes, setNotes] = useState('')
  const [lines, setLines] = useState<StockLine[]>([])
  const problem =
    from.id === null
      ? 'Elige de dónde sale.'
      : to.id === null
        ? 'Elige a dónde va.'
        : from.id === to.id
          ? 'El origen y el destino deben ser distintos.'
          : linesProblem(lines, (line) => availableAt(line, from.id))

  return (
    <OneTimeForm
      title="Nueva transferencia"
      list="/transferencias"
      dirty={lines.length > 0 || notes.trim() !== ''}
      problem={problem}
      submitLabel="Transferir"
      confirmation={`¿Mover ${productCount(unitsByProduct(lines).size)} de ${from.name} a ${to.name}? El stock cambia ahora.`}
      refusal="No alcanza lo disponible en el origen: quizá alguien lo vendió recién. Quita el producto y agrégalo otra vez para ver cuánto queda."
      onSend={(key) =>
        unwrap(
          core.POST('/v1/transfers', {
            params: { header: { 'Idempotency-Key': key } },
            body: {
              from_location_id: from.id!,
              to_location_id: to.id!,
              notes: notes.trim() || null,
              lines: [...unitsByProduct(lines)].map(([product_id, quantity]) => ({
                product_id,
                quantity,
              })),
            },
          }),
        )
      }
    >
      <Card>
        <LocationSelect
          label="Sale de"
          value={from.id}
          except={to.id}
          onChange={(id, name) => setFrom({ id, name })}
        />
        <LocationSelect
          label="Va a"
          value={to.id}
          except={from.id}
          onChange={(id, name) => setTo({ id, name })}
        />
      </Card>
      <StockLines
        lines={lines}
        onChange={setLines}
        note={(line) =>
          from.id === null
            ? null
            : `Disponible en ${from.name}: ${inPacks(line, availableAt(line, from.id))}`
        }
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
