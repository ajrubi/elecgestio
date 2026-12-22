// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Seats of a council drawn as a hemicycle of dots. Pure geometry, no Vue.

export interface Escó {
  x: number
  y: number
  /** Index of the seat from left to right (0 … n-1). */
  i: number
  /** Angle from the centre, in radians: π on the left, 0 on the right. */
  angle: number
}

/** Top margin of the drawing: room for the label of the majority line. */
const MARGE_SUPERIOR = 22

/** Rows of the hemicycle for n seats: 1 row up to 6, 3 rows for 25, 5 for 100. */
export function files(n: number): number {
  return n <= 6 ? 1 : Math.max(2, Math.round(Math.sqrt(n / 3.2)))
}

/**
 * Positions of n seats in a hemicycle 400 units wide, sorted from left to right (by angle) so the
 * seats of a party stay together, like a parliament chart. Returns the dot radius, the centre
 * (where the label goes) and the height of the drawing, so nothing is cut at the edges.
 */
export function escons(n: number): {
  escons: Escó[]
  radi: number
  cy: number
  alt: number
  /** Radius of the inner and outer rows (centres of the dots). */
  rInt: number
  rExt: number
} {
  if (n <= 0) return { escons: [], radi: 0, cy: 194, alt: 210, rInt: 0, rExt: 0 }
  const nf = files(n)
  const interior = nf === 1 ? 1 : 0.4
  const radis = Array.from({ length: nf }, (_, k) => (nf === 1 ? 0.8 : interior + ((1 - interior) * k) / (nf - 1)))
  // seats per row proportional to its radius (largest remainder)
  const suma = radis.reduce((a, b) => a + b, 0)
  const quotes = radis.map((ra) => (n * ra) / suma)
  const perFila = quotes.map(Math.floor)
  const ordre = quotes.map((q, k) => [q - Math.floor(q), k] as const).sort((a, b) => b[0] - a[0] || b[1] - a[1])
  for (let j = 0; perFila.reduce((a, b) => a + b, 0) < n; j++) {
    const f = ordre[j % nf]![1]
    perFila[f] = perFila[f]! + 1
  }
  // dot radius on the unit circle: under half the gap between rows and between neighbours in a row
  const pas = nf === 1 ? 1 : (1 - interior) / (nf - 1)
  const arc = Math.min(...perFila.map((k, f) => (k > 1 ? (Math.PI * radis[f]!) / (k - 1) : 2)))
  const d = Math.min(pas, arc, 0.25) * 0.44
  const escala = 190 / (Math.max(...radis) + d) // 10 units of margin at each side
  const cy = Math.round(MARGE_SUPERIOR + escala * (Math.max(...radis) + d))
  const punts: { x: number; y: number; angle: number; ra: number }[] = []
  perFila.forEach((k, f) => {
    const ra = radis[f]! * escala
    for (let j = 0; j < k; j++) {
      const angle = k === 1 ? Math.PI / 2 : Math.PI * (1 - j / (k - 1))
      punts.push({ x: 200 + ra * Math.cos(angle), y: cy - ra * Math.sin(angle), angle, ra })
    }
  })
  punts.sort((a, b) => b.angle - a.angle || a.ra - b.ra)
  const radi = Math.round(d * escala * 10) / 10
  return {
    escons: punts.map((p, i) => ({ x: Math.round(p.x * 10) / 10, y: Math.round(p.y * 10) / 10, i, angle: p.angle })),
    radi,
    cy,
    alt: Math.ceil(cy + radi + 6),
    rInt: Math.min(...radis) * escala,
    rExt: Math.max(...radis) * escala,
  }
}

/**
 * Angle of the majority line: between the seat number «majoria» and the next one, counted from the
 * left. A block of seats that starts on the left reaches the absolute majority when it crosses it.
 */
export function angleMajoria(e: Escó[], majoria: number): number {
  if (!e.length) return Math.PI / 2
  const a = e[Math.min(majoria, e.length) - 1]!.angle
  const b = e[Math.min(majoria, e.length - 1)]!.angle
  return majoria >= e.length ? a / 2 : (a + b) / 2
}

/** Angle of a point of the drawing seen from the centre (π left … 0 right; below the centre, the nearest side). */
export function anglePunt(x: number, y: number, cy: number): number {
  const a = Math.atan2(cy - y, x - 200)
  if (a >= 0) return a
  return x < 200 ? Math.PI : 0
}

/** Where a party dropped after ``seientsAbans`` seats goes among the blocks (before the block whose middle it does not pass). */
export function posicioInsercio(blocs: { id: number; n: number }[], seientsAbans: number): number {
  let acumulat = 0
  for (let i = 0; i < blocs.length; i++) {
    if (seientsAbans <= acumulat + blocs[i]!.n / 2) return i
    acumulat += blocs[i]!.n
  }
  return blocs.length
}
