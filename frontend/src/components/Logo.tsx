/**
 * The logo of the business. It is NOT in the repository (public): the gateway
 * serves it from infra/brand/logo.png, a folder ignored by Git. Without the file
 * (development, CI) the name of the app is shown instead.
 */
import { useState } from 'react'

export function Logo({ className }: { className: string }) {
  const [missing, setMissing] = useState(false)
  if (missing) return <span className="text-xl font-bold text-brand">Almacén</span>
  return (
    <img
      src="/brand/logo.png"
      alt="Logo de la tienda"
      onError={() => setMissing(true)}
      className={`rounded bg-white object-contain ${className}`}
    />
  )
}
