// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Colors dels partits: normalització i contrast (mateixos criteris que l'API, domain/colors.py).

export function normalitzaColor(valor: string): string | null {
  const v = (valor ?? '').trim().replace(/^#/, '')
  if (/^[0-9a-fA-F]{6}$/.test(v)) return `#${v.toUpperCase()}`
  if (/^[0-9a-fA-F]{3}$/.test(v)) return `#${[...v].map((c) => c + c).join('').toUpperCase()}`
  return null
}

function canal(c: number): number {
  const s = c / 255
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
}

function luminancia(color: string): number {
  const hex = (normalitzaColor(color) ?? '#000000').slice(1)
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16))
  return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)
}

export function contrast(a: string, b: string): number {
  const [la, lb] = [luminancia(a), luminancia(b)].sort((x, y) => y - x)
  return Math.round(((la + 0.05) / (lb + 0.05)) * 100) / 100
}

/** WCAG 2.1 (1.4.11): un element gràfic necessita contrast ≥ 3 amb el fons blanc. */
export const contrastBaix = (color: string) => contrast(color, '#FFFFFF') < 3
