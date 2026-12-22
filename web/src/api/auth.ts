// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { api } from './http'

export type Rol = 'gestio' | 'admin'

export interface Sessio {
  usuari: string
  nom: string
  rol: Rol
  /** Unitat orgànica (base de dades de rols). Pot ser buida. */
  uor: string
  caduca: number
}

export function login(usuari: string, contrasenya: string): Promise<Sessio> {
  return api<Sessio>('/api/v1/auth/login', {
    method: 'POST',
    body: { usuari, contrasenya },
    skipUnauthorizedHandler: true,
  })
}

export function getSessio(): Promise<Sessio> {
  return api<Sessio>('/api/v1/auth/sessio', { skipUnauthorizedHandler: true })
}

export function logout(): Promise<void> {
  return api<void>('/api/v1/auth/logout', { method: 'POST' })
}
