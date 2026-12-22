// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { computed, ref, type Ref } from 'vue'

export type Sentit = 'asc' | 'desc'

/**
 * Sorting of a table by the header (click: ascending; again: descending).
 * `claus` gives, for each column, the value to compare; ties keep the order of `ordreBase`.
 */
export function useOrdenacio<T, K extends string>(
  files: Ref<T[]>,
  claus: Record<K, (f: T) => string | number | null>,
  inicial: K,
  ordreBase: (a: T, b: T) => number = () => 0,
  sentitInicial: Sentit = 'asc',
) {
  const columna = ref(inicial) as Ref<K>
  const sentit = ref<Sentit>(sentitInicial)

  const ordenades = computed(() => {
    const valor = claus[columna.value]
    const signe = sentit.value === 'asc' ? 1 : -1
    return [...files.value].sort((a, b) => {
      const va = valor(a)
      const vb = valor(b)
      if (va === vb) return ordreBase(a, b)
      if (va === null) return 1 // els buits sempre al final
      if (vb === null) return -1
      const c = typeof va === 'number' && typeof vb === 'number' ? va - vb : String(va).localeCompare(String(vb), 'ca')
      return c * signe || ordreBase(a, b)
    })
  })

  function ordena(col: K) {
    if (columna.value === col) sentit.value = sentit.value === 'asc' ? 'desc' : 'asc'
    else {
      columna.value = col
      sentit.value = 'asc'
    }
  }

  /** Value of `aria-sort` for the <th> of a column. */
  const ariaSort = (col: K) =>
    columna.value === col ? (sentit.value === 'asc' ? 'ascending' : 'descending') : 'none'

  return { columna, sentit, ordenades, ordena, ariaSort }
}
