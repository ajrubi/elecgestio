// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Client de l'API de gestió: mòdul de participació de la convocatòria vigent.
import type { Consistori } from './public'
import { api } from './http'
import type { Estat } from './admin'

const G = '/api/v1/gestio'

export type FiltreEstat = 'totes' | 'obertes' | 'tancades'

export interface ConvocatoriaGestio {
  id: number
  codigo: string
  nombre: string
  fecha: string
  num_avances: 2 | 3
  hores_avancos: (string | null)[]
  estado_participacio: Estat
  estado_escrutini: Estat
  /** The participació module accepts data (PROVES or OBERTA). */
  entrada_participacio: boolean
  dades_de_prova: boolean
  /** The escrutini module accepts data (PROVES or OBERTA). */
  entrada_escrutini: boolean
  dades_de_prova_escrutini: boolean
}
export interface MesaParticipacio {
  id: number
  distrito: number
  seccion: number
  letra: string
  /** Nom del col·legi electoral. */
  colegio?: string | null
  censo: number
  abierta: boolean
  avance1: number
  avance2: number
  avance3: number
  /** Només lectura, del mòdul d'escrutini. */
  escrutada?: boolean
  total_votantes?: number | null
  version: number
}
export interface ResumAvanc {
  avanc: number
  meses_informades: number
  pct_meses: number
  votants: number
  cens_informades: number
}
export interface ResumParticipacio {
  meses: number
  obertes: number
  avancos: ResumAvanc[]
}
export interface LlistaParticipacio {
  convocatoria: ConvocatoriaGestio
  meses: MesaParticipacio[]
  resum: ResumParticipacio
}
export interface AvancosIn {
  version: number
  oberta?: boolean | null
  avanc1?: number | null
  avanc2?: number | null
  avanc3?: number | null
}

export const participacio = {
  convocatoria: () => api<ConvocatoriaGestio>(`${G}/convocatoria`),
  llista: (estat: FiltreEstat = 'totes') => api<LlistaParticipacio>(`${G}/meses?estat=${estat}`),
  mesa: (id: number) => api<MesaParticipacio>(`${G}/meses/${id}`),
  desa: (id: number, body: AvancosIn) =>
    api<MesaParticipacio>(`${G}/meses/${id}/avancos`, { method: 'PATCH', body }),
}

// ------------------------------------------------------------------ escrutini
export type FiltreEscrutini = 'totes' | 'pendents' | 'fetes'

export interface PartitMesa {
  opcion_id: number
  entel: number
  siglas: string
  nombre: string
  color: string
  vots: number
}
/** Who has the mesa open in the escrutini. `meva`: the current user. */
export interface Reserva {
  nom: string
  des_de: string
  meva: boolean
}
export interface FilaEscrutini {
  id: number
  distrito: number
  seccion: number
  letra: string
  censo: number
  /** Participació of the mesa, only to show it. */
  avance1?: number
  avance2?: number
  avance3?: number
  hora_avance1?: string | null
  hora_avance2?: string | null
  hora_avance3?: string | null
  blancos: number
  nulos: number
  total_votantes: number | null
  total_votos: number
  comunicada: boolean
  hora_comunicada: string | null
  version: number
  reserva?: Reserva | null
}
export interface MesaEscrutini extends FilaEscrutini {
  partits: PartitMesa[]
}
export interface ResumEscrutini {
  meses: number
  escrutades: number
  pct_meses: number
  cens_total: number
  cens_escrutat: number
  pct_cens: number
  vots_escrutats: number
}
export interface LlistaEscrutini {
  convocatoria: ConvocatoriaGestio
  meses: FilaEscrutini[]
  resum: ResumEscrutini
}
export interface VotsIn {
  version: number
  vots?: { opcio_id: number; vots: number }[] | null
  blancs?: number | null
  nuls?: number | null
  total_votants?: number | null
}

export const escrutini = {
  llista: (estat: FiltreEscrutini = 'totes') => api<LlistaEscrutini>(`${G}/escrutini/meses?estat=${estat}`),
  mesa: (id: number) => api<MesaEscrutini>(`${G}/meses/${id}/escrutini`),
  desa: (id: number, body: VotsIn) => api<MesaEscrutini>(`${G}/meses/${id}/vots`, { method: 'PUT', body }),
  escruta: (id: number, body: VotsIn) =>
    api<MesaEscrutini>(`${G}/meses/${id}/escrutini`, { method: 'POST', body }),
  desmarca: (id: number, version: number, motiu: string) =>
    api<MesaEscrutini>(`${G}/meses/${id}/escrutini`, { method: 'DELETE', body: { version, motiu } }),
  /** Reserve or renew the mesa for the current user; `prendre` takes it over from another one. */
  reserva: (id: number, prendre = false) =>
    api<Reserva>(`${G}/meses/${id}/reserva`, { method: 'POST', body: { prendre } }),
  /** Seats of the council (D'Hondt) with the mesas scrutinised so far; null if it elects no council. */
  regidors: () => api<{ regidors: Consistori | null }>(`${G}/escrutini/regidors`),
  allibera: (id: number, keepalive = false) =>
    api<void>(`${G}/meses/${id}/reserva`, { method: 'DELETE', keepalive }),
}
