/** The password that the owner sets for somebody: generated, or typed. */
import { useState } from 'react'

import { MIN_PASSWORD, generatePassword } from '../lib/password'
import { Field } from './Field'
import { inputClass, secondaryButtonClass } from './Screen'

export function PasswordField({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  const [visible, setVisible] = useState(false)
  return (
    <div className="space-y-2">
      <Field label="Contraseña" hint={`Al menos ${MIN_PASSWORD} caracteres.`}>
        <input
          type={visible ? 'text' : 'password'}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          autoComplete="new-password"
          maxLength={128}
          className={inputClass}
        />
      </Field>
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => {
            onChange(generatePassword())
            setVisible(true)
          }}
          className={secondaryButtonClass}
        >
          Generar una
        </button>
        <button type="button" onClick={() => setVisible(!visible)} className={secondaryButtonClass}>
          {visible ? 'Ocultar' : 'Ver'}
        </button>
      </div>
    </div>
  )
}
