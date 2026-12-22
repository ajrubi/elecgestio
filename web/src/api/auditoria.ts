// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Client de la pantalla «Auditoria»: accessos, consultes i canvis. Només administració.
import { api, descarregar } from './http'

const A = '/api/v1/admin/auditoria'

export type Pestanya = 'accessos' | 'consultes' | 'canvis'

export interface FiltresAuditoria {
  usuari: string
  des_de: string
  fins_a: string
  tipus: string
  recurs: string
  resultat: '' | 'ok' | 'error'
}

export type Fila = Record<string, unknown> & { id: number }

export interface PaginaAuditoria {
  items: Fila[]
  total: number
  pagina: number
  mida: number
}

export interface EventLinia {
  font: Pestanya
  ts: string
  tipus: string | null
  recurs: string | null
  id_recurs: string | null
  resultat: string | number | null
  detall: string | null
}

export interface LiniaTemps {
  usuari: string
  items: EventLinia[]
}

/** Query string with only the filters that have a value. */
export function query(f: Partial<FiltresAuditoria>, extra: Record<string, string | number> = {}): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries({ ...f, ...extra })) {
    const s = String(v ?? '').trim()
    if (s) p.set(k, s)
  }
  const q = p.toString()
  return q ? `?${q}` : ''
}

export const auditoria = {
  pagina: (p: Pestanya, f: Partial<FiltresAuditoria>, pagina: number, mida = 50) =>
    api<PaginaAuditoria>(`${A}/${p}${query(f, { pagina, mida })}`),
  exporta: (p: Pestanya, f: Partial<FiltresAuditoria>) =>
    descarregar(`${A}/${p}${query(f, { format: 'csv' })}`, `auditoria_${p}.csv`),
  liniaTemps: (usuari: string, f: Partial<Pick<FiltresAuditoria, 'des_de' | 'fins_a'>> = {}) =>
    api<LiniaTemps>(`${A}/usuari/${encodeURIComponent(usuari.trim().toLowerCase())}${query(f)}`),
}

/** Columns shown in each tab (the CSV has all of them). */
export const COLUMNES: Record<Pestanya, { clau: string; nom: string }[]> = {
  accessos: [
    { clau: 'ts', nom: 'Hora' },
    { clau: 'usuario', nom: 'Usuari' },
    { clau: 'accion', nom: 'Operació' },
    { clau: 'motivo', nom: 'Motiu' },
    { clau: 'uor', nom: 'UOR' },
    { clau: 'ip', nom: 'IP' },
    { clau: 'user_agent', nom: 'Navegador' },
  ],
  consultes: [
    { clau: 'ts', nom: 'Hora' },
    { clau: 'usuario', nom: 'Usuari' },
    { clau: 'rol', nom: 'Perfil' },
    { clau: 'tipo', nom: 'Tipus' },
    { clau: 'recurso', nom: 'Recurs' },
    { clau: 'filtros', nom: 'Filtres' },
    { clau: 'resultado', nom: 'Resultat' },
    { clau: 'n_registros', nom: 'Registres' },
    { clau: 'ip', nom: 'IP' },
  ],
  canvis: [
    { clau: 'ts', nom: 'Hora' },
    { clau: 'usuario', nom: 'Usuari' },
    { clau: 'accion', nom: 'Acció' },
    { clau: 'recurso', nom: 'Recurs' },
    { clau: 'id_recurso', nom: 'Id' },
    { clau: 'valor_anterior', nom: 'Valor anterior' },
    { clau: 'valor_nuevo', nom: 'Valor nou' },
    { clau: 'motivo', nom: 'Motiu' },
  ],
}

export const ETIQUETA_PESTANYA: Record<Pestanya, string> = {
  accessos: 'Accessos',
  consultes: 'Consultes',
  canvis: 'Canvis',
}

/** Text of one cell: dates in local time, JSON compact, empty as «—». */
export function textCela(clau: string, v: unknown): string {
  if (v === null || v === undefined || v === '') return '—'
  if (clau === 'ts' && typeof v === 'string') {
    const d = new Date(v.includes('T') || v.includes(' ') ? v.replace(' ', 'T') : v)
    return Number.isNaN(d.getTime()) ? v : d.toLocaleString('ca-ES')
  }
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

/** Access operations that mean «it went wrong» (same list as the API). */
export const ACCESSOS_ERROR = ['LOGIN_FALLIT', 'ACCES_DENEGAT', 'BLOQUEIG']

/** A row is an error: failed access, denied read or server error. */
export function esError(p: Pestanya, f: Fila): boolean {
  if (p === 'accessos') return ACCESSOS_ERROR.includes(String(f.accion))
  if (p === 'consultes') return typeof f.resultado === 'number' && f.resultado >= 400
  return false
}
