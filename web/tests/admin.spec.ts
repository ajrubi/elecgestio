// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '../src/api/http'
import { confirma, confirmacio, useAccio } from '../src/composables/accio'
import DialegConfirmacio from '../src/components/DialegConfirmacio.vue'
import { contrast, contrastBaix, normalitzaColor } from '../src/utils/colors'
import { guarda, routes } from '../src/router'
import PasPartits from '../src/components/admin/PasPartits.vue'
import ConvocatoriesView from '../src/views/admin/ConvocatoriesView.vue'
import Inicialitzar from '../src/components/admin/Inicialitzar.vue'
import type { ConvocatoriaDetall } from '../src/api/admin'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body, blob: async () => new Blob() }
}

function routerDeProva() {
  const r = createRouter({ history: createMemoryHistory(), routes })
  r.beforeEach(guarda)
  return r
}

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  confirmacio.actual = null
})

describe('colors', () => {
  it.each([
    ['#da291c', '#DA291C'],
    ['abc', '#AABBCC'],
    ['  FFFFFF', '#FFFFFF'],
  ])('normalitza %s', (raw, esperat) => expect(normalitzaColor(raw)).toBe(esperat))

  it.each(['', 'red', '#12345', '#GGGGGG'])('rebutja %s', (raw) => expect(normalitzaColor(raw)).toBeNull())

  it('calcula el contrast com l’API', () => {
    expect(contrast('#000000', '#FFFFFF')).toBe(21)
    expect(contrastBaix('#FFFF66')).toBe(true)
    expect(contrastBaix('#DA291C')).toBe(false)
  })
})

describe('useAccio', () => {
  it('quan l’API demana confirmació, pregunta i torna a enviar amb la marca', async () => {
    const fn = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(409, 'Ja té meses.', { confirmacio: 'confirmar' }))
      .mockResolvedValueOnce('fet')
    const { executa, error } = useAccio()
    const promesa = executa(fn)
    await flushPromises()
    expect(confirmacio.actual?.missatge).toBe('Ja té meses.')
    confirmacio.actual!.resol({ motiu: "" })
    expect(await promesa).toBe('fet')
    expect(fn).toHaveBeenLastCalledWith({ confirmar: true })
    expect(error.value).toBeNull()
  })

  it('si l’usuari cancel·la no es torna a enviar', async () => {
    const fn = vi.fn().mockRejectedValue(new ApiError(409, 'Segur?', { confirmacio: 'confirmar' }))
    const { executa } = useAccio()
    const promesa = executa(fn)
    await flushPromises()
    confirmacio.actual!.resol(null)
    expect(await promesa).toBeNull()
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('mostra el missatge i el detall dels errors de l’API', async () => {
    const { executa, error, errorsDetall } = useAccio()
    await executa(() => Promise.reject(new ApiError(409, 'La verificació no és correcta.', { errors: ['No hi ha meses (pas 3).'] })))
    expect(error.value).toBe('La verificació no és correcta.')
    expect(errorsDetall.value).toEqual(['No hi ha meses (pas 3).'])
  })
})

describe('rutes d’administració', () => {
  it.each(['/admin/partits', '/admin/migracio', '/admin/convocatories', '/admin/convocatories/7'])(
    'gestió no pot obrir %s',
    async (ruta) => {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(200, { usuari: 'g', nom: 'G', rol: 'gestio', uor: '', caduca: 0 })))
      const r = routerDeProva()
      await r.push(ruta)
      expect(r.currentRoute.value.name).toBe('acces-denegat')
    },
  )
})

describe('pas 5 · llista de partits', () => {
  const CATALEG = [
    { id: 1, clase: 'P', nombre: 'Formació U', siglas: 'FU', color: '#DA291C', principal: true, activa: true, entel: 1 },
    { id: 2, clase: 'P', nombre: 'Formació Dos', siglas: 'FD', color: '#1E7E34', principal: false, activa: true, entel: 2 },
    { id: 3, clase: 'P', nombre: 'Formació Tres', siglas: 'FT', color: '#22408A', principal: false, activa: true, entel: 0 },
  ]
  const ACTUALS = [
    { opcion_id: 1, orden: 1, siglas: 'FU', nombre: 'Formació U', color: null, color_cataleg: '#DA291C', color_efectiu: '#DA291C', principal: true, activa: true },
    { opcion_id: 2, orden: 2, siglas: 'FD', nombre: 'Formació Dos', color: null, color_cataleg: '#1E7E34', color_efectiu: '#1E7E34', principal: false, activa: true },
  ]

  it('envia l’ordre ENTEL correlatiu després de reordenar i afegir', async () => {
    const f = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/admin/opcions')) return resposta(200, CATALEG)
      if (init?.method === 'PUT') return resposta(200, { partits: 3, vots: null, avisos: { colors_repetits: [], contrast_baix: [] } })
      return resposta(200, ACTUALS)
    })
    vi.stubGlobal('fetch', f)
    const w = mount(PasPartits, { props: { convocatoriaId: 9 }, global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.findAll('tbody tr')).toHaveLength(2)

    await w.find('button[aria-label="Baixa FU"]').trigger('click')
    // searchable picker: without accents nor case, already listed parties are not offered
    await w.find('#pp-cerca').trigger('focus')
    await w.find('#pp-cerca').setValue('formacio')
    expect(w.findAll('#pp-resultats [role="option"]').map((o) => o.find('strong').text())).toEqual(['FT'])
    await w.find('#pp-cerca').setValue('TRES')
    await w.find('#pp-cerca').trigger('keydown', { key: 'Enter' })
    expect(w.findAll('tbody tr')).toHaveLength(3)
    expect((w.find('#pp-cerca').element as HTMLInputElement).value).toBe('')
    await w.findAll('button').find((b) => b.text().startsWith('Desa'))!.trigger('click')
    await flushPromises()

    const put = f.mock.calls.find(([, init]) => init?.method === 'PUT')!
    expect(JSON.parse(put[1]!.body as string).partits).toEqual([
      { opcion_id: 2, orden: 1, color: null },
      { opcion_id: 1, orden: 2, color: null },
      { opcion_id: 3, orden: 3, color: null },
    ])
    expect(w.text()).toContain('Llista desada: 3 partits')
  })

  it('el cercador es fa amb el teclat i amb el ratolí', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => (url.endsWith('/admin/opcions') ? resposta(200, CATALEG) : resposta(200, []))),
    )
    const w = mount(PasPartits, { props: { convocatoriaId: 9 }, global: { plugins: [routerDeProva()] } })
    await flushPromises()
    const input = w.find('#pp-cerca')
    await input.trigger('focus')
    expect(w.text()).toContain('3 de 3 formacions')
    await input.setValue('f')
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(w.find('[role="option"][aria-selected="true"]').find('strong').text()).toBe('FT') // 2n: FD, FT, FU
    await input.trigger('keydown', { key: 'Enter' })
    expect(w.findAll('tbody th').map((t) => t.text())).toEqual(['FT'])
    await input.setValue('dos')
    await w.find('[role="option"]').trigger('mousedown')
    expect(w.findAll('tbody th').map((t) => t.text())).toEqual(['FT', 'FD'])
    await input.setValue('zzz')
    expect(w.text()).toContain('Cap formació coincideix')
  })

  it('dona d’alta una formació en un diàleg i l’afegeix a la llista sense canviar de pantalla', async () => {
    const nova = { id: 9, clase: 'P', nombre: 'Partit Nou', siglas: 'PNOU', color: '#123456', principal: false, activa: true, entel: 0 }
    const f = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') return resposta(201, nova)
      return url.endsWith('/admin/opcions') ? resposta(200, CATALEG) : resposta(200, [])
    })
    vi.stubGlobal('fetch', f)
    HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true }
    HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false }
    const w = mount(PasPartits, { props: { convocatoriaId: 9 }, global: { plugins: [routerDeProva()] }, attachTo: document.body })
    await flushPromises()
    await w.find('#pp-cerca').trigger('focus')
    await w.find('#pp-cerca').setValue('pnou')
    await w.findAll('button').find((b) => b.text().startsWith('Dona-la d’alta'))!.trigger('mousedown')
    await flushPromises()
    expect((w.find('#ap-sigles').element as HTMLInputElement).value).toBe('PNOU') // the search becomes the sigles
    await w.find('#ap-nom').setValue('Partit Nou')
    await w.find('#ap-color').setValue('#123456')
    await w.find('dialog form').trigger('submit')
    await flushPromises()
    const post = f.mock.calls.find(([, i]) => i?.method === 'POST')!
    expect(post[0]).toBe('/api/v1/admin/opcions')
    expect(JSON.parse(post[1]!.body as string)).toMatchObject({ siglas: 'PNOU', nombre: 'Partit Nou', color: '#123456' })
    expect(w.findAll('tbody th').map((t) => t.text())).toEqual(['PNOU'])
    expect(w.findAll('a[href="/admin/partits"]')).toHaveLength(0) // no navigation away
    w.unmount()
  })

  it('avisa dels colors repetits', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url.endsWith('/admin/opcions')
          ? resposta(200, CATALEG)
          : resposta(200, [ACTUALS[0], { ...ACTUALS[1], color: '#DA291C', color_efectiu: '#DA291C' }]),
      ),
    )
    const w = mount(PasPartits, { props: { convocatoriaId: 9 }, global: { plugins: [routerDeProva()] } })
    await flushPromises()
    expect(w.findAll('.avis-petit').filter((s) => s.text() === 'Color repetit')).toHaveLength(2)
  })
})

describe('inicialitzar', () => {
  // estado = participació; escrutini defaults to the same state
  const conv = (estado: string, escrutini: string = estado) =>
    ({
      id: 9,
      codigo: 'M2027',
      nombre: 'Prova',
      estado_participacio: estado,
      estado_escrutini: escrutini,
      vigente: true,
      assistent: [],
    }) as unknown as ConvocatoriaDetall
  const processos = (w: ReturnType<typeof mount>) =>
    w.findAll('input[name="proces"]').map((r) => (r.element as HTMLInputElement).disabled)
  const RESUM = {
    proces: 'INI-4', nom: 'Total', moduls: ['escrutini', 'participacio'],
    estats: { participacio: 'PROVES', escrutini: 'PROVES' }, codi_convocatoria: 'M2027', meses: 90,
    meses_amb_dades: 20, suma_vots: 2300, suma_avancos: 3600, a_zero: { votos: 2300, abiertas: 20 },
    conserva: { escrutini: false, avancos: false, obertura: false },
  }

  it('confirma en un modal amb el codi i després inicialitza', async () => {
    const f = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === 'POST'
        ? resposta(200, {
            proces: 'INI-4',
            abans: {},
            despres: {},
            meses_afectades: 90,
            moduls: ['escrutini', 'participacio'],
            estats: { participacio: 'PROVES', escrutini: 'PROVES' },
          })
        : resposta(200, RESUM),
    )
    vi.stubGlobal('fetch', f)
    const w = mount(Inicialitzar, { props: { convocatoria: conv('PROVES'), meses: [] } })
    await flushPromises()
    expect(w.text()).toContain('Meses amb dades')
    expect(w.find('#ini-codi').exists()).toBe(false) // no inline form: the modal asks for the code
    await w.find('button.boto--perill').trigger('click')
    expect(confirmacio.actual).toMatchObject({ codi: 'M2027', perill: true, marca: undefined })
    expect(confirmacio.actual!.detall).toContain('Vots: 2300')
    expect(f.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    const post = f.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(post[0]).toBe('/api/v1/admin/convocatories/9/inicialitzacions/INI-4')
    expect(JSON.parse(post[1]!.body as string)).toMatchObject({
      codi_confirmacio: 'M2027',
      doble_confirmacio: false,
      modul: 'tots',
    })
    expect(w.text()).toContain('Tots els comptadors afectats són a 0')
  })

  it('amb els dos mòduls oberts només deixa les totals (doble confirmació) i INI-5', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(resposta(200, RESUM)))
    const w = mount(Inicialitzar, { props: { convocatoria: conv('OBERTA'), meses: [] } })
    await flushPromises()
    // INI-1 is the total of the escrutini; INI-2 and INI-3 are partial
    expect(processos(w)).toEqual([false, true, true, false, false])
    await w.find('button.boto--perill').trigger('click')
    expect(confirmacio.actual?.marca).toContain('tornarà a PROVES') // double confirmation in the modal
    confirmacio.actual!.resol(null)
    await flushPromises()
    expect(confirmacio.actual).toBeNull()
  })

  it('en una convocatòria tancada no es pot fer res', async () => {
    vi.stubGlobal('fetch', vi.fn())
    const w = mount(Inicialitzar, { props: { convocatoria: conv('TANCADA'), meses: [] } })
    await flushPromises()
    expect(w.text()).toContain('no es poden inicialitzar')
    expect(processos(w).every(Boolean)).toBe(true)
  })

  it('cada mòdul segueix el seu estat: participació oberta i escrutini en proves', async () => {
    const f = vi.fn(async () => resposta(200, RESUM))
    vi.stubGlobal('fetch', f)
    const w = mount(Inicialitzar, { props: { convocatoria: conv('OBERTA', 'PROVES'), meses: [] } })
    await flushPromises()
    expect(processos(w)).toEqual([false, true, true, false, false])
    // INI-4 of both modules: the participació is open → double confirmation
    await w.find('button.boto--perill').trigger('click')
    expect(confirmacio.actual?.marca).toBeDefined()
    confirmacio.actual!.resol(null)
    // INI-4 only of the escrutini (in PROVES): no double confirmation
    await w.find('input[name="ambit"][value="escrutini"]').setValue(true)
    await flushPromises()
    expect(f.mock.calls.at(-1)![0]).toBe('/api/v1/admin/convocatories/9/inicialitzacions/INI-4?modul=escrutini')
    await w.find('button.boto--perill').trigger('click')
    expect(confirmacio.actual?.marca).toBeUndefined()
    confirmacio.actual!.resol(null)
  })
})

describe('diàleg modal de confirmació', () => {
  it('demana el codi, el motiu i la marca abans de deixar continuar', async () => {
    HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true }
    HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false }
    const w = mount(DialegConfirmacio, { attachTo: document.body })
    const promesa = confirma({
      titol: 'Esborrar', missatge: 'Segur?', codi: 'C2026', motiu: 'obligatori', motiuMinim: 5, marca: 'Ho entenc', boto: 'Esborra', perill: true,
    })
    await flushPromises()
    const boto = () => w.find('button[type="submit"]')
    expect(w.text()).toContain('Esborrar')
    expect(boto().classes()).toContain('boto--perill')
    expect(boto().attributes('disabled')).toBeDefined()
    await w.find('#dialeg-codi').setValue('c2026')
    await w.find('#dialeg-motiu').setValue('Prova llarga')
    await w.find('#dialeg-marca').setValue(true)
    expect(boto().attributes('disabled')).toBeDefined() // the code must be exact
    await w.find('#dialeg-codi').setValue('C2026')
    expect(boto().attributes('disabled')).toBeUndefined()
    await w.find('form').trigger('submit')
    expect(await promesa).toEqual({ motiu: 'Prova llarga' })
    w.unmount()
  })

  it('Cancel·la torna null', async () => {
    const w = mount(DialegConfirmacio, { attachTo: document.body })
    const promesa = confirma({ missatge: 'Segur?' })
    await flushPromises()
    await w.findAll('button').find((b) => b.text() === 'Cancel·la')!.trigger('click')
    expect(await promesa).toBeNull()
    w.unmount()
  })
})

describe('llista de convocatòries', () => {
  const TIPUS = [
    { id: 1, nombre: 'Municipals', clase_opcion: 'P', con_regidores: true, permite_nuevas: true },
    { id: 2, nombre: 'Congrés', clase_opcion: 'N', con_regidores: false, permite_nuevas: true },
  ]
  const conv = (id: number, codigo: string, nombre: string, fecha: string, tipo_id: number, estat = 'TANCADA', vigente = false) => ({
    id, codigo, nombre, fecha, tipo_id, vigente, estado_participacio: estat, estado_escrutini: estat, num_avances: 3,
  })
  const CONVS = [
    conv(1, 'C2026', 'Eleccions Generals 2026', '2026-11-29', 2, 'OBERTA', true),
    ...Array.from({ length: 24 }, (_, i) => conv(10 + i, `M${1990 + i}`, `Eleccions Municipals ${1990 + i}`, `${1990 + i}-05-26`, 1)),
    conv(2, 'C2023', 'Eleccions Generals 2023', '2023-07-23', 2),
  ]

  async function munta() {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url.endsWith('/tipus') ? resposta(200, TIPUS) : url.endsWith('/auth/sessio') ? resposta(200, { usuari: 'a', nom: 'A', rol: 'admin', uor: '', caduca: 0 }) : resposta(200, CONVS),
      ),
    )
    const r = routerDeProva()
    await r.push('/admin/convocatories')
    const w = mount(ConvocatoriesView, { global: { plugins: [r] } })
    await flushPromises()
    return { w, r }
  }
  const codis = (w: VueWrapper) => w.findAll('tbody th').map((t) => t.text())

  it('pagina de 20 en 20, ordenada per data descendent', async () => {
    const { w } = await munta()
    expect(codis(w)).toHaveLength(20)
    expect(codis(w).slice(0, 3)).toEqual(['C2026', 'C2023', 'M2013'])
    expect(w.text()).toContain('1–20 de 26')
    await w.findAll('button').find((b) => b.text() === 'Següent')!.trigger('click')
    expect(codis(w)).toHaveLength(6)
  })

  it('cerca sense accents, filtra per tipus, any i estat, i ho desa a la URL', async () => {
    const { w, r } = await munta()
    await w.find('#cv-cerca').setValue('generals')
    expect(codis(w)).toEqual(['C2026', 'C2023'])
    await w.find('#cv-cerca').setValue('')
    await w.find('#cv-tipus').setValue('2')
    expect(codis(w)).toEqual(['C2026', 'C2023'])
    await w.find('#cv-estat').setValue('oberta')
    expect(codis(w)).toEqual(['C2026'])
    await w.find('#cv-estat').setValue('')
    await w.find('#cv-any').setValue('2023')
    expect(codis(w)).toEqual(['C2023'])
    await flushPromises()
    expect(r.currentRoute.value.query).toMatchObject({ tipus: '2', any: '2023' })
    await w.findAll('button').find((b) => b.text() === 'Treu els filtres')!.trigger('click')
    expect(codis(w)).toHaveLength(20)
  })

  it('ordena per codi en clicar la capçalera', async () => {
    const { w } = await munta()
    await w.findAll('th button.ordena')[0]!.trigger('click')
    expect(w.findAll('thead th')[0]!.attributes('aria-sort')).toBe('ascending')
    expect(codis(w)[0]).toBe('C2023')
    await w.findAll('th button.ordena')[0]!.trigger('click')
    expect(codis(w)[0]).toBe('M2013')
  })
})
