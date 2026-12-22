// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Actualització automàtica de la part pública: cada 10 s (abans 30 s), sense recarregar la pàgina.
import { onMounted, onUnmounted, ref } from 'vue'
import { ApiError } from '../api/http'

export const INTERVAL_MS = 10_000

export function useActualitzacio<T>(carrega: () => Promise<T>, interval = INTERVAL_MS) {
  const dades = ref<T | null>(null)
  const error = ref<string | null>(null)
  const senseConvocatoria = ref(false)
  const carregant = ref(false)
  let temporitzador: ReturnType<typeof setInterval> | null = null

  async function actualitza() {
    if (carregant.value) return
    carregant.value = true
    try {
      dades.value = (await carrega()) as T
      error.value = null
      senseConvocatoria.value = false
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        senseConvocatoria.value = true
        dades.value = null
      } else {
        // keep the last data on screen: a failed refresh is not a blank page
        error.value = e instanceof ApiError ? e.message : 'No s’ha pogut actualitzar. Es tornarà a provar.'
      }
    } finally {
      carregant.value = false
    }
  }

  onMounted(() => {
    void actualitza()
    temporitzador = setInterval(() => void actualitza(), interval)
  })
  onUnmounted(() => {
    if (temporitzador) clearInterval(temporitzador)
  })

  return { dades, error, senseConvocatoria, carregant, actualitza }
}
