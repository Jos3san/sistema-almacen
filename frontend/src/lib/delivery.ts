/** Delivery dates and links for whoever dispatches and delivers (RF-44, RF-45). */

/** Today in Lima as "2026-12-24", whatever the phone's time zone. */
export function todayInLima(now = new Date()): string {
  // The Canadian format is year-month-day, the one the API and <input type="date"> use.
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima' }).format(now)
}

/** The day after a date "2026-12-31": "2027-01-01". */
function nextDay(day: string): string {
  const date = new Date(`${day}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + 1)
  return date.toISOString().slice(0, 10)
}

export type Urgency = 'late' | 'today' | 'undated' | 'tomorrow' | 'later'

/** The groups of a list of work, in the order they are shown. */
export const URGENCY: Record<Urgency, string> = {
  late: 'Atrasados',
  today: 'Hoy',
  undated: 'Sin fecha: lo antes posible',
  tomorrow: 'Mañana',
  later: 'Próximos',
}

export function urgencyOf(date: string | null, today: string): Urgency {
  if (date === null) return 'undated'
  if (date < today) return 'late'
  if (date === today) return 'today'
  return date === nextDay(today) ? 'tomorrow' : 'later'
}

/** Split a list in its groups, most urgent first and without the empty ones. */
export function groupByUrgency<T extends { delivery_date: string | null }>(
  items: T[],
  today: string,
): { urgency: Urgency; items: T[] }[] {
  return (Object.keys(URGENCY) as Urgency[])
    .map((urgency) => ({
      urgency,
      items: items
        .filter((item) => urgencyOf(item.delivery_date, today) === urgency)
        // By day inside a group; the same day keeps the order of the API.
        .sort((a, b) => (a.delivery_date ?? '').localeCompare(b.delivery_date ?? '')),
    }))
    .filter((group) => group.items.length > 0)
}

/** "2026-12-24" as "jue, 24 dic". */
export function showDay(date: string): string {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString('es-PE', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
}

/**
 * A Google Maps search for an address: a plain link, without key or cost. It opens the
 * app on a phone. Google receives only the address, never the name or the phone.
 */
export function mapsLink(address: string): string {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(address)}`
}

export const DISPATCH_STATUS: Record<string, string> = {
  DISPATCHED: 'Por salir',
  ON_THE_WAY: 'En camino',
  DELIVERED: 'Entregado',
}
