<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Mòdul d'escrutini: vots per partit en l'ordre ENTEL, blancs, nuls, escrutar i corregir.
// No mira els avanços ni l'obertura de la mesa. Cada escriptura porta la versió de la mesa.
// la pantalla segueix l'acta (total votants, nuls, blancs i candidatures) i no s'escruta fins que
// partits + blancs + nuls = total de votants. «Acceptar (sense escrutar)» desa encara que no quadri.
// Multiusuari: en obrir una mesa pendent es reserva a nom teu i es renova mentre és oberta; si la
// té una altra persona, només es consulta o es pren amb confirmació.
// No s'escruta amb 0 votants; les llistes de pendents i escrutades tanquen el formulari i s'ordenen.
// Si passes 10 minuts sense escriure, la pantalla deixa de renovar la reserva i allibera la mesa.
// A les municipals, el repartiment de regidors (D'Hondt) amb les meses escrutades, al moment.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import BotoTornar from '../../components/BotoTornar.vue'
import { ETIQUETA_ESTAT } from '../../api/admin'
import {
  escrutini,
  type ConvocatoriaGestio,
  type FilaEscrutini,
  type MesaEscrutini,
  type Reserva,
  type ResumEscrutini,
} from '../../api/gestio'
import { ApiError } from '../../api/http'
import Avis from '../../components/Avis.vue'
import Consistori from '../../components/Consistori.vue'
import type { Consistori as DadesConsistori } from '../../api/public'
import { avisa, confirma, demanaConfirmacio } from '../../composables/accio'
import { usePlegable } from '../../composables/plegable'
import {
  diferenciaVotants,
  errorDesar,
  errorEscrutar,
  errorEscrutini,
  formataCodiMesa,
  llegeixCodiMesa,
  totalMesa,
} from '../../utils/escrutini'
import { pct } from '../../utils/participacio'

const conv = ref<ConvocatoriaGestio | null>(null)
const files = ref<FilaEscrutini[]>([])
const resum = ref<ResumEscrutini | null>(null)
const consistori = ref<DadesConsistori | null>(null)
const error = ref<string | null>(null)
const ok = ref<string | null>(null)
const carregant = ref(false)
const enCurs = ref(false)

const districte = ref<number | null>(null)
const seccio = ref<number | null>(null)
const mesaId = ref<number | null>(null)
const cerca = ref('')
const llista = ref<'pendents' | 'fetes' | null>(null)

const mesa = ref<MesaEscrutini | null>(null)
const vots = ref<Record<number, number>>({})
const blancs = ref(0)
const nuls = ref(0)
const votants = ref<number | null>(null)
const conflicte = ref<MesaEscrutini | null>(null)
/** Another person has the mesa open: read only until it is free or taken over. */
const ocupada = ref<Reserva | null>(null)
/** The open mesa is reserved for me and the reservation is being renewed. */
const reservada = ref(false)
const RENOVACIO_MS = 30_000
/** Without typing for this long, the screen stops renewing and releases the mesa. */
const INACTIVITAT_MS = 10 * 60_000
let renovador: number | undefined
/** Last time the operator typed in the form or (re)took the mesa (Date.now()). */
let ultimaActivitat = Date.now()
/** The mesa was released for inactivity: typing or «Continua» reserves it again if it is free. */
const inactiva = ref(false)
let refrescador: number | undefined
const resumObert = usePlegable('escrutini-resum')
// plegat per defecte: el resum d'una línia ja diu el repartiment; clau nova perquè no hereti l'estat obert
const regidorsObert = usePlegable('escrutini-regidors-resum', false)
const formulari = ref<HTMLFormElement | null>(null)

const potEscriure = computed(() => !!conv.value?.entrada_escrutini)
const districtes = computed(() => [...new Set(files.value.map((m) => m.distrito))].sort((a, b) => a - b))
const seccions = computed(() =>
  [...new Set(files.value.filter((m) => m.distrito === districte.value).map((m) => m.seccion))].sort((a, b) => a - b),
)
const mesesSeccio = computed(() =>
  files.value.filter((m) => m.distrito === districte.value && m.seccion === seccio.value),
)
const filesLlista = computed(() =>
  llista.value === null ? [] : files.value.filter((m) => m.comunicada === (llista.value === 'fetes')),
)

// ------------------------------------------------------------------ llistes ordenables
type ColLlista = 'mesa' | 'cens' | 'estat' | 'votants' | 'participacio' | 'hora'
const ordreLlista = ref<ColLlista>('mesa')
const sentitLlista = ref<'asc' | 'desc'>('asc')
const COLS_LLISTA: Record<'pendents' | 'fetes', { id: ColLlista; titol: string; num?: boolean }[]> = {
  pendents: [
    { id: 'mesa', titol: 'Mesa' },
    { id: 'cens', titol: 'Cens', num: true },
    { id: 'votants', titol: 'Vots / votants', num: true },
    { id: 'estat', titol: 'Estat' },
  ],
  fetes: [
    { id: 'mesa', titol: 'Mesa' },
    { id: 'cens', titol: 'Cens', num: true },
    { id: 'votants', titol: 'Votants', num: true },
    { id: 'participacio', titol: 'Participació', num: true },
    { id: 'hora', titol: 'Hora' },
  ],
}
/** State of a pending mesa in the list: in use, saved without adding up, saved, or nothing yet. */
function estatPendent(m: FilaEscrutini): { text: string; classe: string; ordre: number } {
  if (enUs(m)) return { text: `En ús: ${m.reserva!.nom}`, classe: 'en-us', ordre: 0 }
  const dif = m.total_votantes === null ? null : m.total_votantes - m.total_votos
  if (m.total_votantes !== null && dif !== 0)
    return { text: dif! > 0 ? `No quadra: falten ${dif}` : `No quadra: sobren ${-dif!}`, classe: 'no-quadra', ordre: 1 }
  if (m.total_votantes || m.total_votos) return { text: 'Desada', classe: 'desada', ordre: 2 }
  return { text: 'Sense dades', classe: 'buida', ordre: 3 }
}
const participacio = (m: FilaEscrutini) => (m.censo ? (m.total_votantes ?? m.total_votos) / m.censo : 0)
const CLAUS_LLISTA: Record<ColLlista, (m: FilaEscrutini) => number | string> = {
  mesa: (m) => m.distrito * 1_000_000 + m.seccion * 1_000 + m.letra.charCodeAt(0),
  cens: (m) => m.censo,
  estat: (m) => estatPendent(m).ordre,
  votants: (m) => m.total_votantes ?? m.total_votos,
  participacio,
  hora: (m) => m.hora_comunicada ?? '',
}
const filesOrdenades = computed(() => {
  const clau = CLAUS_LLISTA[ordreLlista.value]
  const signe = sentitLlista.value === 'asc' ? 1 : -1
  const mesa = CLAUS_LLISTA.mesa
  return [...filesLlista.value].sort((a, b) => {
    const [x, y] = [clau(a), clau(b)]
    return (x < y ? -1 : x > y ? 1 : 0) * signe || (mesa(a) as number) - (mesa(b) as number)
  })
})
const censLlista = computed(() => filesLlista.value.reduce((t, m) => t + m.censo, 0))
function ordenaLlista(col: ColLlista) {
  if (ordreLlista.value === col) sentitLlista.value = sentitLlista.value === 'asc' ? 'desc' : 'asc'
  else {
    ordreLlista.value = col
    sentitLlista.value = col === 'mesa' || col === 'estat' ? 'asc' : 'desc'
  }
}
const ariaSortLlista = (col: ColLlista) =>
  ordreLlista.value === col ? (sentitLlista.value === 'asc' ? 'ascending' : 'descending') : 'none'
const valorsVots = computed(() => (mesa.value ? mesa.value.partits.map((p) => vots.value[p.opcion_id] ?? 0) : []))
const total = computed(() => totalMesa(valorsVots.value, blancs.value, nuls.value))
const errorPerDesar = computed(() =>
  mesa.value ? errorDesar(mesa.value.censo, votants.value, valorsVots.value, blancs.value, nuls.value) : null,
)
const errorTotal = computed(() =>
  mesa.value ? errorEscrutini(mesa.value.censo, votants.value, valorsVots.value, blancs.value, nuls.value) : null,
)
const errorPerEscrutar = computed(() =>
  mesa.value ? errorEscrutar(mesa.value.censo, votants.value, valorsVots.value, blancs.value, nuls.value) : null,
)
/** Nothing dictated yet: no total votants, or 0 / 0. The counter does not say «Quadra». */
const senseVotants = computed(() => votants.value === null || (votants.value === 0 && total.value === 0))
/** Advances of the mesa (participació), shown for reference: 2 or 3 depending on the convocatòria. */
const avancos = computed(() => {
  const m = mesa.value
  if (!m) return []
  const valors = [m.avance1 ?? 0, m.avance2 ?? 0, m.avance3 ?? 0]
  const hores = [m.hora_avance1, m.hora_avance2, m.hora_avance3]
  return valors.slice(0, conv.value?.num_avances ?? 2).map((valor, k) => ({
    n: k + 1,
    valor,
    hora: hores[k] ?? conv.value?.hores_avancos?.[k] ?? null,
  }))
})
const diferencia = computed(() => diferenciaVotants(votants.value, total.value))
/** While typing, «falten N vots» and the empty total votants are shown in the counter, not as an error. */
const errorGreu = computed(() => {
  const m = mesa.value
  if (!m || !errorTotal.value || votants.value === null) return null
  if (votants.value <= m.censo && diferencia.value !== null && diferencia.value > 0) return null
  return errorTotal.value
})
const canviat = computed(() => {
  const m = mesa.value
  if (!m) return false
  return (
    votants.value !== m.total_votantes ||
    blancs.value !== m.blancos ||
    nuls.value !== m.nulos ||
    m.partits.some((p) => (vots.value[p.opcion_id] ?? 0) !== p.vots)
  )
})
const editable = computed(
  () => potEscriure.value && !!mesa.value && !mesa.value.comunicada && !conflicte.value && !ocupada.value,
)
const seguentPendent = computed(() => {
  const ordre = files.value
  const i = ordre.findIndex((m) => m.id === mesa.value?.id)
  return [...ordre.slice(i + 1), ...ordre.slice(0, Math.max(i, 0))].find((m) => !m.comunicada && !enUs(m)) ?? null
})

const codi = (m: { distrito: number; seccion: number; letra: string }) => `${m.distrito}-${m.seccion}-${m.letra}`
/** Pending mesa that another operator has open right now. */
const enUs = (m: FilaEscrutini) => !m.comunicada && !!m.reserva && !m.reserva.meva
const etiquetaEstat = (c: ConvocatoriaGestio) => ETIQUETA_ESTAT[c.estado_escrutini]

function missatgeError(e: unknown): string {
  return e instanceof ApiError ? e.message : 'No s’ha pogut contactar amb el servei.'
}

async function carregaLlista() {
  carregant.value = true
  try {
    const [r, reg] = await Promise.all([
      escrutini.llista('totes'),
      escrutini.regidors().catch(() => null), // the seats never block the screen
    ])
    conv.value = r.convocatoria
    files.value = r.meses
    resum.value = r.resum
    if (reg) consistori.value = reg.regidors
  } catch (e) {
    error.value = missatgeError(e)
  } finally {
    carregant.value = false
  }
}

function aplica(m: MesaEscrutini) {
  mesa.value = m
  vots.value = Object.fromEntries(m.partits.map((p) => [p.opcion_id, p.vots]))
  blancs.value = m.blancos
  nuls.value = m.nulos
  votants.value = m.total_votantes
  conflicte.value = null
  districte.value = m.distrito
  seccio.value = m.seccion
  mesaId.value = m.id
}

async function obre(id: number) {
  if (mesa.value && id !== mesa.value.id && canviat.value) {
    const descarta = await demanaConfirmacio(`La mesa ${codi(mesa.value)} té canvis sense desar. Vols descartar-los?`)
    if (!descarta) {
      mesaId.value = mesa.value.id
      return
    }
  }
  error.value = null
  ok.value = null
  try {
    if (mesa.value && mesa.value.id !== id) allibera()
    const m = await escrutini.mesa(id)
    aplica(m)
    ocupada.value = m.reserva && !m.reserva.meva ? m.reserva : null
    if (!ocupada.value) await reserva()
    llista.value = null
    await nextTick()
    primerCamp()?.focus()
  } catch (e) {
    error.value = missatgeError(e)
  }
}

// ------------------------------------------------------------------ reserva de la mesa
function aturaRenovacio() {
  window.clearInterval(renovador)
  renovador = undefined
}

/** Reserve (or renew) the open mesa for me. False if another person has it (then it is read only). */
async function reserva(prendre = false, renovacio = false): Promise<boolean> {
  const m = mesa.value
  if (!m || m.comunicada || !potEscriure.value) return false
  if (!renovacio) ultimaActivitat = Date.now()
  try {
    await escrutini.reserva(m.id, prendre)
    if (mesa.value?.id !== m.id) return false
    ocupada.value = null
    inactiva.value = false
    reservada.value = true
    renovador ??= window.setInterval(renova, RENOVACIO_MS)
    return true
  } catch (e) {
    if (e instanceof ApiError && (e.info as { codi?: string }).codi === 'MESA_RESERVADA') {
      if (mesa.value?.id === m.id) ocupada.value = (e.info as { reserva: Reserva }).reserva
      reservada.value = false
      aturaRenovacio()
      return false
    }
    if (e instanceof ApiError && (e.info as { codi?: string }).codi === 'MESA_ESCRUTADA') return false
    error.value = missatgeError(e)
    return false
  }
}

/** Every 30 s while the mesa is open. If someone has taken it, the screen becomes read only. */
async function renova() {
  const m = mesa.value
  if (!m || !reservada.value) return
  if (Date.now() - ultimaActivitat >= INACTIVITAT_MS) {
    // A forgotten tab must not keep the mesa; what was typed stays on screen
    allibera()
    inactiva.value = true
    return
  }
  if (await reserva(false, true)) return
  if (!ocupada.value || mesa.value?.id !== m.id) return
  aplica(await escrutini.mesa(m.id))
  await avisa({
    titol: `${ocupada.value.nom} ha pres la mesa ${codi(m)}`,
    missatge: 'La mesa passa a només lectura. Els canvis que no havies desat no s’han guardat.',
    tipus: 'avis',
  })
}

/** Show a list (pendents / escrutades): the scrutiny form is closed and the mesa released. */
async function mostraLlista(tipus: 'pendents' | 'fetes') {
  if (llista.value === tipus) {
    llista.value = null
    return
  }
  if (mesa.value) {
    if (canviat.value) {
      const descarta = await demanaConfirmacio(`La mesa ${codi(mesa.value)} té canvis sense desar. Vols descartar-los?`)
      if (!descarta) return
    }
    allibera()
    mesa.value = null
    mesaId.value = null
    ocupada.value = null
    conflicte.value = null
  }
  ok.value = null
  if (ordreLlista.value === 'hora' && tipus === 'pendents') ordreLlista.value = 'mesa'
  llista.value = tipus
}

/** Release my reservation (changing mesa, leaving the screen or closing the page). */
function allibera(keepalive = false) {
  aturaRenovacio()
  inactiva.value = false
  const m = mesa.value
  if (m && reservada.value) escrutini.allibera(m.id, keepalive).catch(() => undefined)
  reservada.value = false
}

/** Any key in the form counts as activity for the inactivity release. */
function activitat() {
  ultimaActivitat = Date.now()
}

/** Typing in a free mesa that was saved or released for inactivity reserves it again. */
async function editant() {
  activitat()
  const m = mesa.value
  if (!m || m.comunicada || reservada.value || ocupada.value) return
  if (!(await reserva()) && ocupada.value && mesa.value?.id === m.id) aplica(await escrutini.mesa(m.id))
}

async function prenMesa() {
  const m = mesa.value
  if (!m || !ocupada.value) return
  const resposta = await confirma({
    titol: `Prendre la mesa ${codi(m)}`,
    missatge: `${ocupada.value.nom} la té oberta des de les ${ocupada.value.des_de}. Si la prens, la seva pantalla passarà a només lectura i perdrà els canvis que no hagi desat. Queda registrat a l’auditoria.`,
    boto: 'Pren la mesa',
    perill: true,
  })
  if (!resposta) return
  if (await reserva(true)) {
    aplica(await escrutini.mesa(m.id)) // what the other person had saved
    await nextTick()
    primerCamp()?.focus()
  }
}

function primerCamp(): HTMLInputElement | null {
  return formulari.value?.querySelector<HTMLInputElement>('input[data-ordre]') ?? null
}

/** Quick search: the hyphens are added while typing; a complete, unique code opens the mesa at once. */
function escriuCerca(ev: Event) {
  const input = ev.target as HTMLInputElement
  const esborrant = ((ev as InputEvent).inputType ?? '').startsWith('delete')
  const f = formataCodiMesa(input.value, files.value, esborrant)
  cerca.value = f
  input.value = f
  const c = llegeixCodiMesa(f)
  if (!c || esborrant) return
  const mateixa = files.value.filter((m) => m.distrito === c.distrito && m.seccion === c.seccion)
  const unica = mateixa.some((m) => m.letra === c.letra) && !mateixa.some((m) => m.letra !== c.letra && m.letra.startsWith(c.letra))
  if (unica) cercaMesa()
}

function cercaMesa() {
  if (!cerca.value.trim()) return
  const c = llegeixCodiMesa(cerca.value)
  const m = c && files.value.find((f) => f.distrito === c.distrito && f.seccion === c.seccion && f.letra === c.letra)
  if (!m) {
    error.value = `No hi ha cap mesa ${cerca.value.trim() || ''} a la convocatòria vigent.`
    return
  }
  cerca.value = ''
  void obre(m.id)
}

/** Enter: go to the next field in the order of the acta (votants, nuls, blancs, parties), as Tab does. */
function seguent(ev: KeyboardEvent) {
  ev.preventDefault()
  const camps = [...(formulari.value?.querySelectorAll<HTMLInputElement>('input[data-ordre]') ?? [])]
  const i = camps.indexOf(ev.target as HTMLInputElement)
  const nou = camps[i + 1]
  if (nou) {
    nou.focus()
    nou.select()
  } else formulari.value?.querySelector<HTMLButtonElement>('button[data-accio="escruta"]')?.focus()
}

/** Arrow up/down: move to the previous/next number of the acta instead of changing the value. */
function mou(ev: KeyboardEvent, pas: number) {
  const camp = ev.target as HTMLInputElement
  if (!camp.matches?.('input[data-ordre]')) return
  ev.preventDefault()
  const camps = [...(formulari.value?.querySelectorAll<HTMLInputElement>('input[data-ordre]:not(:disabled)') ?? [])]
  const nou = camps[camps.indexOf(camp) + pas]
  if (nou) {
    nou.focus()
    nou.select()
  }
}

function valor(ev: Event): number {
  const v = (ev.target as HTMLInputElement).value
  return v === '' ? 0 : Number(v)
}

function valorBuit(ev: Event): number | null {
  const v = (ev.target as HTMLInputElement).value
  return v === '' ? null : Number(v)
}

function cos() {
  return {
    version: mesa.value!.version,
    vots: mesa.value!.partits.map((p) => ({ opcio_id: p.opcion_id, vots: vots.value[p.opcion_id] ?? 0 })),
    blancs: blancs.value,
    nuls: nuls.value,
    total_votants: votants.value,
  }
}

/** After closing the result: back to the district selector to choose the next mesa. */
async function triaAltraMesa() {
  await nextTick()
  document.getElementById('e-districte')?.focus()
}

async function executa(
  fn: () => Promise<MesaEscrutini>,
  missatge: (m: MesaEscrutini) => string,
  avis?: (m: MesaEscrutini) => Parameters<typeof avisa>[0],
): Promise<MesaEscrutini | null> {
  if (!mesa.value) return null
  enCurs.value = true
  error.value = null
  ok.value = null
  try {
    const m = await fn()
    aplica(m)
    // saving or scrutinising frees the mesa in the API; typing again reserves it again
    aturaRenovacio()
    reservada.value = false
    ocupada.value = null
    ok.value = missatge(m)
    await carregaLlista()
    if (avis) {
      await avisa(avis(m))
      await triaAltraMesa()
    }
    return m
  } catch (e) {
    error.value = missatgeError(e)
    if (e instanceof ApiError) {
      const info = e.info as { codi?: string; mesa?: MesaEscrutini }
      if (info.codi === 'VERSIO_OBSOLETA') conflicte.value = info.mesa ?? null
      if (info.codi === 'MESA_RESERVADA') {
        ocupada.value = (e.info as { reserva: Reserva }).reserva
        reservada.value = false
        aturaRenovacio()
      }
      if (info.codi === 'MODUL_NO_OBERT') await carregaLlista()
    }
    await avisa({ titol: 'No s’ha pogut desar la mesa', missatge: error.value, tipus: 'error' })
    return null
  } finally {
    enCurs.value = false
  }
}

/** Numbers of the acta as they are now (for the notices). */
function xifres(): string[] {
  const m = mesa.value!
  const out = [
    `Total votants: ${votants.value ?? '—'} (cens ${m.censo})`,
    `Vots comptats: ${total.value} (candidatures ${total.value - nuls.value - blancs.value} + nuls ${nuls.value} + blancs ${blancs.value})`,
  ]
  if (diferencia.value !== null && diferencia.value !== 0)
    out.push(diferencia.value > 0 ? `Falten ${diferencia.value} vots` : `Sobren ${-diferencia.value} vots`)
  return out
}

/** Puts the cursor on the field to review: the total votants or the first party. */
function enfocaCampARevisar() {
  const m = mesa.value!
  const camp =
    votants.value === null || votants.value === 0 || votants.value > m.censo
      ? document.getElementById('e-votants')
      : formulari.value?.querySelector<HTMLInputElement>('input[aria-label^="Vots de"]')
  ;(camp as HTMLInputElement | null)?.focus()
  ;(camp as HTMLInputElement | null)?.select?.()
}

/** Explains what to correct and puts the cursor on the field to review. Returns false if it cannot go on. */
async function comprova(error: string | null, titol: string): Promise<boolean> {
  if (!error) return true
  await avisa({ titol, missatge: error, detall: xifres(), tipus: 'error', boto: 'Corregeix-ho' })
  await nextTick()
  enfocaCampARevisar()
  return false
}

async function desa() {
  if (!mesa.value) return
  if (!canviat.value) {
    await avisa({ titol: `Mesa ${codi(mesa.value)}`, missatge: 'No hi ha cap canvi per desar.', tipus: 'avis' })
    return
  }
  if (!(await comprova(errorPerDesar.value, `La mesa ${codi(mesa.value)} no es pot desar`))) return
  // If it does not add up it is saved anyway (on confirmation) and the mesa stays pending.
  const descuadre = errorTotal.value
  if (descuadre) {
    const resposta = await confirma({
      titol: `La mesa ${codi(mesa.value)} no quadra`,
      missatge: `${descuadre} Es desarà tal com està i la mesa quedarà PENDENT. Quan el transmissor torni a trucar, corregeix només el que estigui malament i escruta-la.`,
      detall: xifres(),
      boto: 'Desa igualment',
      tipus: 'avis',
    })
    if (!resposta) {
      await nextTick()
      enfocaCampARevisar()
      return
    }
  }
  await executa(
    () => escrutini.desa(mesa.value!.id, cos()),
    (m) => `Mesa ${codi(m)} desada (sense escrutar)${descuadre ? ', sense quadrar' : ''}.`,
    (m) => ({
      titol: `Mesa ${codi(m)} desada`,
      missatge: descuadre
        ? `S’ha desat sense quadrar. ${descuadre} La mesa continua PENDENT fins que la corregeixis i l’escrutis.`
        : 'Les dades quadren i s’han desat, però la mesa continua PENDENT: encara no està escrutada.',
      detall: xifres(),
      tipus: 'avis',
      boto: 'Tria una altra mesa',
    }),
  )
}

async function escruta() {
  if (!mesa.value || !(await comprova(errorPerEscrutar.value, `La mesa ${codi(mesa.value)} no es pot escrutar`))) return
  await executa(
    () => escrutini.escruta(mesa.value!.id, cos()),
    (m) => `Mesa ${codi(m)} escrutada a les ${m.hora_comunicada}: ${m.total_votos} vots.`,
    (m) => ({
      titol: `Mesa ${codi(m)} ESCRUTADA`,
      missatge: `Escrutada a les ${m.hora_comunicada}. Ja compta als resultats${conv.value?.dades_de_prova_escrutini ? ' (DADES DE PROVA)' : ''}.`,
      detall: [
        ...xifres(),
        `Participació: ${pct(m.total_votantes ?? m.total_votos, m.censo)}`,
        seguentPendent.value ? `Següent mesa pendent: ${codi(seguentPendent.value)}` : 'No queda cap mesa pendent.',
      ],
      tipus: 'ok',
      boto: 'Tria una altra mesa',
    }),
  )
}

async function desmarca() {
  if (!mesa.value) return
  const resposta = await confirma({
    titol: `Corregir la mesa ${codi(mesa.value)}`,
    missatge: 'La mesa deixarà d’estar escrutada (els vots es conserven) perquè la puguis corregir i tornar a escrutar.',
    motiu: 'obligatori',
    boto: 'Desmarca per corregir',
    perill: true,
  })
  if (!resposta) return
  await executa(
    () => escrutini.desmarca(mesa.value!.id, mesa.value!.version, resposta.motiu),
    (m) => `Mesa ${codi(m)} desmarcada. Ja es pot corregir i tornar a escrutar.`,
  )
  await reserva()
  await nextTick()
  document.getElementById('e-votants')?.focus()
}

function cancela() {
  if (mesa.value) aplica(mesa.value)
  error.value = null
}

async function recarrega() {
  if (!mesa.value) return
  try {
    const m = conflicte.value ?? (await escrutini.mesa(mesa.value.id))
    aplica(m)
    if (m.reserva && !m.reserva.meva) ocupada.value = m.reserva
    error.value = null
  } catch (e) {
    error.value = missatgeError(e)
  }
}

watch(districte, (d, abans) => {
  if (abans !== null && d !== mesa.value?.distrito) seccio.value = null
})

const surt = () => allibera(true)
onMounted(() => {
  void carregaLlista()
  // other operators' reservations and scrutinised mesas, every 30 s
  refrescador = window.setInterval(() => void carregaLlista(), RENOVACIO_MS)
  window.addEventListener('pagehide', surt)
})
onBeforeUnmount(() => {
  window.clearInterval(refrescador)
  window.removeEventListener('pagehide', surt)
  allibera(true)
})
</script>

<template>
  <section aria-labelledby="titol-escrutini">
    <BotoTornar to="/gestio" text="Gestió" />
    <h1 id="titol-escrutini" class="titol-pagina">Escrutini de mesa</h1>
    <p v-if="carregant && !conv">Carregant…</p>

    <template v-if="conv">
      <p class="capcalera">
        <strong>{{ conv.codigo }} · {{ conv.nombre }}</strong>
        <span class="insignia" :class="`insignia--${conv.estado_escrutini}`">Escrutini: {{ etiquetaEstat(conv) }}</span>
      </p>
      <Avis v-if="conv.dades_de_prova_escrutini" tipus="avis">DADES DE PROVA: el mòdul d’escrutini està en proves.</Avis>
      <Avis v-if="!conv.entrada_escrutini" tipus="avis">
        El mòdul d’escrutini està en {{ etiquetaEstat(conv) }}: només es pot consultar.
      </Avis>

      <details v-if="resum" class="plegable" :open="resumObert" @toggle="resumObert = ($event.target as HTMLDetailsElement).open">
        <summary>
          <span class="plegable__titol">Estat de l’escrutini</span>
          <span class="plegable__resum">
            {{ resum.escrutades }} / {{ resum.meses }} meses · {{ pct(resum.cens_escrutat, resum.cens_total) }} del cens ·
            {{ resum.meses - resum.escrutades }} pendents
          </span>
        </summary>
      <ul class="comptadors" aria-label="Estat de l’escrutini">
        <li class="card comptador">
          <span class="comptador__nom">Meses escrutades</span>
          <span class="comptador__xifra">{{ resum.escrutades }} / {{ resum.meses }}</span>
          <progress :value="resum.escrutades" :max="resum.meses || 1" aria-label="Meses escrutades" />
          <small>{{ pct(resum.escrutades, resum.meses) }} de les meses</small>
        </li>
        <li class="card comptador">
          <span class="comptador__nom">Cens escrutat</span>
          <span class="comptador__xifra">{{ pct(resum.cens_escrutat, resum.cens_total) }}</span>
          <small>{{ resum.cens_escrutat.toLocaleString('ca') }} de {{ resum.cens_total.toLocaleString('ca') }} electors</small>
        </li>
        <li class="card comptador">
          <span class="comptador__nom">Meses pendents</span>
          <span class="comptador__xifra">{{ resum.meses - resum.escrutades }}</span>
          <small>{{ resum.vots_escrutats.toLocaleString('ca') }} vots escrutats</small>
        </li>
      </ul>
      </details>

      <details v-if="consistori" class="plegable" :open="regidorsObert" @toggle="regidorsObert = ($event.target as HTMLDetailsElement).open">
        <summary>
          <span class="plegable__titol">Regidors</span>
          <span class="plegable__resum resum-regidors">
            <template v-if="consistori.assignats || consistori.sorteig">
              <span v-for="p in consistori.partits.filter((x) => x.regidors > 0)" :key="p.opcion_id" class="resum-regidors__partit">
                <span class="resum-regidors__color" :style="{ background: p.color }" aria-hidden="true"></span>{{ p.siglas }}
                <strong>{{ p.regidors }}</strong>
              </span>
              <span v-if="consistori.sorteig" class="resum-regidors__partit">sorteig <strong>{{ consistori.sorteig.regidors }}</strong></span>
              <span class="resum-regidors__estat">{{
                consistori.provisional ? `provisional · ${consistori.meses_escrutades}/${consistori.meses} meses` : 'escrutini complet'
              }}</span>
            </template>
            <template v-else>{{ consistori.total }} regidors · cap mesa escrutada</template>
          </span>
        </summary>
        <Consistori :dades="consistori" titol-id="titol-regidors-gestio" />
      </details>

      <div class="filtres" role="group" aria-label="Tria de la mesa">
        <div class="camp">
          <label for="e-districte">Districte</label>
          <select id="e-districte" v-model="districte">
            <option :value="null">—</option>
            <option v-for="d in districtes" :key="d" :value="d">{{ d }}</option>
          </select>
        </div>
        <div class="camp">
          <label for="e-seccio">Secció</label>
          <select id="e-seccio" v-model="seccio" :disabled="districte === null">
            <option :value="null">—</option>
            <option v-for="s in seccions" :key="s" :value="s">{{ s }}</option>
          </select>
        </div>
        <div class="camp">
          <label for="e-mesa">Mesa</label>
          <select id="e-mesa" v-model="mesaId" :disabled="seccio === null" @change="mesaId !== null && obre(mesaId)">
            <option :value="null">—</option>
            <option v-for="m in mesesSeccio" :key="m.id" :value="m.id">
              {{ m.letra }}{{ m.comunicada ? ' ✓' : enUs(m) ? ` · en ús (${m.reserva!.nom})` : '' }}
            </option>
          </select>
        </div>
        <form class="camp cerca" role="search" @submit.prevent="cercaMesa">
          <label for="e-cerca">Cerca ràpida</label>
          <input id="e-cerca" :value="cerca" placeholder="p. ex. 2-4-A" autocomplete="off" inputmode="text"
            aria-describedby="e-cerca-ajuda" @input="escriuCerca" />
          <small id="e-cerca-ajuda" class="sr-only">Escriu els números i la lletra: els guions s’afegeixen sols.</small>
        </form>
        <div class="segmentat" role="group" aria-label="Llistes de meses">
          <button type="button" :aria-pressed="llista === 'pendents'" @click="mostraLlista('pendents')">
            Pendents <span class="segmentat__n">{{ resum ? resum.meses - resum.escrutades : '' }}</span>
          </button>
          <button type="button" :aria-pressed="llista === 'fetes'" @click="mostraLlista('fetes')">
            Escrutades <span class="segmentat__n">{{ resum?.escrutades ?? '' }}</span>
          </button>
        </div>
      </div>

      <Avis v-if="error">{{ error }}</Avis>
      <Avis v-if="ok && !error" tipus="ok">
        {{ ok }}
        <button v-if="seguentPendent && mesa?.comunicada" type="button" class="boto boto--petit" @click="obre(seguentPendent.id)">
          Següent mesa pendent: {{ codi(seguentPendent) }}
        </button>
      </Avis>

      <section v-if="llista" class="card llista-meses" :aria-labelledby="`titol-llista-${llista}`">
        <header class="llista-meses__cap">
          <h2 :id="`titol-llista-${llista}`" class="llista-meses__titol">
            {{ llista === 'pendents' ? 'Meses pendents' : 'Meses escrutades' }}
          </h2>
          <span class="llista-meses__resum">{{ filesLlista.length }} meses · cens {{ censLlista.toLocaleString('ca') }}</span>
        </header>
        <p v-if="!filesLlista.length" class="llista-meses__buida">
          {{ llista === 'pendents' ? 'No queda cap mesa pendent.' : 'Encara no s’ha escrutat cap mesa.' }}
        </p>
        <div v-else class="taula-contenidor">
          <table class="taula taula-llista">
            <caption class="sr-only">
              {{ llista === 'pendents' ? 'Meses pendents' : 'Meses escrutades' }}. Es pot ordenar per qualsevol columna.
            </caption>
            <thead>
              <tr>
                <th v-for="c in COLS_LLISTA[llista]" :key="c.id" scope="col" :class="{ num: c.num }" :aria-sort="ariaSortLlista(c.id)">
                  <button type="button" class="ordena" @click="ordenaLlista(c.id)">
                    {{ c.titol }}
                    <span class="fletxa" aria-hidden="true">{{ ordreLlista === c.id ? (sentitLlista === 'asc' ? '▲' : '▼') : '↕' }}</span>
                  </button>
                </th>
                <th scope="col"><span class="sr-only">Accions</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in filesOrdenades" :key="m.id" class="fila-mesa" @click="obre(m.id)">
                <th scope="row" class="codi-mesa">{{ codi(m) }}</th>
                <td class="num">{{ m.censo.toLocaleString('ca') }}</td>
                <template v-if="llista === 'pendents'">
                  <td class="num">
                    <template v-if="m.total_votantes !== null || m.total_votos">{{ m.total_votos }} / {{ m.total_votantes ?? '—' }}</template>
                    <template v-else>—</template>
                  </td>
                  <td><span class="xip" :class="`xip--${estatPendent(m).classe}`">{{ estatPendent(m).text }}</span></td>
                </template>
                <template v-else>
                  <td class="num">{{ (m.total_votantes ?? m.total_votos).toLocaleString('ca') }}</td>
                  <td class="num">{{ pct(m.total_votantes ?? m.total_votos, m.censo) }}</td>
                  <td>{{ m.hora_comunicada ?? '—' }}</td>
                </template>
                <td class="accio">
                  <button type="button" class="boto boto--petit" :aria-label="`Obre la mesa ${codi(m)}`" @click.stop="obre(m.id)">
                    Obre
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <form v-if="mesa && !llista" ref="formulari" class="card mesa" :aria-label="`Escrutini de la mesa ${codi(mesa)}`" @submit.prevent
        @keydown="activitat" @keydown.up="mou($event, -1)" @keydown.down="mou($event, 1)" @input="editant">
        <!-- Fitxa de la mesa: identificació, cens destacat i avanços de la participació (només lectura). -->
        <div class="fitxa">
          <div class="fitxa__id">
            <h2 class="fitxa__titol" :aria-label="`Mesa ${codi(mesa)}: districte ${mesa.distrito}, secció ${mesa.seccion}, mesa ${mesa.letra}`">
              Mesa {{ codi(mesa) }}
            </h2>
            <span v-if="mesa.comunicada" class="estat-mesa estat-mesa--escrutada">✓ Escrutada a les {{ mesa.hora_comunicada }}</span>
            <span v-else class="estat-mesa estat-mesa--pendent">Pendent</span>
            <span v-if="reservada && !mesa.comunicada" class="estat-mesa estat-mesa--meva" title="Els altres operadors la veuen en ús">
              Oberta per tu
            </span>
          </div>
          <dl class="fitxa__xifres">
            <div class="xifra xifra--cens" :class="{ 'xifra--escrutada': mesa.comunicada }">
              <dt>Electors (cens)</dt>
              <dd>{{ mesa.censo.toLocaleString('ca') }}</dd>
            </div>
            <div v-for="a in avancos" :key="a.n" class="xifra">
              <dt>Avanç {{ a.n }}<template v-if="a.hora"> · {{ a.hora }}</template></dt>
              <dd>{{ a.valor ? a.valor.toLocaleString('ca') : '—' }}</dd>
              <small v-if="a.valor">{{ pct(a.valor, mesa.censo) }}</small>
            </div>
          </dl>
        </div>

        <!-- Capçalera fixa: dades de l'acta (mateix ordre que l'acta), comprovació en directe i botons. -->
        <div v-if="ocupada && !mesa.comunicada" class="ocupada" role="status">
          <span>
            <strong>En edició per {{ ocupada.nom }}</strong> des de les {{ ocupada.des_de }}: només la pots consultar.
          </span>
          <button type="button" class="boto boto--perill" aria-haspopup="dialog" @click="prenMesa">Pren la mesa…</button>
        </div>
        <div v-else-if="inactiva && !mesa.comunicada" class="ocupada ocupada--inactiva" role="status">
          <span>
            <strong>Mesa alliberada per inactivitat.</strong> Has estat 10 minuts sense escriure i ara la pot obrir un
            altre operador. El que havies escrit encara és a la pantalla; si continues, es tornarà a reservar.
          </span>
          <button type="button" class="boto" @click="editant">Continua amb la mesa</button>
        </div>

        <div class="capcalera-acta">
          <fieldset class="acta">
            <legend>Dades de l’acta</legend>
            <div class="camp acta__votants">
              <label for="e-votants">
                Total votants
                <span class="info" tabindex="0" role="img" aria-label="Ajuda"
                  title="Electors censats que han votat + interventors no censats a la mesa (A+B)">ⓘ</span>
              </label>
              <input id="e-votants" :value="votants ?? ''" type="number" inputmode="numeric" min="0" :max="mesa.censo"
                class="xifra xifra--gran" data-ordre :disabled="!editable" aria-describedby="e-votants-ajuda"
                @input="votants = valorBuit($event)" @keydown.enter="seguent" />
              <span id="e-votants-ajuda" class="sr-only">Electors censats que han votat més interventors no censats (A+B)</span>
            </div>
            <div class="acta__vots">
              <div class="camp camp--linia">
                <label for="e-nuls">Vots nuls</label>
                <input id="e-nuls" :value="nuls" type="number" inputmode="numeric" min="0" class="xifra" data-ordre
                  :disabled="!editable" @input="nuls = valor($event)" @keydown.enter="seguent" />
              </div>
              <div class="camp camp--linia">
                <label for="e-blancs">Vots en blanc</label>
                <input id="e-blancs" :value="blancs" type="number" inputmode="numeric" min="0" class="xifra" data-ordre
                  :disabled="!editable" @input="blancs = valor($event)" @keydown.enter="seguent" />
              </div>
            </div>
          </fieldset>

          <div class="xifra-gran" :class="{
            'xifra-gran--error': !mesa.comunicada && diferencia !== null && diferencia < 0,
            'xifra-gran--pendent': !mesa.comunicada && (senseVotants || diferencia === null || diferencia > 0),
          }" aria-live="polite" data-quadre>
            <span>Vots comptats</span>
            <strong>{{ total }}<template v-if="votants !== null"> / {{ votants }}</template></strong>
            <small v-if="senseVotants">Informa el total de votants</small>
            <small v-else-if="diferencia! > 0">Falten {{ diferencia }} vots</small>
            <small v-else-if="diferencia! < 0">Sobren {{ -diferencia! }} vots</small>
            <small v-else>Quadra ✓</small>
            <small class="participacio">Participació {{ senseVotants ? '—' : pct(votants!, mesa.censo) }}</small>
          </div>

          <div class="accions">
            <template v-if="conflicte">
              <Avis>Algú altre ha modificat aquesta mesa.</Avis>
              <button type="button" class="boto boto--principal" @click="recarrega">Recarrega</button>
            </template>
            <template v-else-if="!mesa.comunicada">
              <button type="button" class="boto boto--principal" data-accio="escruta" aria-haspopup="dialog"
                :disabled="!editable || enCurs" @click="escruta">Escruta la mesa</button>
              <button type="button" class="boto" data-accio="desa" aria-haspopup="dialog" :disabled="!editable || enCurs"
                @click="desa">Acceptar (sense escrutar)</button>
              <button type="button" class="boto boto--petit" :disabled="enCurs || !canviat" @click="cancela">Desfés els canvis</button>
            </template>
            <button v-else-if="potEscriure" type="button" class="boto" aria-haspopup="dialog" :disabled="enCurs" @click="desmarca">
              Corregeix la mesa…
            </button>
          </div>
        </div>
        <Avis v-if="errorGreu">{{ errorGreu }}</Avis>

        <div class="taula-contenidor">
          <table class="taula partits">
            <caption class="sr-only">Vots obtinguts per cada candidatura, en l’ordre de l’acta</caption>
            <thead>
              <tr>
                <th scope="col" class="num">Núm.</th>
                <th scope="col">Candidatura</th>
                <th scope="col">Sigles</th>
                <th scope="col" class="num">Vots</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in mesa.partits" :key="p.opcion_id">
                <td class="num">{{ p.entel }}</td>
                <td><span class="mostra" :style="{ background: p.color }" aria-hidden="true" />{{ p.nombre }}</td>
                <th scope="row">{{ p.siglas }}</th>
                <td class="num">
                  <input :value="vots[p.opcion_id] ?? 0" type="number" inputmode="numeric" min="0" class="xifra" data-ordre
                    :disabled="!editable" :aria-label="`Vots de ${p.siglas}`"
                    @input="vots[p.opcion_id] = valor($event)" @keydown.enter="seguent" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>

      </form>
    </template>
  </section>
</template>

<style scoped>
.capcalera,
.mesa__cap {
  display: flex;
  gap: 0.75rem;
  align-items: center;
  flex-wrap: wrap;
}
.comptadors {
  list-style: none;
  padding: 0;
  margin: 0.75rem 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr));
  gap: 0.6rem;
}
.comptador {
  display: grid;
  gap: 0.25rem;
}
.comptador__nom {
  font-weight: 600;
}
.comptador__xifra {
  font-size: 1.4rem;
  font-weight: 700;
  color: var(--color-red-dark);
}
.comptador progress {
  width: 100%;
  accent-color: var(--color-ok-dark);
}
.cerca input {
  width: 7rem;
}
.botons {
  display: flex;
  gap: 0.4rem;
  flex-wrap: wrap;
}
.mesa {
  margin-top: 0.75rem;
}
.partits input.xifra,
.acta input.xifra {
  width: 6.5rem;
  text-align: right;
  font: inherit;
  padding: 0.2rem 0.35rem;
  border: 1px solid var(--color-border);
  border-radius: 6px;
}
input.xifra:focus {
  outline: 3px solid var(--color-focus);
  outline-offset: 1px;
}
.mostra {
  display: inline-block;
  width: 0.9rem;
  height: 0.9rem;
  border-radius: 3px;
  margin-right: 0.4rem;
  vertical-align: -0.1rem;
  border: 1px solid rgba(0, 0, 0, 0.2);
}
.totals {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  align-items: flex-end;
  margin: 0.75rem 0;
}
.xifra-gran {
  display: grid;
  padding: 0.4rem 0.8rem;
  border-radius: 8px;
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.xifra-gran strong {
  font-size: 1.6rem;
}
.xifra-gran--error {
  background: var(--color-red-light);
  color: var(--color-red-dark);
}
.xifra-gran--pendent {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.xifra-gran--neutra {
  background: var(--color-bg);
  color: var(--color-text);
}
.fitxa {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  align-items: stretch;
  justify-content: space-between;
  padding-bottom: 0.75rem;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 0.5rem;
}
.fitxa__id {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.9rem;
}
.estat-mesa {
  display: inline-block;
  padding: 0.35rem 1rem;
  border-radius: 999px;
  font-size: 1.15rem;
  font-weight: 700;
  border: 2px solid currentColor;
}
.estat-mesa--pendent {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.estat-mesa--escrutada {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.estat-mesa--meva {
  font-size: 0.85rem;
  padding: 0.2rem 0.7rem;
  border: 1px dashed var(--color-border);
  background: var(--color-white);
  color: var(--color-text-muted);
}
/* Mesa oberta per una altra persona: avís a sobre de les dades de l'acta. */
.ocupada {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  margin: 0 0 1rem;
  padding: 0.75rem 1rem;
  border-radius: var(--radius);
  border: 1px solid var(--color-pending-dark);
  border-left-width: 4px;
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
/* Mesa alliberada per inactivitat: avís neutre, la mesa encara es pot reprendre. */
.ocupada--inactiva {
  border-color: var(--color-text-muted);
  background: var(--color-white);
  color: var(--color-text);
}
/* Llistes de meses pendents i escrutades. */
.llista-meses {
  margin-top: 1rem;
  padding: 0;
  overflow: hidden;
}
.llista-meses__cap {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.9rem 1.1rem;
  border-bottom: 1px solid var(--color-border);
  border-left: 4px solid var(--color-red-dark);
}
.llista-meses__titol {
  margin: 0;
  font-size: 1.15rem;
  color: var(--color-red-dark);
}
.llista-meses__resum {
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.llista-meses__buida {
  margin: 0;
  padding: 1.2rem;
  color: var(--color-text-muted);
}
.llista-meses .taula-contenidor {
  max-height: 60vh;
  overflow: auto;
}
.taula-llista thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  padding: 0.6rem 0.8rem;
}
.taula-llista td,
.taula-llista tbody th {
  padding: 0.45rem 0.8rem;
}
.taula-llista tbody th.codi-mesa {
  background: transparent;
  font-variant-numeric: tabular-nums;
}
.fila-mesa {
  cursor: pointer;
}
.fila-mesa:nth-child(even) {
  background: var(--color-bg);
}
.fila-mesa:hover {
  background: var(--color-red-light);
}
.taula-llista .accio {
  text-align: right;
  width: 1%;
  white-space: nowrap;
}
.xip {
  display: inline-block;
  padding: 0.1rem 0.6rem;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 600;
  white-space: nowrap;
}
.xip--en-us {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.xip--no-quadra {
  background: var(--color-red-light);
  color: var(--color-red-dark);
}
.xip--desada {
  background: #e7eef8;
  color: #1f3a5f;
}
.xip--buida {
  background: #f0eeee;
  color: var(--color-text-muted);
}
.en-us {
  display: inline-block;
  margin-left: 0.5rem;
  padding: 0.05rem 0.5rem;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.fitxa__titol {
  margin: 0;
  font-size: 1.6rem;
  color: var(--color-red-dark);
  line-height: 1.1;
}
.fitxa__xifres {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  margin: 0;
}
.xifra {
  display: grid;
  align-content: center;
  min-width: 7.5rem;
  padding: 0.4rem 0.8rem;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--color-bg);
}
.xifra dt {
  font-size: 0.8rem;
  color: var(--color-text-muted);
}
.xifra dd {
  margin: 0;
  font-size: 1.35rem;
  font-weight: 700;
}
.xifra small {
  font-size: 0.8rem;
  color: var(--color-text-muted);
}
/* Mateix to que «Pendent» i «Vots comptats»: les tres xifres que es miren alhora. */
.xifra--cens {
  background: var(--color-pending-light);
  border-color: var(--color-pending-dark);
}
.xifra--cens dt,
.xifra--cens dd {
  color: var(--color-pending-dark);
}
.xifra--cens dd {
  font-size: 1.7rem;
}
/* Mesa escrutada: cens, estat i vots comptats en verd. */
.xifra--cens.xifra--escrutada {
  background: var(--color-ok-light);
  border-color: var(--color-ok-dark);
}
.xifra--cens.xifra--escrutada dt,
.xifra--cens.xifra--escrutada dd {
  color: var(--color-ok-dark);
}
.acta__votants {
  display: grid;
  gap: 0.25rem;
  align-content: start;
}
.acta__vots {
  display: grid;
  gap: 0.4rem;
}
.camp--linia {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
}
.camp--linia label {
  min-width: 7rem;
}
input.xifra--gran {
  font-size: 1.3rem;
  font-weight: 700;
  width: 7.5rem;
}
.info {
  display: inline-block;
  margin-left: 0.25rem;
  color: var(--color-text-muted);
  cursor: help;
  font-weight: 400;
}
.info:focus-visible {
  outline: 3px solid var(--color-focus);
  border-radius: 50%;
}
/* Capçalera fixa mentre es baixa per les candidatures: dades de l'acta · comprovació · botons. */
.capcalera-acta {
  position: sticky;
  top: 0;
  z-index: 5;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  gap: 0.9rem;
  align-items: stretch;
  background: var(--color-white);
  padding: 0.5rem 0;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 0.5rem;
}
@media (max-width: 900px) {
  .capcalera-acta {
    grid-template-columns: 1fr;
    position: static;
  }
}
.capcalera-acta .acta {
  margin: 0;
}
.capcalera-acta .xifra-gran {
  min-width: 11rem;
  align-content: center;
  border-radius: 8px;
}
.participacio {
  margin-top: 0.2rem;
  opacity: 0.85;
}
.accions {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  justify-content: center;
  min-width: 13rem;
}
.accions .boto {
  width: 100%;
}
.acta {
  display: grid;
  grid-template-columns: auto auto;
  justify-content: start;
  column-gap: 2rem;
  row-gap: 0.5rem;
  align-items: start;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 0.6rem 0.9rem 0.8rem;
  margin: 0.75rem 0;
}
.acta legend {
  font-weight: 600;
  padding: 0 0.3rem;
}
.acta small {
  display: block;
  max-width: 16rem;
  color: var(--color-text-muted);
  font-size: 0.8rem;
}
.barra {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
  align-items: flex-end;
  margin-top: 0.5rem;
}
.correccio .ample {
  flex: 1 1 18rem;
}
.resum-regidors {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.15rem 0.75rem;
}
.resum-regidors__partit {
  white-space: nowrap;
}
.resum-regidors__partit strong {
  margin-left: 0.2rem;
}
.resum-regidors__color {
  display: inline-block;
  width: 0.65rem;
  height: 0.65rem;
  border-radius: 2px;
  margin-right: 0.3rem;
  box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.2);
}
.resum-regidors__estat {
  color: var(--color-text-muted);
  font-style: italic;
}
</style>
