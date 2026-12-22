// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Mapes de calor de la part pública. La cifra es llegeix sempre en text fosc, amb un
// contrast mínim de 4,5:1: per això l'opacitat del color té un màxim.

export type Rang = readonly [number, number]

/** Range [min, max] of the values that are not null, to colour a table relative to itself. */
export function rang(valors: (number | null | undefined)[]): Rang | undefined {
  const v = valors.filter((x): x is number => x !== null && x !== undefined)
  return v.length ? [Math.min(...v), Math.max(...v)] : undefined
}

/** 0-1 position of v: in the range of the table if there is one, otherwise on 0-100 %. */
function posicio(v: number, r?: Rang) {
  if (!r) return v / 100
  const [min, max] = r
  return max > min ? (v - min) / (max - min) : 1
}

/** Red scale of participation (as the eleccions portal), relative to the table: lowest 0.12, highest 0.74. */
export function calorParticipacio(v: number | null, r?: Rang) {
  if (v === null) return {}
  const alfa = r ? 0.12 + 0.62 * posicio(v, r) : Math.min(0.74, 0.08 + 0.66 * posicio(v))
  return { backgroundColor: `rgba(218, 41, 28, ${alfa.toFixed(2)})` }
}

/** Grey-blue scale of abstention, relative to the table: lowest 0.08, highest 0.66. */
export function calorAbstencio(v: number | null, r?: Rang) {
  if (v === null) return {}
  const alfa = r ? 0.08 + 0.58 * posicio(v, r) : Math.min(0.66, 0.06 + 0.6 * posicio(v))
  return { backgroundColor: `rgba(90, 96, 110, ${alfa.toFixed(2)})` }
}

/** Gains and losses (percentage points): green for up, red for down, stronger the bigger. */
export function calorDiferencia(pp: number | null, maxim = 10) {
  if (pp === null || Math.abs(pp) < 0.05) return {} // shown as 0,0 pp
  const alfa = Math.min(0.55, 0.1 + (0.45 * Math.min(Math.abs(pp), maxim)) / maxim)
  return { backgroundColor: pp > 0 ? `rgba(30, 126, 52, ${alfa.toFixed(2)})` : `rgba(218, 41, 28, ${alfa.toFixed(2)})` }
}
