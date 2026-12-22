// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { confirmacio } from '../src/composables/accio'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../src/router'
import EscrutiniView from '../src/views/gestio/EscrutiniView.vue'
import type { FilaEscrutini, LlistaEscrutini, MesaEscrutini } from '../src/api/gestio'
import { errorEscrutini, errorDesar, formataCodiMesa, llegeixCodiMesa, totalMesa } from '../src/utils/escrutini'

function resposta(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body }
}

const fila = (id: number, extra: Partial<FilaEscrutini> = {}): FilaEscrutini => ({
  id,
  distrito: 1,
  seccion: 1,
  letra: 'ABC'[id - 1]!,
  censo: 300,
  blancos: 0,
  nulos: 0,
  total_votantes: null,
  total_votos: 0,
  comunicada: false,
  hora_comunicada: null,
  version: 0,
  ...extra,
})

const mesa = (id: number, extra: Partial<MesaEscrutini> = {}): MesaEscrutini => ({
  ...fila(id),
  partits: [
    { opcion_id: 11, entel: 1, siglas: 'AAA', nombre: 'Partit A', color: '#DA291C', vots: 0 },
    { opcion_id: 12, entel: 2, siglas: 'BBB', nombre: 'Partit B', color: '#1E7E34', vots: 0 },
  ],
  ...extra,
})

function llista(estat = 'PROVES'): LlistaEscrutini {
  const meses = [fila(1), fila(2, { comunicada: true, hora_comunicada: '21:05', total_votos: 200 }), fila(3)]
  return {
    convocatoria: {
      id: 9,
      codigo: 'M2027',
      nombre: 'Prova',
      fecha: '2027-05-23',
      num_avances: 3,
      hores_avancos: ['11:00', '14:00', '18:00'],
      estado_participacio: 'PREPARACIO',
      estado_escrutini: estat as 'PROVES',
      entrada_participacio: false,
      dades_de_prova: false,
      entrada_escrutini: estat === 'PROVES' || estat === 'OBERTA',
      dades_de_prova_escrutini: estat === 'PROVES',
    },
    meses,
    resum: { meses: 3, escrutades: 1, pct_meses: 33.3, cens_total: 900, cens_escrutat: 300, pct_cens: 33.3, vots_escrutats: 200 },
  }
}

type Handler = (url: string, init?: RequestInit) => ReturnType<typeof resposta>

/** By default every reservation is granted to the current user. */
const reservaMeva: Handler = (_url, init) =>
  init?.method === 'DELETE' ? resposta(204) : resposta(200, { nom: 'Operador Prova', des_de: '21:00', meva: true })

async function munta(dades: LlistaEscrutini, handler: Handler, reserva: Handler = reservaMeva, regidors: unknown = null) {
  const f = vi.fn(async (url: string, init?: RequestInit) =>
    url.includes('/escrutini/meses')
      ? resposta(200, dades)
      : url.includes('/escrutini/regidors')
        ? resposta(200, { regidors })
        : url.endsWith('/reserva')
          ? reserva(url, init)
          : handler(url, init),
  )
  vi.stubGlobal('fetch', f)
  const router = createRouter({ history: createMemoryHistory(), routes })
  const w = mount(EscrutiniView, { global: { plugins: [router] }, attachTo: document.body })
  await flushPromises()
  return { w, f }
}

/** Writes of the scrutiny (not the reservations). */
const escriptura = (f: ReturnType<typeof vi.fn>, ...metodes: string[]) =>
  f.mock.calls.filter(([url, i]) => metodes.includes((i as RequestInit | undefined)?.method ?? '') && !String(url).endsWith('/reserva'))

async function obreMesa(w: ReturnType<typeof mount>, codi: string) {
  await w.find('#e-cerca').setValue(codi)
  await w.find('form[role="search"]').trigger('submit')
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  confirmacio.actual = null
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('regles d’escrutini', () => {
  it('total, total de votants i cens', () => {
    expect(totalMesa([280, 0], 0, 1)).toBe(281)
    // Acta de la mesa 1-1-A de les Generals 2026: 478 vots a partits + 6 blancs + 3 nuls = 487 votants
    expect(errorEscrutini(582, 487, [136, 14, 84, 3, 13, 0, 83, 33, 105, 3, 4], 6, 3)).toBeNull()
    expect(errorEscrutini(300, null, [290], 5, 5)).toContain('total de votants')
    expect(errorEscrutini(300, 301, [301], 0, 0)).toContain('no pot superar el cens')
    expect(errorEscrutini(300, 300, [289], 5, 5)).toContain('Falten 1 vots')
    expect(errorEscrutini(300, 299, [290], 5, 5)).toContain('Sobren 1 vots')
    expect(errorEscrutini(300, 0, [-1], 0, 0)).toContain('no negatius')
  })

  it('per desar sense escrutar només compten els negatius i el cens', () => {
    expect(errorDesar(300, 8, [10], 0, 0)).toBeNull()
    expect(errorDesar(300, null, [10], 0, 0)).toBeNull()
    expect(errorDesar(300, 301, [10], 0, 0)).toContain('no pot superar el cens')
    expect(errorDesar(300, 290, [299], 1, 1)).toContain('no poden superar el cens')
    expect(errorDesar(300, null, [-1], 0, 0)).toContain('no negatius')
  })

  it('cerca ràpida del codi de mesa', () => {
    expect(llegeixCodiMesa('1-1-a')).toEqual({ distrito: 1, seccion: 1, letra: 'A' })
    expect(llegeixCodiMesa(' 07 003 B ')).toEqual({ distrito: 7, seccion: 3, letra: 'B' })
    expect(llegeixCodiMesa('1-A')).toBeNull()
  })

  it('la cerca ràpida afegeix els guions', () => {
    const meses = [
      { distrito: 1, seccion: 1, letra: 'A' },
      { distrito: 2, seccion: 4, letra: 'A' },
      { distrito: 2, seccion: 12, letra: 'B' },
      { distrito: 10, seccion: 3, letra: 'U' },
    ]
    expect(formataCodiMesa('2', meses)).toBe('2-')
    expect(formataCodiMesa('24', meses)).toBe('2-4-')
    expect(formataCodiMesa('24a', meses)).toBe('2-4-A')
    expect(formataCodiMesa('21', meses)).toBe('2-1') // could still be 12: wait for the next key
    expect(formataCodiMesa('212b', meses)).toBe('2-12-B')
    expect(formataCodiMesa('1', meses)).toBe('1') // district 1 or 10
    expect(formataCodiMesa('103u', meses)).toBe('10-3-U')
    expect(formataCodiMesa('2-4', meses, true)).toBe('2-4') // deleting: no hyphen added back
    expect(formataCodiMesa('x', meses)).toBe('')
  })
})

describe('pantalla d’escrutini', () => {
  it('obre una mesa, calcula el total en directe i l’escruta', async () => {
    const { w, f } = await munta(llista(), (url, init) =>
      init?.method === 'POST'
        ? resposta(200, mesa(1, { comunicada: true, hora_comunicada: '21:30', total_votos: 153, total_votantes: 153, blancos: 1, nulos: 2, version: 1 }))
        : resposta(200, mesa(1)),
    )
    expect(w.text()).toContain('DADES DE PROVA')
    await obreMesa(w, '1-1-A')
    expect(w.text()).toContain('Mesa 1-1-A')
    expect(w.findAll('tbody th').map((t) => t.text())).toEqual(['AAA', 'BBB']) // ENTEL order
    expect(document.activeElement?.id).toBe('e-votants') // the first box of the acta
    const escruta = () => w.findAll('button').find((b) => b.text() === 'Escruta la mesa')!
    await w.find('#e-votants').setValue('153')
    await w.find('#e-nuls').setValue('2')
    await w.find('#e-blancs').setValue('1')
    await w.find('input[aria-label="Vots de AAA"]').setValue('100')
    expect(w.find('[data-quadre] strong').text()).toBe('103 / 153')
    expect(w.find('[data-quadre]').text()).toContain('Falten 50 vots')
    // it does not add up yet: a notice explains what to correct and nothing is sent
    await escruta().trigger('click')
    await flushPromises()
    expect(confirmacio.actual).toMatchObject({ tipus: 'error', nomesAcceptar: true })
    expect(confirmacio.actual!.missatge).toContain('Falten 50 vots')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(escriptura(f, 'POST')).toHaveLength(0)
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Vots de AAA') // cursor on the votes to review
    await w.find('input[aria-label="Vots de BBB"]').setValue('50')
    expect(w.find('[data-quadre]').text()).toContain('Quadra')
    expect(w.find('[data-quadre]').classes()).not.toContain('xifra-gran--pendent')
    await escruta().trigger('click')
    await flushPromises()
    const post = escriptura(f, 'POST')[0]!
    expect(post[0]).toBe('/api/v1/gestio/meses/1/escrutini')
    expect(JSON.parse(post[1]!.body as string)).toEqual({
      version: 0,
      vots: [
        { opcio_id: 11, vots: 100 },
        { opcio_id: 12, vots: 50 },
      ],
      blancs: 1,
      nuls: 2,
      total_votants: 153,
    })
    // a notice shows the new state; closing it goes back to the district to choose another mesa
    expect(confirmacio.actual).toMatchObject({ titol: 'Mesa 1-1-A ESCRUTADA', tipus: 'ok' })
    expect(confirmacio.actual!.detall.join(' ')).toContain('Total votants: 153')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(document.activeElement?.id).toBe('e-districte')
    expect(w.text()).toContain('escrutada a les 21:30')
  })

  it('Enter segueix l’ordre de l’acta: votants, nuls, blancs i candidatures', async () => {
    const { w } = await munta(llista(), () => resposta(200, mesa(1)))
    await obreMesa(w, '1-1-A')
    await w.find('#e-votants').trigger('keydown', { key: 'Enter' })
    expect(document.activeElement?.id).toBe('e-nuls')
    await w.find('#e-nuls').trigger('keydown', { key: 'Enter' })
    expect(document.activeElement?.id).toBe('e-blancs')
    await w.find('#e-blancs').trigger('keydown', { key: 'Enter' })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Vots de AAA')
    await w.find('input[aria-label="Vots de AAA"]').trigger('keydown', { key: 'Enter' })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Vots de BBB')
  })

  it('les fletxes amunt i avall passen al camp anterior o següent sense canviar el valor', async () => {
    const { w } = await munta(llista(), () => resposta(200, mesa(1)))
    await obreMesa(w, '1-1-A')
    const nuls = w.find<HTMLInputElement>('#e-nuls')
    await nuls.setValue('3')
    await nuls.trigger('keydown', { key: 'ArrowDown' })
    expect(document.activeElement?.id).toBe('e-blancs')
    await w.find('#e-blancs').trigger('keydown', { key: 'ArrowUp' })
    expect(document.activeElement?.id).toBe('e-nuls')
    await nuls.trigger('keydown', { key: 'ArrowUp' })
    expect(document.activeElement?.id).toBe('e-votants')
    expect(nuls.element.value).toBe('3')
  })

  it('sense total de votants o si sobren vots, en prémer els botons explica què cal corregir', async () => {
    const { w, f } = await munta(llista(), () => resposta(200, mesa(1)))
    await obreMesa(w, '1-1-A')
    const boto = (t: string) => w.findAll('button').find((b) => b.text() === t)!
    await w.find('input[aria-label="Vots de AAA"]').setValue('10')
    expect(w.find('[data-quadre]').text()).toContain('Informa el total de votants')
    await boto('Escruta la mesa').trigger('click')
    await flushPromises()
    expect(confirmacio.actual!.missatge).toContain('total de votants')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(document.activeElement?.id).toBe('e-votants')
    await w.find('#e-votants').setValue('8')
    expect(w.find('[data-quadre]').classes()).toContain('xifra-gran--error')
    await boto('Acceptar (sense escrutar)').trigger('click')
    await flushPromises()
    expect(confirmacio.actual).toMatchObject({ titol: 'La mesa 1-1-A no quadra', boto: 'Desa igualment' })
    expect(confirmacio.actual!.missatge).toContain('Sobren 2 vots')
    confirmacio.actual!.resol(null) // It could be saved anyway; here the operator corrects it first
    await flushPromises()
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Vots de AAA')
    await w.find('#e-votants').setValue('301') // above the census (300)
    expect(w.text()).toContain('no pot superar el cens')
    expect(escriptura(f, 'PUT', 'POST')).toHaveLength(0)
  })

  it('acceptar sense escrutar desa encara que no quadri, si es confirma', async () => {
    const { w, f } = await munta(llista(), (_url, init) =>
      init?.method === 'PUT' ? resposta(200, mesa(1, { total_votantes: 8, total_votos: 10, version: 1 })) : resposta(200, mesa(1)),
    )
    await obreMesa(w, '1-1-A')
    await w.find('#e-votants').setValue('8')
    await w.find('input[aria-label="Vots de AAA"]').setValue('10')
    await w.findAll('button').find((b) => b.text() === 'Acceptar (sense escrutar)')!.trigger('click')
    await flushPromises()
    expect(confirmacio.actual!.boto).toBe('Desa igualment')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    const put = escriptura(f, 'PUT')[0]
    expect(put).toBeTruthy()
    expect(JSON.parse(String(put![1]!.body))).toMatchObject({ total_votants: 8 })
    expect(confirmacio.actual).toMatchObject({ titol: 'Mesa 1-1-A desada', tipus: 'avis' })
    expect(confirmacio.actual!.missatge).toContain('sense quadrar')
    expect(escriptura(f, 'POST')).toHaveLength(0)
  })

  it('desar sense escrutar avisa que la mesa continua pendent i torna al districte', async () => {
    const { w } = await munta(llista(), (_url, init) =>
      init?.method === 'PUT' ? resposta(200, mesa(1, { total_votantes: 10, total_votos: 10, version: 1 })) : resposta(200, mesa(1)),
    )
    await obreMesa(w, '1-1-A')
    await w.find('#e-votants').setValue('10')
    await w.find('input[aria-label="Vots de AAA"]').setValue('10')
    await w.findAll('button').find((b) => b.text() === 'Acceptar (sense escrutar)')!.trigger('click')
    await flushPromises()
    expect(confirmacio.actual).toMatchObject({ titol: 'Mesa 1-1-A desada', tipus: 'avis' })
    expect(confirmacio.actual!.missatge).toContain('PENDENT')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(document.activeElement?.id).toBe('e-districte')
  })

  it('una mesa escrutada es corregeix desmarcant-la amb motiu', async () => {
    const escrutada = mesa(2, { comunicada: true, hora_comunicada: '21:05', total_votos: 200, version: 4 })
    const { w, f } = await munta(llista(), (_url, init) =>
      init?.method === 'DELETE' ? resposta(200, { ...escrutada, comunicada: false, hora_comunicada: null, version: 5 }) : resposta(200, escrutada),
    )
    await obreMesa(w, '1-1-B')
    expect(w.text()).toContain('Escrutada a les 21:05')
    expect((w.find('input[aria-label="Vots de AAA"]').element as HTMLInputElement).disabled).toBe(true)
    await w.findAll('button').find((b) => b.text() === 'Corregeix la mesa…')!.trigger('click')
    expect(confirmacio.actual).toMatchObject({ motiu: 'obligatori', perill: true })
    confirmacio.actual!.resol({ motiu: 'Error a l’acta' })
    await flushPromises()
    const del = f.mock.calls.find(([, i]) => i?.method === 'DELETE')!
    expect(JSON.parse(del[1]!.body as string)).toEqual({ version: 4, motiu: 'Error a l’acta' })
    expect((w.find('input[aria-label="Vots de AAA"]').element as HTMLInputElement).disabled).toBe(false)
  })

  it('conflicte de versió: avisa i recarrega la versió del servidor', async () => {
    const servidor = mesa(1, { version: 7, partits: mesa(1).partits.map((p) => ({ ...p, vots: 9 })) })
    const { w } = await munta(llista(), (_url, init) =>
      init?.method === 'PUT'
        ? resposta(409, { detail: 'Una altra persona ha modificat aquesta mesa.', info: { codi: 'VERSIO_OBSOLETA', mesa: servidor } })
        : resposta(200, mesa(1)),
    )
    await obreMesa(w, '1-1-A')
    await w.find('#e-votants').setValue('5')
    await w.find('input[aria-label="Vots de AAA"]').setValue('5')
    await w.findAll('button').find((b) => b.text().startsWith('Acceptar'))!.trigger('click')
    await flushPromises()
    expect(confirmacio.actual).toMatchObject({ tipus: 'error' })
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(w.text()).toContain('Algú altre ha modificat aquesta mesa')
    await w.findAll('button').find((b) => b.text() === 'Recarrega')!.trigger('click')
    expect((w.find('input[aria-label="Vots de AAA"]').element as HTMLInputElement).value).toBe('9')
  })

  it('llistes de meses pendents i fetes', async () => {
    const { w } = await munta(llista(), () => resposta(200, mesa(1)))
    await w.findAll('button').find((b) => b.text().startsWith('Pendents'))!.trigger('click')
    await flushPromises()
    expect(w.find('.llista-meses h2').text()).toBe('Meses pendents')
    expect(w.find('.llista-meses__resum').text()).toBe('2 meses · cens 600')
    await w.findAll('button').find((b) => b.text().startsWith('Escrutades'))!.trigger('click')
    await flushPromises()
    expect(w.find('.llista-meses h2').text()).toBe('Meses escrutades')
    expect(w.find('table').text()).toContain('21:05')
  })

  it('obrir una llista tanca el formulari; la mesa s’obre des del desplegable o amb «Obre»', async () => {
    const { w, f } = await munta(llista(), () => resposta(200, mesa(1)))
    await obreMesa(w, '1-1-A')
    expect(w.find('form.mesa').exists()).toBe(true)
    await w.findAll('button').find((b) => b.text().startsWith('Pendents'))!.trigger('click')
    await flushPromises()
    expect(w.find('form.mesa').exists()).toBe(false)
    expect(f.mock.calls.some(([url, i]) => String(url).endsWith('/meses/1/reserva') && i?.method === 'DELETE')).toBe(true)
    await w.find('button[aria-label="Obre la mesa 1-1-C"]').trigger('click')
    await flushPromises()
    expect(w.find('.llista-meses').exists()).toBe(false)
    expect(w.find('form.mesa').exists()).toBe(true)
  })

  it('les llistes s’ordenen per columna i mostren l’estat de cada mesa pendent', async () => {
    const dades = llista()
    dades.meses = [
      fila(1, { censo: 500 }),
      fila(3, { censo: 200, total_votantes: 8, total_votos: 10 }),
      fila(2, { censo: 300, total_votantes: 50, total_votos: 50 }),
    ]
    const { w } = await munta(dades, () => resposta(200, mesa(1)))
    await w.findAll('button').find((b) => b.text().startsWith('Pendents'))!.trigger('click')
    await flushPromises()
    const codis = () => w.findAll('tbody th').map((t) => t.text())
    expect(codis()).toEqual(['1-1-A', '1-1-B', '1-1-C'])
    expect(w.find('tbody').text()).toContain('No quadra: sobren 2')
    expect(w.find('tbody').text()).toContain('Desada')
    expect(w.find('tbody').text()).toContain('Sense dades')
    const cap = (t: string) => w.findAll('th button.ordena').find((b) => b.text().startsWith(t))!
    await cap('Cens').trigger('click')
    expect(codis()).toEqual(['1-1-A', '1-1-B', '1-1-C']) // cens, from the largest
    expect(w.findAll('th[aria-sort="descending"]')).toHaveLength(1)
    await cap('Cens').trigger('click')
    expect(codis()).toEqual(['1-1-C', '1-1-B', '1-1-A'])
    await cap('Estat').trigger('click')
    expect(codis()[0]).toBe('1-1-C') // «no quadra» first
  })

  it('una mesa no s’escruta amb 0 votants', async () => {
    const { w, f } = await munta(llista(), () => resposta(200, mesa(1, { total_votantes: 0 })))
    await obreMesa(w, '1-1-A')
    expect(w.find('[data-quadre]').text()).toContain('Informa el total de votants')
    expect(w.find('[data-quadre]').text()).not.toContain('Quadra')
    await w.findAll('button').find((b) => b.text() === 'Escruta la mesa')!.trigger('click')
    await flushPromises()
    expect(confirmacio.actual!.missatge).toContain('0 votants')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    expect(escriptura(f, 'POST')).toHaveLength(0)
    expect(document.activeElement?.id).toBe('e-votants')
  })

  it('amb el mòdul tancat només es pot consultar', async () => {
    const { w } = await munta(llista('TANCADA'), () => resposta(200, mesa(1)))
    expect(w.text()).toContain('només es pot consultar')
    await obreMesa(w, '1-1-A')
    expect(w.findAll('input[data-ordre]').every((i) => (i.element as HTMLInputElement).disabled)).toBe(true)
    expect(w.findAll('button').find((b) => b.text() === 'Escruta la mesa')!.attributes('disabled')).toBeDefined()
  })
})

describe('escrutini multiusuari: reserva de mesa', () => {
  const daMaria = { nom: 'Maria Prova', des_de: '21:05', meva: false }

  it('en obrir una mesa pendent la reserva a nom teu', async () => {
    const { w, f } = await munta(llista(), () => resposta(200, mesa(1)))
    await obreMesa(w, '1-1-A')
    const reserves = f.mock.calls.filter(([url]) => String(url).endsWith('/meses/1/reserva'))
    expect(reserves.map(([, i]) => i?.method)).toEqual(['POST'])
    expect(w.text()).toContain('Oberta per tu')
    expect((w.find('#e-votants').element as HTMLInputElement).disabled).toBe(false)
  })

  it('una mesa oberta per una altra persona és només de lectura i es pot prendre', async () => {
    let presa = false
    const { w, f } = await munta(
      llista(),
      () => resposta(200, mesa(1, { reserva: presa ? null : daMaria })),
      (_url, init) => {
        const prendre = JSON.parse(String(init?.body ?? '{}')).prendre
        if (init?.method === 'POST' && !prendre) return resposta(409, { detail: 'En edició', info: { codi: 'MESA_RESERVADA', reserva: daMaria } })
        presa = true
        return resposta(200, { nom: 'Operador Prova', des_de: '21:10', meva: true })
      },
    )
    await obreMesa(w, '1-1-A')
    expect(w.find('.ocupada').text()).toContain('En edició per Maria Prova des de les 21:05')
    expect(w.findAll('input[data-ordre]').every((i) => (i.element as HTMLInputElement).disabled)).toBe(true)
    expect(f.mock.calls.some(([url]) => String(url).endsWith('/reserva'))).toBe(false) // it was taken: not even asked
    await w.findAll('button').find((b) => b.text() === 'Pren la mesa…')!.trigger('click')
    await flushPromises()
    expect(confirmacio.actual).toMatchObject({ titol: 'Prendre la mesa 1-1-A', boto: 'Pren la mesa', perill: true })
    expect(confirmacio.actual!.missatge).toContain('Maria Prova')
    confirmacio.actual!.resol({ motiu: '' })
    await flushPromises()
    const post = f.mock.calls.find(([url, i]) => String(url).endsWith('/reserva') && i?.method === 'POST')!
    expect(JSON.parse(String(post[1]!.body))).toEqual({ prendre: true })
    expect(w.find('.ocupada').exists()).toBe(false)
    expect((w.find('#e-votants').element as HTMLInputElement).disabled).toBe(false)
  })

  it('el selector i la llista de pendents mostren qui té cada mesa', async () => {
    const dades = llista()
    dades.meses[2] = fila(3, { reserva: daMaria })
    const { w } = await munta(dades, () => resposta(200, mesa(1)))
    await w.find('#e-districte').setValue('1')
    await w.find('#e-seccio').setValue('1')
    const opcions = w.findAll('#e-mesa option').map((o) => o.text())
    expect(opcions).toContain('C · en ús (Maria Prova)')
    await w.findAll('button').find((b) => b.text().startsWith('Pendents'))!.trigger('click')
    expect(w.find('table').text()).toContain('En ús: Maria Prova')
  })

  it('si una altra persona pren la mesa, la pantalla passa a només lectura', async () => {
    vi.useFakeTimers()
    try {
      let presa = false
      const { w } = await munta(
        llista(),
        () => resposta(200, mesa(1)),
        (_url, init) =>
          init?.method === 'POST' && presa
            ? resposta(409, { detail: 'En edició', info: { codi: 'MESA_RESERVADA', reserva: daMaria } })
            : resposta(200, { nom: 'Operador Prova', des_de: '21:00', meva: true }),
      )
      await obreMesa(w, '1-1-A')
      presa = true
      await vi.advanceTimersByTimeAsync(30_000)
      await flushPromises()
      expect(confirmacio.actual?.titol).toBe('Maria Prova ha pres la mesa 1-1-A')
      confirmacio.actual!.resol({ motiu: '' })
      await flushPromises()
      expect(w.find('.ocupada').text()).toContain('Maria Prova')
      expect((w.find('#e-votants').element as HTMLInputElement).disabled).toBe(true)
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('escrutini multiusuari: alliberament per inactivitat', () => {
  const metodesReserva = (f: ReturnType<typeof vi.fn>) =>
    f.mock.calls.filter(([url]) => String(url).endsWith('/meses/1/reserva')).map(([, i]) => (i as RequestInit).method)

  it('després de 10 minuts sense escriure allibera la mesa i escriure la torna a reservar', async () => {
    vi.useFakeTimers()
    try {
      const { w, f } = await munta(llista(), () => resposta(200, mesa(1)))
      await obreMesa(w, '1-1-A')
      await w.find('#e-votants').setValue('120')
      await vi.advanceTimersByTimeAsync(9 * 60_000 + 30_000)
      expect(metodesReserva(f)).not.toContain('DELETE')
      expect(w.text()).toContain('Oberta per tu')

      await vi.advanceTimersByTimeAsync(60_000)
      await flushPromises()
      expect(metodesReserva(f)).toContain('DELETE')
      expect(w.find('.ocupada--inactiva').text()).toContain('Mesa alliberada per inactivitat')
      expect(w.text()).not.toContain('Oberta per tu')
      // what was typed stays on screen and the form is still editable
      const votants = w.find('#e-votants').element as HTMLInputElement
      expect(votants.value).toBe('120')
      expect(votants.disabled).toBe(false)

      const abans = metodesReserva(f).length
      await w.find('#e-votants').setValue('121')
      await flushPromises()
      expect(metodesReserva(f).slice(abans)).toEqual(['POST'])
      expect(w.find('.ocupada--inactiva').exists()).toBe(false)
      expect(w.text()).toContain('Oberta per tu')
    } finally {
      vi.useRealTimers()
    }
  })

  it('mentre s’escriu la reserva es manté', async () => {
    vi.useFakeTimers()
    try {
      const { w, f } = await munta(llista(), () => resposta(200, mesa(1)))
      await obreMesa(w, '1-1-A')
      await vi.advanceTimersByTimeAsync(6 * 60_000)
      await w.find('#e-votants').trigger('keydown', { key: 'ArrowDown' })
      await vi.advanceTimersByTimeAsync(6 * 60_000)
      await w.find('#e-nuls').setValue('3')
      await vi.advanceTimersByTimeAsync(9 * 60_000)
      await flushPromises()
      expect(metodesReserva(f)).not.toContain('DELETE')
      expect(w.find('.ocupada--inactiva').exists()).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it('«Continua amb la mesa» la torna a reservar; si l’ha agafada una altra persona, es veu qui', async () => {
    vi.useFakeTimers()
    try {
      let presa = false
      const { w } = await munta(
        llista(),
        () => resposta(200, mesa(1, { reserva: presa ? { nom: 'Maria Prova', des_de: '21:15', meva: false } : null })),
        (_url, init) =>
          init?.method === 'POST' && presa
            ? resposta(409, { detail: 'En edició', info: { codi: 'MESA_RESERVADA', reserva: { nom: 'Maria Prova', des_de: '21:15', meva: false } } })
            : init?.method === 'DELETE'
              ? resposta(204)
              : resposta(200, { nom: 'Operador Prova', des_de: '21:00', meva: true }),
      )
      await obreMesa(w, '1-1-A')
      await vi.advanceTimersByTimeAsync(10 * 60_000 + 30_000)
      await flushPromises()
      expect(w.find('.ocupada--inactiva').exists()).toBe(true)
      presa = true
      await w.findAll('button').find((b) => b.text() === 'Continua amb la mesa')!.trigger('click')
      await flushPromises()
      expect(w.find('.ocupada').text()).toContain('En edició per Maria Prova')
      expect((w.find('#e-votants').element as HTMLInputElement).disabled).toBe(true)
    } finally {
      vi.useRealTimers()
    }
  })
})
