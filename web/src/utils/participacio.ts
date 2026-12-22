// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Regles del mòdul de participació a la pantalla (les mateixes que l'API, domain/participacio.py).
// La pantalla avisa abans d'enviar; l'API és qui decideix.
import type { FiltreEstat, MesaParticipacio, ResumParticipacio } from '../api/gestio'

export type Camp = 'avanc1' | 'avanc2' | 'avanc3'
export const CAMPS: Camp[] = ['avanc1', 'avanc2', 'avanc3']

export interface ValorsFila {
  avanc1: number
  avanc2: number
  avanc3: number
}

/** Avanç N ≤ cens; cada avanç informat (> 0) ≥ l'anterior informat. Amb 2 avanços, avanç 3 = avanç 2. */
export function validaAvancos(censo: number, numAvances: number, v: ValorsFila): Partial<Record<Camp, string>> {
  const valors: ValorsFila = { ...v, avanc3: numAvances === 2 ? v.avanc2 : v.avanc3 }
  const errors: Partial<Record<Camp, string>> = {}
  CAMPS.forEach((c, i) => {
    const x = valors[c]
    if (!Number.isInteger(x) || x < 0) errors[c] = `L'avanç ${i + 1} ha de ser un nombre enter no negatiu.`
    else if (x > censo) errors[c] = `L'avanç ${i + 1} (${x}) no pot superar el cens de la mesa (${censo}).`
  })
  let anterior = 0
  let nAnterior = 0
  CAMPS.forEach((c, i) => {
    const x = valors[c]
    if (!(x > 0)) return
    if (!errors[c] && x < anterior)
      errors[c] = `L'avanç ${i + 1} (${x}) no pot ser inferior a l'avanç ${nAnterior} (${anterior}).`
    if (!errors[c]) {
      anterior = x
      nAnterior = i + 1
    }
  })
  if (numAvances === 2 && errors.avanc2) delete errors.avanc3
  return errors
}

export function filtraMeses(
  meses: MesaParticipacio[],
  estat: FiltreEstat,
  districte: number | null,
  seccio: number | null,
): MesaParticipacio[] {
  return meses.filter(
    (m) =>
      (estat === 'totes' || (estat === 'obertes') === m.abierta) &&
      (districte === null || m.distrito === districte) &&
      (seccio === null || m.seccion === seccio),
  )
}

/** Same summary as the API: it always counts every mesa of the convocatòria. */
export function resumParticipacio(meses: MesaParticipacio[], numAvances: number): ResumParticipacio {
  const total = meses.length
  return {
    meses: total,
    obertes: meses.filter((m) => m.abierta).length,
    avancos: Array.from({ length: numAvances }, (_, i) => {
      const n = i + 1
      const valor = (m: MesaParticipacio) => (n === 1 ? m.avance1 : n === 2 ? m.avance2 : m.avance3)
      const informades = meses.filter((m) => valor(m) > 0)
      return {
        avanc: n,
        meses_informades: informades.length,
        pct_meses: total ? Math.round((1000 * informades.length) / total) / 10 : 0,
        votants: informades.reduce((s, m) => s + valor(m), 0),
        cens_informades: informades.reduce((s, m) => s + m.censo, 0),
      }
    }),
  }
}

export const pct = (part: number, total: number) =>
  total ? `${(Math.round((1000 * part) / total) / 10).toLocaleString('ca')} %` : '—'

export interface FilaTotal {
  censo: number
  oberta: boolean
  valors: ValorsFila
  total_votantes: number | null
  escrutada: boolean
}

/**
 * Totals of the visible rows. The % of each advance counts only the mesas where it is informed
 * (> 0), as the summary does; the final turnout only the mesas with «Total votants».
 */
export function totalsFiles(files: FilaTotal[]) {
  const avanc = (c: Camp) => {
    const informades = files.filter((f) => f.valors[c] > 0)
    return {
      votants: files.reduce((s, f) => s + f.valors[c], 0),
      cens_informades: informades.reduce((s, f) => s + f.censo, 0),
    }
  }
  const ambVotants = files.filter((f) => f.total_votantes !== null)
  return {
    meses: files.length,
    censo: files.reduce((s, f) => s + f.censo, 0),
    obertes: files.filter((f) => f.oberta).length,
    avanc1: avanc('avanc1'),
    avanc2: avanc('avanc2'),
    avanc3: avanc('avanc3'),
    votants: ambVotants.reduce((s, f) => s + (f.total_votantes ?? 0), 0),
    cens_votants: ambVotants.reduce((s, f) => s + f.censo, 0),
    escrutades: files.filter((f) => f.escrutada).length,
  }
}

/** Next cell for the arrow keys in a grid of rows: ↑/↓ same column, ←/→ same row. */
export function celaVeina(
  files: HTMLElement[][],
  fila: number,
  columna: number,
  tecla: 'ArrowUp' | 'ArrowDown' | 'ArrowLeft' | 'ArrowRight',
  columnaDe: (e: HTMLElement) => string | null,
): HTMLElement | null {
  const actual = files[fila]?.[columna]
  if (!actual) return null
  if (tecla === 'ArrowLeft') return files[fila]![columna - 1] ?? null
  if (tecla === 'ArrowRight') return files[fila]![columna + 1] ?? null
  const nom = columnaDe(actual)
  const pas = tecla === 'ArrowUp' ? -1 : 1
  for (let i = fila + pas; i >= 0 && i < files.length; i += pas) {
    const e = files[i]!.find((x) => columnaDe(x) === nom)
    if (e) return e
  }
  return null
}
