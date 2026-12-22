// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { describe, expect, it, vi, afterEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import EnConstruccio from '../src/views/public/EnConstruccio.vue'

afterEach(() => vi.unstubAllGlobals())

describe('EnConstruccio', () => {
  it('mostra la versió quan el servei respon', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'ok', version: '0.1.0' }) }))
    const w = mount(EnConstruccio)
    await flushPromises()
    expect(w.text()).toContain('versió 0.1.0')
  })

  it('mostra un avís si el servei no respon', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503 }))
    const w = mount(EnConstruccio)
    await flushPromises()
    expect(w.find('[role="status"]').text()).toContain("No s'ha pogut contactar")
  })
})
