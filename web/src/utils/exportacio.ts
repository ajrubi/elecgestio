// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Descàrrega de les dades de la part pública: cada pantalla descriu el que mostra en un
// DocumentExport (capçalera, àmbit i blocs de taula) i d'aquí es fa el CSV (aquí) o el PDF (exportacioPdf.ts).
// Les dades surten del que ja té la pantalla: respecten els filtres, la comparació i l'ordre triats.
import { desaText } from './fitxer'

/** How a number is written: integer, %, percentage points or signed difference. */
export type TipusValor = 'text' | 'num' | 'pct' | 'pp' | 'dif'
/** A cell: a text, a number (typed by its column) or a number with its own type. */
export type Cela = string | number | null | undefined | { v: number | null | undefined; t: TipusValor }

export interface ColumnaExport {
  nom: string
  /** Default type of the numbers of the column (text if not given). */
  tipus?: TipusValor
  /** Only in the CSV (for example, the full name of a party): the PDF has less room. */
  nomesCsv?: boolean
}
export interface BlocExport {
  titol: string
  /** One line under the title (bases of the %, provisional…). */
  nota?: string
  columnes: ColumnaExport[]
  files: Cela[][]
  /** Totals row. */
  peu?: Cela[][]
  /** Colour of each row (a dot next to the first cell in the PDF): the party colour. */
  colors?: (string | null)[]
  /** Wide tables: the first columns are repeated on each page of the PDF (district, section, mesa). */
  fixes?: number
}
export interface DocumentExport {
  /** Screen: «Participació», «Vots a partits», «Resum per mesa i partits». */
  apartat: string
  convocatoria: { codigo: string; nombre: string; tipus: string | null; fecha: string }
  /** Label → value lines: àmbit, comparació, filtres, estat… */
  context: [string, string][]
  /** Warnings shown in red (test data, partial count). */
  avisos: string[]
  actualitzat: string
  blocs: BlocExport[]
  /** Slug for the file name: «participacio», «vots», «meses». */
  fitxer: string
}

// ------------------------------------------------------------------ format
const ca = (v: number, decimals: number, agrupa: boolean) =>
  v.toLocaleString('ca', { maximumFractionDigits: decimals, minimumFractionDigits: 0, useGrouping: agrupa })

function tipusDe(c: Cela, col: ColumnaExport | undefined): { v: unknown; t: TipusValor } {
  if (c !== null && typeof c === 'object') return { v: c.v, t: c.t }
  // a column without a type is text: years, districts and sections are written as they are
  return { v: c, t: col ? (col.tipus ?? 'text') : typeof c === 'number' ? 'num' : 'text' }
}

/** Value for the CSV: no thousands separator and decimal comma (Excel in Catalan/Spanish), no units. */
export function celaCsv(c: Cela, col?: ColumnaExport): string {
  const { v, t } = tipusDe(c, col)
  if (v === null || v === undefined || v === '') return ''
  if (typeof v !== 'number' || t === 'text') return String(v)
  if (t === 'dif' || t === 'pp') return `${v > 0 ? '+' : ''}${ca(v, t === 'pp' ? 2 : 0, false)}`
  return ca(v, t === 'pct' ? 2 : 0, false)
}

/** Value for the PDF: as on screen («1.234», «45,3 %», «+2,1 pp», «−56»). */
export function celaText(c: Cela, col?: ColumnaExport): string {
  const { v, t } = tipusDe(c, col)
  if (v === '') return '' // an empty text cell stays empty (no «—» in «Observacions»)
  if (v === null || v === undefined) return '—'
  if (typeof v !== 'number' || t === 'text') return String(v)
  const signe = v > 0 ? '+' : v < 0 ? '−' : ''
  if (t === 'pct') return `${ca(v, 2, true)} %`
  if (t === 'pp')
    return Math.abs(v) < 0.05
      ? '0,0 pp'
      : `${signe}${Math.abs(v).toLocaleString('ca', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} pp`
  if (t === 'dif') return `${signe}${ca(Math.abs(v), 0, true)}`
  return ca(v, 0, true)
}

export const esNumerica = (col: ColumnaExport) => !!col.tipus && col.tipus !== 'text'

// ------------------------------------------------------------------ CSV
const camp = (s: string) => (/[;"\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s)
const linia = (cs: string[]) => cs.map(camp).join(';')
const data = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('ca')
const ara = () =>
  new Date().toLocaleString('ca', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })

/**
 * CSV of a screen: a header with the convocatòria and the context, and then each block with its title,
 * column names and rows, separated by an empty line. «;» and decimal comma, as the other CSV of ElecGestió.
 */
export function construeixCsv(d: DocumentExport, generat = ara()): string {
  const out: string[] = [
    linia([`ElecGestió · ${d.apartat}`]),
    linia(['Convocatòria', `${d.convocatoria.nombre} (${d.convocatoria.codigo})`]),
    linia(['Tipus', d.convocatoria.tipus ?? '']),
    linia(['Data', data(d.convocatoria.fecha)]),
    ...d.context.map(([k, v]) => linia([k, v])),
    ...d.avisos.map((a) => linia(['Avís', a])),
    linia(['Dades actualitzades', d.actualitzat]),
    linia(['Generat', generat]),
  ]
  for (const b of d.blocs) {
    out.push('', linia([b.titol]))
    if (b.nota) out.push(linia([b.nota]))
    out.push(linia(b.columnes.map((c) => c.nom)))
    for (const f of [...b.files, ...(b.peu ?? [])]) out.push(linia(f.map((c, i) => celaCsv(c, b.columnes[i]))))
  }
  return `${out.join('\r\n')}\r\n`
}

/** «elecgestio-C2026-vots-20261216-1250» */
export function nomFitxer(d: DocumentExport, extensio: 'csv' | 'pdf', moment = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0')
  const marca = `${moment.getFullYear()}${p(moment.getMonth() + 1)}${p(moment.getDate())}-${p(moment.getHours())}${p(moment.getMinutes())}`
  const codi = d.convocatoria.codigo.replace(/[^A-Za-z0-9_-]/g, '')
  return `elecgestio-${codi}-${d.fitxer}-${marca}.${extensio}`
}

export function descarregaCsv(d: DocumentExport): void {
  desaText(nomFitxer(d, 'csv'), construeixCsv(d))
}

/** «Districte 2 · Secció 3» style context value of the chosen filters, or the whole municipality. */
export function textAmbit(parts: (string | null)[]): string {
  const p = parts.filter((x): x is string => !!x)
  return p.length ? p.join(' · ') : 'Tot el municipi'
}
