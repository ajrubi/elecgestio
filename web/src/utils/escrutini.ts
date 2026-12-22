// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Regles del mòdul d'escrutini a la pantalla (les mateixes que l'API, domain/escrutini.py).
// Total de vots = Σ partits + blancs + nuls. Com l'acta: ha de ser igual al total de votants,
// que és obligatori i ≤ cens. No es miren mai els avanços.

export function totalMesa(vots: number[], blancs: number, nuls: number): number {
  return vots.reduce((s, v) => s + (Number.isFinite(v) ? v : 0), 0) + blancs + nuls
}

/** Votes still missing (> 0) or left over (< 0) to reach the total votants. */
export function diferenciaVotants(votants: number | null, total: number): number | null {
  return votants === null ? null : votants - total
}

export function errorEscrutini(
  censo: number,
  votants: number | null,
  vots: number[],
  blancs: number,
  nuls: number,
): string | null {
  if ([...vots, blancs, nuls, votants ?? 0].some((v) => !Number.isInteger(v) || v < 0))
    return 'Els vots han de ser nombres enters no negatius.'
  if (votants === null) return 'Cal informar el total de votants de l’acta.'
  if (votants > censo) return `El total de votants (${votants}) no pot superar el cens de la mesa (${censo}).`
  const dif = votants - totalMesa(vots, blancs, nuls)
  if (dif > 0) return `Falten ${dif} vots per arribar al total de votants (${votants}).`
  if (dif < 0) return `Sobren ${-dif} vots: el total de votants és ${votants}.`
  return null
}

/** To scrutinise it must add up and it cannot be an empty acta (0 votants). */
export function errorEscrutar(
  censo: number,
  votants: number | null,
  vots: number[],
  blancs: number,
  nuls: number,
): string | null {
  const error = errorEscrutini(censo, votants, vots, blancs, nuls)
  if (error) return error
  if (votants === 0) return 'Una mesa no es pot escrutar amb 0 votants: informa el total de votants i els vots de l’acta.'
  return null
}

/**
 * What stops «Acceptar (sense escrutar)». The votes may not add up (and the total votants may
 * still be empty): only negatives and exceeding the census are refused.
 */
export function errorDesar(
  censo: number,
  votants: number | null,
  vots: number[],
  blancs: number,
  nuls: number,
): string | null {
  if ([...vots, blancs, nuls, votants ?? 0].some((v) => !Number.isInteger(v) || v < 0))
    return 'Els vots han de ser nombres enters no negatius.'
  if (votants !== null && votants > censo)
    return `El total de votants (${votants}) no pot superar el cens de la mesa (${censo}).`
  const t = totalMesa(vots, blancs, nuls)
  if (t > censo) return `Els vots (${t}) no poden superar el cens de la mesa (${censo}).`
  return null
}

/** «1-1-A», «1 1 a», «01-001-A» → districte, secció i lletra. */
export function llegeixCodiMesa(text: string): { distrito: number; seccion: number; letra: string } | null {
  const m = /^\s*(\d{1,2})\s*[-\s/.]\s*(\d{1,3})\s*[-\s/.]\s*([A-Za-z]{1,2})\s*$/.exec(text)
  if (!m) return null
  return { distrito: Number(m[1]), seccion: Number(m[2]), letra: m[3]!.toUpperCase() }
}

export interface ClauMesa {
  distrito: number
  seccion: number
  letra: string
}

/**
 * Quick search mask: the user types only numbers and the letter and the hyphens are added,
 * using the mesas that exist («24a» → «2-4-A», «1012b» → «10-12-B» if district 10 and section 12 exist).
 * A group is closed (hyphen added) only when it cannot grow into another existing one.
 * `esborrant`: the user is deleting, so no trailing hyphen is added back.
 */
export function formataCodiMesa(text: string, meses: ClauMesa[], esborrant = false): string {
  const net = text.toUpperCase().replace(/[^0-9A-Z]/g, '')
  const [, digits = '', lletres = ''] = /^(\d*)([A-Z]{0,2})/.exec(net) ?? []
  if (!digits) return ''
  const guio = (base: string) => (esborrant ? base : `${base}-`)

  const dists = [...new Set(meses.map((m) => String(m.distrito)))]
  const allarga = (v: string, llista: string[]) => llista.some((x) => x.length > v.length && x.startsWith(v))
  let d: string | null = null
  if (digits.length >= 2 && dists.includes(digits.slice(0, 2))) d = digits.slice(0, 2)
  else if (dists.includes(digits[0]!) && (digits.length > 1 || !allarga(digits[0]!, dists))) d = digits[0]!
  if (d === null) return digits.slice(0, 2)

  const resta = digits.slice(d.length)
  if (!resta) return guio(d)
  const secs = [...new Set(meses.filter((m) => String(m.distrito) === d).map((m) => String(m.seccion)))]
  let s: string | null = null
  for (let k = Math.min(3, resta.length); k >= 1 && s === null; k--) if (secs.includes(resta.slice(0, k))) s = resta.slice(0, k)
  const tancada = s !== null && (!!lletres || resta.length > s.length || !allarga(s, secs))
  if (!tancada) return `${d}-${resta.slice(0, 3)}`
  if (lletres) return `${d}-${s}-${lletres}`
  return guio(`${d}-${s}`)
}
