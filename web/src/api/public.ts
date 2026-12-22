// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Client de la part pública: sense login, només lectura.
import { api } from './http'
import type { Estat } from './admin'

const P = '/api/v1/public'

export interface ModulPublic {
  estat: Estat
  visible: boolean
  dades_de_prova: boolean
}
export interface ConvocatoriaPublica {
  id: number
  codigo: string
  nombre: string
  fecha: string
  tipus: string | null
  vigent: boolean
  /** It elects a council (municipal, with the number of seats set). */
  amb_regidors?: boolean
  num_avances: 2 | 3
  hores_avancos: (string | null)[]
  participacio: ModulPublic
  escrutini: ModulPublic
  actualitzat: string
}
export interface Indicadors {
  meses: number
  meses_escrutades: number
  pct_escrutat_meses: number | null
  cens: number
  cens_escrutat: number
  pct_escrutat_cens: number | null
  total_vots: number
  vots_candidatures: number
  blancs: number
  nuls: number
  vots_valids: number
  participacio: number | null
  abstencio: number | null
  abstencio_vots: number
}
export interface ResultatPartit {
  opcion_id: number
  entel: number
  siglas: string
  nombre: string
  color: string
  principal: boolean
  vots: number
  pct_valids: number | null
}
export interface Resum {
  convocatoria: ConvocatoriaPublica
  indicadors: Indicadors | null
  partits: ResultatPartit[]
  meses: number
  cens: number
}
export interface Avanc {
  avanc: number
  meses: number
  meses_informades: number
  votants: number
  cens_informades: number
  pct: number | null
}
export interface AmbitAvancos {
  avancos: Avanc[] | null
  final: Indicadors | null
}
export interface Avancos {
  convocatoria: ConvocatoriaPublica
  total: AmbitAvancos
  districtes: (AmbitAvancos & { districte: number })[]
}
/** One convocatòria of the same type in the comparison. */
export interface FilaComparativa {
  id: number
  codigo: string
  nombre: string
  fecha: string
  any: number
  destacada: boolean
  num_avances: 2 | 3
  cens: number
  cens_escrutat: number
  pct_escrutat_cens: number | null
  votants: number | null
  abstents: number | null
  participacio: number | null
  abstencio: number | null
  avancos: { avanc: number; votants: number; pct: number | null }[] | null
  dades_de_prova: boolean
}
export interface Comparativa {
  convocatoria: ConvocatoriaPublica
  tipus: string | null
  max_avancos: 2 | 3
  convocatories: FilaComparativa[]
}
export interface FilaMesa {
  id: number
  distrito: number
  seccion: number
  letra: string
  colegi: string | null
  censo: number
  oberta: boolean | null
  avance1: number | null
  avance2: number | null
  avance3: number | null
  comunicada: boolean | null
  hora_comunicada: string | null
  vots_partits: number | null
  nuls: number | null
  blancs: number | null
  total_vots: number | null
  /** Votes of each party (opcion_id → votes) when the mesa is scrutinised. */
  vots?: Record<string, number> | null
}
/** A party of the convocatòria, most voted in the municipality first. */
export interface PartitMesa {
  opcion_id: number
  entel: number
  siglas: string
  nombre: string
  color: string
  /** Votes in the scrutinised mesas of the whole municipality. */
  vots: number
}
export interface EstatMeses {
  convocatoria: ConvocatoriaPublica
  resum: {
    meses: number
    obertes: number | null
    escrutades: number | null
    pendents: number | null
    pct_escrutades: number | null
    pct_pendents: number | null
  }
  partits?: PartitMesa[]
  meses: FilaMesa[]
}
export interface Territori {
  meses: { id: number; distrito: number; seccion: number; letra: string; colegio_id: number | null }[]
  collegis: { id: number; nombre: string }[]
}
/** Vots a partits compared with another convocatòria of the same type. */
export interface ConvocatoriaCurta {
  id: number
  codigo: string
  nombre: string
  fecha: string
  any: number
}
/** Seats of the council by D'Hondt with the scrutinised mesas. */
export interface PartitConsistori {
  opcion_id: number
  siglas: string
  nombre: string
  color: string
  vots: number
  pct_valids: number | null
  regidors: number
  supera_llindar: boolean
  /** One of the parties whose last seat is decided by lot. */
  sorteig: boolean
}
export interface Consistori {
  total: number
  majoria: number
  assignats: number
  llindar_pct: number
  llindar_vots: number | null
  vots_valids: number
  meses: number
  meses_escrutades: number
  pct_escrutat: number | null
  provisional: boolean
  partits: PartitConsistori[]
  sorteig: { regidors: number; partits: string[] } | null
  darrer: { siglas: string; regidor: number; quocient: number } | null
  seguent: { siglas: string; quocient: number; vots_falten: number } | null
}
export interface PartitComparat extends ResultatPartit {
  /** Seats now (null: no council here, or a territorial filter). */
  regidors: number | null
  anterior: {
    siglas: string
    nombre: string
    vots: number
    pct_valids: number | null
    regidors: number | null
  } | null
  dif_vots: number | null
  dif_pp: number | null
}
export interface VotsPartits {
  convocatoria: ConvocatoriaPublica
  referencies: ConvocatoriaCurta[]
  referencia: ConvocatoriaCurta | null
  ambit_equivalent: boolean | null
  meses: number
  cens: number
  indicadors: Indicadors | null
  indicadors_referencia: Indicadors | null
  partits: PartitComparat[]
  desapareguts: (Pick<ResultatPartit, 'opcion_id' | 'siglas' | 'nombre' | 'color' | 'vots' | 'pct_valids'> & {
    regidors: number | null
  })[]
  /** Only for a convocatòria with a council and the whole municipality. */
  regidors: Consistori | null
  regidors_referencia: Pick<Consistori, 'total' | 'majoria' | 'assignats' | 'provisional' | 'sorteig'> | null
}
export interface FiltresResum {
  districte?: number | null
  seccio?: number | null
  mesa?: number | null
  collegi?: number | null
}

function qs(f: Record<string, number | string | null | undefined>): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(f)) if (v !== null && v !== undefined && v !== '') q.set(k, String(v))
  const s = q.toString()
  return s ? `?${s}` : ''
}

export const publica = {
  /** The vigent convocatòria if it has public data; if not, the most recent one. */
  actual: () => api<ConvocatoriaPublica>(`${P}/convocatoria-actual`, { skipUnauthorizedHandler: true }),
  vigent: () => api<ConvocatoriaPublica>(`${P}/convocatoria-actual`, { skipUnauthorizedHandler: true }),
  comparativa: (id: number) => api<Comparativa>(`${P}/convocatories/${id}/comparativa`),
  territori: (id: number) => api<Territori>(`${P}/convocatories/${id}/territori`),
  resum: (id: number, f: FiltresResum = {}) => api<Resum>(`${P}/convocatories/${id}/resum${qs({ ...f })}`),
  avancos: (id: number) => api<Avancos>(`${P}/convocatories/${id}/avancos`),
  vots: (id: number, f: FiltresResum = {}, referencia: number | null = null) =>
    api<VotsPartits>(`${P}/convocatories/${id}/vots${qs({ ...f, referencia })}`),
  meses: (id: number) => api<EstatMeses>(`${P}/convocatories/${id}/meses`),
  consistori: (id: number) =>
    api<{ convocatoria: ConvocatoriaPublica; regidors: Consistori | null }>(`${P}/convocatories/${id}/consistori`),
}

/** «45,3 %», or «—» when there is nothing to show yet. */
export const fmtPct = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : `${v.toLocaleString('ca', { maximumFractionDigits: 2 })} %`
export const fmtNum = (v: number | null | undefined) => (v === null || v === undefined ? '—' : v.toLocaleString('ca'))
/** Signed difference: «+1.234», «−56», «0». */
export const fmtDif = (v: number | null | undefined, decimals = 0) =>
  v === null || v === undefined
    ? '—'
    : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toLocaleString('ca', { maximumFractionDigits: decimals, minimumFractionDigits: decimals })}`
/** Difference in percentage points: «+2,1 pp». */
export const fmtPp = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : Math.abs(v) < 0.05 ? '0,0 pp' : `${fmtDif(v, 1)} pp`
