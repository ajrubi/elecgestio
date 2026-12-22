// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Client HTTP de la SPA: cookies de sessió (HttpOnly, les gestiona el navegador),
// capçalera CSRF a les escriptures i errors amb el missatge de l'API.

export const CSRF_COOKIE = '__Host-elecgestio_csrf'
export const CSRF_HEADER = 'X-CSRF-Token'
const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

export class ApiError extends Error {
  readonly status: number
  /** Extra data of a business-rule error (e.g. `confirmacio`: the flag that confirms it). */
  readonly info: Record<string, unknown>

  constructor(status: number, message: string, info: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.info = info
  }

  /** The API asks for an explicit confirmation: resend with this flag set to true. */
  get confirmacio(): string | null {
    return this.status === 409 && typeof this.info.confirmacio === 'string' ? this.info.confirmacio : null
  }
}

type UnauthorizedHandler = () => void
let onUnauthorized: UnauthorizedHandler | null = null

/** Què cal fer quan l'API respon 401 en una petició autenticada (sessió caducada). */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  onUnauthorized = handler
}

export function readCookie(name: string): string | null {
  for (const part of document.cookie.split(';')) {
    const [k, ...v] = part.trim().split('=')
    if (k === name) return decodeURIComponent(v.join('='))
  }
  return null
}

const GENERIC: Record<number, string> = {
  401: 'Cal iniciar la sessió.',
  403: 'Accés denegat.',
  429: 'Massa intents. Torna-ho a provar d’aquí a uns minuts.',
  503: 'El servei no està disponible. Torna-ho a provar d’aquí a una estona.',
}

async function errorBody(res: Response): Promise<{ message: string; info: Record<string, unknown> }> {
  let info: Record<string, unknown> = {}
  try {
    const body = (await res.json()) as { detail?: unknown; info?: unknown }
    if (body.info && typeof body.info === 'object') info = body.info as Record<string, unknown>
    if (typeof body.detail === 'string') return { message: body.detail, info }
    if (Array.isArray(body.detail) && res.status === 422) return { message: 'Hi ha camps amb valors no vàlids.', info }
  } catch {
    /* sense cos JSON */
  }
  return { message: GENERIC[res.status] ?? `Error inesperat (HTTP ${res.status}).`, info }
}

export interface ApiOptions {
  method?: string
  body?: unknown
  /** No avisar el gestor global de 401 (p. ex. al login o en comprovar la sessió). */
  skipUnauthorizedHandler?: boolean
  /** Keep the request alive when the page is being closed (release a reservation). */
  keepalive?: boolean
}

export async function api<T>(path: string, opts: ApiOptions = {}): Promise<T> {
  const method = (opts.method ?? 'GET').toUpperCase()
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  if (UNSAFE.has(method)) {
    const csrf = readCookie(CSRF_COOKIE)
    if (csrf) headers[CSRF_HEADER] = csrf
  }
  const res = await fetch(path, {
    method,
    headers,
    credentials: 'same-origin',
    keepalive: opts.keepalive,
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  })
  if (!res.ok) {
    if (res.status === 401 && !opts.skipUnauthorizedHandler) onUnauthorized?.()
    const { message, info } = await errorBody(res)
    throw new ApiError(res.status, message, info)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

/** Download a file (CSV export) with the session cookie and save it with its name. */
export async function descarregar(path: string, nom: string): Promise<void> {
  const res = await fetch(path, { credentials: 'same-origin' })
  if (!res.ok) {
    if (res.status === 401) onUnauthorized?.()
    const { message, info } = await errorBody(res)
    throw new ApiError(res.status, message, info)
  }
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = nom
  a.click()
  URL.revokeObjectURL(url)
}
