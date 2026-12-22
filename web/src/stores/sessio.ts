// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import * as authApi from '../api/auth'
import type { Rol, Sessio } from '../api/auth'
import { ApiError } from '../api/http'

export const ETIQUETA_ROL: Record<Rol, string> = { admin: 'Administrador', gestio: 'Gestió' }

export const useSessioStore = defineStore('sessio', () => {
  const sessio = ref<Sessio | null>(null)
  const carregada = ref(false)

  const autenticat = computed(() => sessio.value !== null)
  const esAdmin = computed(() => sessio.value?.rol === 'admin')

  /** Llegeix la sessió de l'API una sola vegada (o de nou si `forca`). */
  async function carregar(forca = false): Promise<void> {
    if (carregada.value && !forca) return
    try {
      sessio.value = await authApi.getSessio()
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 401) throw e
      sessio.value = null
    } finally {
      carregada.value = true
    }
  }

  async function entrar(usuari: string, contrasenya: string): Promise<Sessio> {
    sessio.value = await authApi.login(usuari, contrasenya)
    carregada.value = true
    return sessio.value
  }

  async function sortir(): Promise<void> {
    try {
      await authApi.logout()
    } finally {
      oblidar()
    }
  }

  /** Sessió caducada o tancada: es descarta a la SPA (la cookie ja no és vàlida). */
  function oblidar(): void {
    sessio.value = null
    carregada.value = true
  }

  return { sessio, carregada, autenticat, esAdmin, carregar, entrar, sortir, oblidar }
})
