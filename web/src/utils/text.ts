// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
/** Text to compare without case nor accents («Convergència» = «convergencia»), like the database collation. */
export function claveCerca(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .trim()
}

/** Every word of the query appears in the text (in any order). */
export function coincideix(text: string, consulta: string): boolean {
  const t = claveCerca(text)
  return claveCerca(consulta)
    .split(/\s+/)
    .filter(Boolean)
    .every((paraula) => t.includes(paraula))
}

/** Siglas normalised to match a party between convocatòries (as the API): «JxCAT» = «jx-cat». */
export function clauSigles(siglas: string): string {
  return siglas
    .normalize('NFKD')
    .replace(/[^\p{L}\p{N}]/gu, '')
    .toUpperCase()
}
