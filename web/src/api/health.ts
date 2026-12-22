// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
export interface Health {
  status: string
  version: string
}

export async function getHealth(): Promise<Health> {
  const res = await fetch('/api/healthz', { headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return (await res.json()) as Health
}
