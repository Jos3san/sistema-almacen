/** The modules the user can open: cards on the phone's home, a side bar on a computer. */
import { useCan } from '../api/useCore'
import { visibleModules } from '../modules'
import { navigate } from '../router'
import { Logo } from './Logo'

/** The side bar of every screen, only on wide screens. */
export function SideMenu() {
  const modules = visibleModules(useCan())
  return (
    <nav
      aria-label="Módulos"
      className="hidden w-60 shrink-0 space-y-5 border-r border-slate-200 bg-white p-4 lg:block"
    >
      <button type="button" onClick={() => navigate('/')} aria-label="Inicio" className="block">
        <Logo className="h-20" />
      </button>
      <MenuLink label="Inicio" path="/" />
      {modules.map((module) => (
        <div key={module.name} className="space-y-1">
          <h2 className="px-3 text-xs font-semibold text-slate-500 uppercase">{module.name}</h2>
          {module.options.map((option) => (
            <MenuLink key={option.path} {...option} />
          ))}
        </div>
      ))}
      {/* For everyone, so it is not in modules.ts (which depends on permissions). */}
      <MenuLink label="Mi contraseña" path="/mi-contrasena" />
    </nav>
  )
}

function MenuLink({ label, path }: { label: string; path: string }) {
  const current = window.location.pathname === path
  return (
    <button
      type="button"
      onClick={() => navigate(path)}
      aria-current={current ? 'page' : undefined}
      className={`block w-full rounded-lg px-3 py-2 text-left ${
        current ? 'bg-brand font-medium text-white' : 'text-slate-800 hover:bg-slate-100'
      }`}
    >
      {label}
    </button>
  )
}

/** The modules as cards with big buttons, for the home of a phone. */
export function ModuleCards() {
  const modules = visibleModules(useCan())
  return (
    <nav aria-label="Módulos" className="space-y-4 lg:hidden">
      {modules.map((module) => (
        <section key={module.name} className="space-y-2">
          <h2 className="font-semibold text-slate-700">{module.name}</h2>
          <div className="grid grid-cols-2 gap-2">
            {module.options.map((option) => (
              <button
                key={option.path}
                type="button"
                onClick={() => navigate(option.path)}
                className="rounded-xl border-l-8 border-accent bg-white p-4 text-left font-medium text-slate-900 shadow-sm"
              >
                {option.label}
              </button>
            ))}
          </div>
        </section>
      ))}
      {modules.length === 0 && (
        <p className="text-slate-700">
          Tu usuario todavía no tiene opciones en esta versión. Pídele al dueño que revise tus
          permisos.
        </p>
      )}
      <button
        type="button"
        onClick={() => navigate('/mi-contrasena')}
        className="w-full py-3 text-sm text-slate-700 underline"
      >
        Cambiar mi contraseña
      </button>
    </nav>
  )
}
