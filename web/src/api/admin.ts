// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Client de l'API d'administració: catàleg, convocatòries, assistent, estats i inicialitzacions.
import { api } from './http'

const A = '/api/v1/admin'

// ------------------------------------------------------------------ tipus
export interface Opcio {
  id: number
  clase: 'P' | 'N'
  nombre: string
  siglas: string
  color: string
  principal: boolean
  activa: boolean
  entel: number
}
export type OpcioNova = Pick<Opcio, 'nombre' | 'siglas' | 'color' | 'principal' | 'clase'> & {
  confirmar_duplicat?: boolean
}

/** Col·legi of a convocatoria: created from its census at step 3. */
export interface Colegi {
  id: number
  nombre: string
  direccion: string | null
  url_mapa: string | null
  meses: number
  cens: number
}

export interface Tipus {
  id: number
  nombre: string
  clase_opcion: string
  con_regidores: boolean
  permite_nuevas: boolean
}
export interface ResumCens {
  files: number
  errors: { linia: number; error: string }[]
  aplicat: boolean
  amb_local: number
  meses: number
  electors: number
  districtes: { districte: number; meses: number; electors: number }[]
}

// ------------------------------------------------------------------ migració per CSV, pas a pas
export type FitxerMigracio = 'opcions' | 'convocatories' | 'opcions_convocatoria' | 'meses' | 'vots'
export interface ControlPas {
  id: number | null
  codi: string
  diferencies: Record<string, number> | null
  [camp: string]: number | string | null | Record<string, number>
}
export interface ResumPas {
  pas: FitxerMigracio
  taula: string
  aplicat: boolean
  errors: { fitxer: FitxerMigracio; linia: number | null; error: string }[]
  total_errors: number
  avisos: string[]
  files: number
  files_extra: Record<string, number>
  mostra: Record<string, string | number | boolean | null>[]
  camps: string[]
  controls: ControlPas[]
}
export interface ConciliacioMigracio {
  id: number
  codi: string
  meses: number
  cens: number
  avanc1: number
  avanc2: number
  avanc3: number
  nuls: number
  blancs: number
  total: number
  vots: number
  opcions: number
  participacio: number | null
}
export interface PasMigracio {
  clau: FitxerMigracio
  taula: string
  ordre: number
  obligatories: string[]
  opcionals: string[]
  ignorades: string[]
  aplicat: { data: string; usuari: string; files: number | null } | null
}
export interface EstatMigracio {
  aplicada: { data: string; usuari: string } | null
  seguent: FitxerMigracio | null
  pot_desfer: FitxerMigracio | null
  fitxers: PasMigracio[]
  conciliacio: ConciliacioMigracio[]
  convocatories: number
  opcions: number
}

// ------------------------------------------------------------------ participació per fitxer
export interface FilaParticipacioFitxer {
  mesa: string
  cens: number
  oberta: boolean
  hora_constitucio: string | null
  avanc1: number
  avanc2: number
  avanc3: number
  hora_avanc1: string | null
  hora_avanc2: string | null
  hora_avanc3: string | null
}
export interface ResumParticipacioFitxer {
  aplicat: boolean
  errors: { linia: number; error: string }[]
  total_errors: number
  avisos: string[]
  columnes_ignorades: string[]
  meses: number
  meses_convocatoria: number
  canviades: number
  constituides: number
  suma: { avanc1: number; avanc2: number; avanc3: number }
  num_avances: number
  mostra: FilaParticipacioFitxer[]
}
export interface ParticipacioFitxerIn {
  nom: string
  contingut?: string
  xlsx?: string
  hora_constitucio?: string
}

export type Estat = 'PREPARACIO' | 'PROVES' | 'OBERTA' | 'TANCADA'
// Two independent modules, each with its own state.
export type Modul = 'participacio' | 'escrutini'
export type AmbitIni = Modul | 'tots'
export const MODULS: Modul[] = ['participacio', 'escrutini']
export interface Convocatoria {
  id: number
  tipo_id: number
  codigo: string
  nombre: string
  fecha: string
  estado_participacio: Estat
  estado_escrutini: Estat
  vigente: boolean
  num_avances: 2 | 3
  hora_avance1: string | null
  hora_avance2: string | null
  hora_avance3: string | null
  num_regidores: number | null
  notas: string | null
  ini_participacio_ts: string | null
  ini_escrutini_ts: string | null
}
export interface Pas {
  pas: number
  nom: string
  estat: 'fet' | 'pendent' | 'incidencies'
  missatge: string
}
export interface ConvocatoriaDetall extends Convocatoria {
  assistent: Pas[]
}
export interface ConvocatoriaNova {
  tipo_id: number
  codigo: string
  nombre: string
  fecha: string
  num_avances: number
  hora_avance1: string | null
  hora_avance2: string | null
  hora_avance3: string | null
  num_regidores: number | null
  notas: string | null
  confirmar_data_passada?: boolean
}
export interface Mesa {
  id: number
  distrito: number
  seccion: number
  letra: string
  colegio_id: number | null
  censo: number
  abierta: boolean
  avance1: number
  avance2: number
  avance3: number
  blancos: number
  nulos: number
  total_votos: number
  comunicada: boolean
  hora_comunicada: string | null
  version: number
}
export interface ResultatMeses {
  meses: number
  cens_meses: number
  cens_proces: number
  quadra: boolean
  meses_per_districte: Record<string, number>
  meses_sense_colegi: string[]
  regenerades: boolean
  colegis: number
  vots: ResultatVots | null
}
/** A convocatòria in the trash. */
export interface ConvocatoriaPaperera {
  id: number
  codigo: string
  nombre: string
  fecha: string
  tipus: string
  estado_participacio: Estat
  estado_escrutini: Estat
  esborrada_en: string
  esborrada_per: string | null
  esborrada_motiu: string | null
  meses: number
  meses_amb_dades: number
  historic: boolean
}
export const paperera = {
  llista: () => api<ConvocatoriaPaperera[]>(`${A}/paperera`),
  recupera: (id: number) => api<ConvocatoriaDetall>(`${A}/paperera/${id}/recupera`, { method: 'POST' }),
  esborra: (id: number, codi_confirmacio: string, motivo: string | null) =>
    api<ResumEsborrat>(`${A}/paperera/${id}`, { method: 'DELETE', body: { codi_confirmacio, motivo } }),
}
export interface ResumEsborrat {
  codigo: string
  meses: number
  registres_vots: number
  partits: number
  colegis: number
  files_cens: number
}
export interface ResultatVots {
  nous: number
  registres: number
  esperats: number
  quadra: boolean
}
export interface PartitConvocatoria {
  opcion_id: number
  orden: number
  siglas: string
  nombre: string
  color: string | null
  color_cataleg: string
  color_efectiu: string
  principal: boolean
  activa: boolean
}
export interface ResultatPartits {
  partits: number
  vots: ResultatVots | null
  avisos: { colors_repetits: number[][]; contrast_baix: number[] }
}
export interface VerificacioModul {
  estat: Estat
  errors: string[]
  ok: boolean
  inicialitzat: boolean
}
export interface Verificacio {
  estado_participacio: Estat
  estado_escrutini: Estat
  moduls: Record<Modul, VerificacioModul>
  vigente: boolean
  cens_carregat: number
  hores_completes: boolean
  meses: number
  cens_total: number
  partits: number
  registres_vots: number
  registres_esperats: number
  meses_sense_colegi: string[]
  num_avances: number
  hores_avancos: (string | null)[]
  errors: string[]
  avisos: string[]
  ok: boolean
}
export type Proces = 'INI-1' | 'INI-2' | 'INI-3' | 'INI-4' | 'INI-5'
export interface ResumInicialitzacio {
  proces: Proces
  nom: string
  moduls: Modul[]
  estats: Record<Modul, Estat>
  codi_convocatoria: string
  meses: number
  meses_amb_dades: number
  suma_vots: number
  suma_avancos: number
  a_zero: Record<string, number>
  conserva: { escrutini: boolean; avancos: boolean; obertura: boolean }
}
export interface ResultatInicialitzacio {
  proces: Proces
  abans: Record<string, number>
  despres: Record<string, number>
  meses_afectades: number
  moduls: Modul[]
  estats: Record<Modul, Estat>
}

// ------------------------------------------------------------------ catàleg
export const opcions = {
  llista: () => api<Opcio[]>(`${A}/opcions`),
  crea: (o: OpcioNova) => api<Opcio>(`${A}/opcions`, { method: 'POST', body: o }),
  modifica: (id: number, canvis: Partial<Opcio>) => api<Opcio>(`${A}/opcions/${id}`, { method: 'PATCH', body: canvis }),
}

export const migracio = {
  estat: () => api<EstatMigracio>(`${A}/migracio`),
  pas: (pas: FitxerMigracio, contingut: string, aplicar: boolean) =>
    api<ResumPas>(`${A}/migracio/${pas}?aplicar=${aplicar}`, { method: 'POST', body: { contingut } }),
  desfer: (pas: FitxerMigracio) =>
    api<EstatMigracio & { esborrats: number }>(`${A}/migracio/${pas}/desfer`, { method: 'POST' }),
}

// ------------------------------------------------------------------ convocatòries
const C = `${A}/convocatories`

export const convocatories = {
  tipus: () => api<Tipus[]>(`${A}/tipus`),
  llista: () => api<Convocatoria[]>(C),
  detall: (id: number) => api<ConvocatoriaDetall>(`${C}/${id}`),
  crea: (c: ConvocatoriaNova) => api<ConvocatoriaDetall>(C, { method: 'POST', body: c }),
  modifica: (id: number, c: Partial<ConvocatoriaNova>) =>
    api<ConvocatoriaDetall>(`${C}/${id}`, { method: 'PATCH', body: c }),
  marcaVigent: (id: number, confirmar = false) =>
    api<ConvocatoriaDetall>(`${C}/${id}/vigent`, { method: 'POST', body: { confirmar } }),
  generaMeses: (id: number, confirmar = false) =>
    api<ResultatMeses>(`${C}/${id}/meses/generacio`, { method: 'POST', body: { confirmar } }),
  meses: (id: number) => api<Mesa[]>(`${C}/${id}/meses`),
  corregeixCens: (id: number, mesaId: number, censo: number, motivo: string) =>
    api<Mesa>(`${C}/${id}/meses/${mesaId}/cens`, { method: 'PATCH', body: { censo, motivo } }),
  partits: (id: number) => api<PartitConvocatoria[]>(`${C}/${id}/opcions`),
  desaPartits: (id: number, partits: { opcion_id: number; orden: number; color: string | null }[]) =>
    api<ResultatPartits>(`${C}/${id}/opcions`, { method: 'PUT', body: { partits } }),
  generaVots: (id: number) => api<ResultatVots>(`${C}/${id}/vots/generacio`, { method: 'POST' }),
  verificacio: (id: number) => api<Verificacio>(`${C}/${id}/verificacio`),
  importaParticipacio: (id: number, body: ParticipacioFitxerIn, aplicar: boolean) =>
    api<ResumParticipacioFitxer>(`${C}/${id}/participacio/importacio?aplicar=${aplicar}`, { method: 'POST', body }),
  importaCens: (id: number, contingut: string, aplicar: boolean) =>
    api<ResumCens>(`${C}/${id}/cens/importacio?aplicar=${aplicar}`, { method: 'POST', body: { contingut } }),
  canviaEstat: (id: number, modul: Modul, estat: Estat, motivo: string | null = null, confirmar = false, manual = false) =>
    api<ConvocatoriaDetall>(`${C}/${id}/estat`, { method: 'POST', body: { modul, estat, motivo, confirmar, manual } }),
  /** To the trash (never the vigent one); nothing is deleted. */
  aPaperera: (id: number, motivo: string | null) =>
    api<{ id: number; codigo: string }>(`${C}/${id}/paperera`, { method: 'POST', body: { motivo } }),
  colegis: (id: number) => api<Colegi[]>(`${C}/${id}/colegis`),
  modificaColegi: (id: number, colegiId: number, canvis: Partial<Pick<Colegi, 'nombre' | 'direccion' | 'url_mapa'>>) =>
    api<Colegi>(`${C}/${id}/colegis/${colegiId}`, { method: 'PATCH', body: canvis }),
  resumInicialitzacio: (id: number, proces: Proces, mesaId: number | null = null, modul: AmbitIni | null = null) => {
    const q = new URLSearchParams()
    if (mesaId) q.set('mesa_id', String(mesaId))
    if (modul) q.set('modul', modul)
    const qs = q.toString()
    return api<ResumInicialitzacio>(`${C}/${id}/inicialitzacions/${proces}${qs ? `?${qs}` : ''}`)
  },
  inicialitza: (
    id: number,
    proces: Proces,
    body: {
      codi_confirmacio: string
      motivo: string | null
      doble_confirmacio: boolean
      mesa_id: number | null
      modul: AmbitIni | null
    },
  ) => api<ResultatInicialitzacio>(`${C}/${id}/inicialitzacions/${proces}`, { method: 'POST', body }),
}

export const ETIQUETA_MODUL: Record<Modul, string> = {
  participacio: 'Participació',
  escrutini: 'Escrutini',
}

/** Module(s) each initialisation clears; INI-4 and INI-5 let the admin choose. */
export const MODUL_PROCES: Record<Proces, AmbitIni | null> = {
  'INI-1': 'escrutini',
  'INI-2': 'participacio',
  'INI-3': 'participacio',
  'INI-4': null,
  'INI-5': null,
}

/** The convocatòria is closed (read only) when both modules are TANCADA. */
export const tancada = (c: Pick<Convocatoria, 'estado_participacio' | 'estado_escrutini'>) =>
  c.estado_participacio === 'TANCADA' && c.estado_escrutini === 'TANCADA'

export const editable = (e: Estat) => e === 'PREPARACIO' || e === 'PROVES'

export const estatDe = (c: Pick<Convocatoria, 'estado_participacio' | 'estado_escrutini'>, m: Modul): Estat =>
  m === 'participacio' ? c.estado_participacio : c.estado_escrutini

export const ETIQUETA_ESTAT: Record<Estat, string> = {
  PREPARACIO: 'Preparació',
  PROVES: 'Proves',
  OBERTA: 'Oberta',
  TANCADA: 'Tancada',
}

export const codiMesa = (m: { distrito: number; seccion: number; letra?: string; mesa?: string }) =>
  `${m.distrito}-${m.seccion}-${m.letra ?? m.mesa}`

// ------------------------------------------------------------------ partits equivalents (administració)
export interface OpcioEquivalent {
  id: number
  siglas: string
  nombre: string
  color: string
  /** Years of the convocatòries where it ran. */
  anys: number[]
  grup_id: number | null
}
export interface GrupEquivalent {
  grup_id: number
  opcions: OpcioEquivalent[]
}
export interface ConvocatoriaCurtaGestio {
  id: number
  codigo: string
  nombre: string
  fecha: string
  any: number
}
export interface Parelles {
  convocatoria: ConvocatoriaCurtaGestio
  referencia: ConvocatoriaCurtaGestio | null
  convocatories: ConvocatoriaCurtaGestio[]
  referencies: ConvocatoriaCurtaGestio[]
  noves: OpcioEquivalent[]
  absents: OpcioEquivalent[]
  suggeriments: { puntuacio: number; nova: OpcioEquivalent; absent: OpcioEquivalent }[]
}
const E = '/api/v1/admin/partits-equivalents'
export const equivalents = {
  grups: () => api<GrupEquivalent[]>(E),
  parelles: (convocatoria: number | null = null, referencia: number | null = null) => {
    const q = new URLSearchParams()
    if (convocatoria !== null) q.set('convocatoria', String(convocatoria))
    if (referencia !== null) q.set('referencia', String(referencia))
    const s = q.toString()
    return api<Parelles>(`${E}/parelles${s ? `?${s}` : ''}`)
  },
  cerca: (q: string) => api<OpcioEquivalent[]>(`${E}/opcions?q=${encodeURIComponent(q)}`),
  relaciona: (opcions: number[]) => api<GrupEquivalent>(E, { method: 'POST', body: { opcions } }),
  treu: (opcioId: number) => api<GrupEquivalent | null>(`${E}/opcions/${opcioId}`, { method: 'DELETE' }),
  desfes: (grupId: number) => api<void>(`${E}/${grupId}`, { method: 'DELETE' }),
}
