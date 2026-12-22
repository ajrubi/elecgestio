// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { ref, watch } from 'vue'

/** Open/closed state of a collapsible block, remembered in this browser (if it can store it). */
export function usePlegable(clau: string, inicial = true) {
  const k = `elecgestio.plegable.${clau}`
  let valor = inicial
  try {
    const desat = localStorage.getItem(k)
    if (desat !== null) valor = desat === '1'
  } catch {
    // no storage (private mode…): default state
  }
  const obert = ref(valor)
  watch(obert, (v) => {
    try {
      localStorage.setItem(k, v ? '1' : '0')
    } catch {
      // ignore
    }
  })
  return obert
}
