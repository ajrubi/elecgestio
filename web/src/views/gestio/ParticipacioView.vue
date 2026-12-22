<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Mòdul de participació: obertura de meses i avanços de la convocatòria vigent.
// Rejilla amb una fila per mesa. Cada fila es desa sola (Tab o Enter) amb control de versió.
// Les fletxes mouen per files i columnes (no canvien valors); col·legi, % de cada avanç, participació
// final (total votants de l'escrutini / cens) i si la mesa és escrutada; totals al peu; l'estat de desar va
// al costat de la mesa i els errors en una línia sota la fila.
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import BotoTornar from '../../components/BotoTornar.vue'
import { ETIQUETA_ESTAT } from '../../api/admin'
import {
  participacio,
  type ConvocatoriaGestio,
  type FiltreEstat,
  type MesaParticipacio,
} from '../../api/gestio'
import { ApiError } from '../../api/http'
import Avis from '../../components/Avis.vue'
import { usePlegable } from '../../composables/plegable'
import {
  CAMPS,
  celaVeina,
  filtraMeses,
  pct,
  resumParticipacio,
  totalsFiles,
  validaAvancos,
  type Camp,
} from '../../utils/participacio'

type EstatFila = 'desant' | 'desat' | 'error' | 'conflicte' | null

interface Fila {
  mesa: MesaParticipacio
  oberta: boolean
  valors: Record<Camp, number>
  estat: EstatFila
  errors: Partial<Record<Camp, string>>
  missatge: string
  /** Latest version of the mesa sent by the server after a conflict. */
  servidor: MesaParticipacio | null
  pendent: boolean
}

const conv = ref<ConvocatoriaGestio | null>(null)
const files = ref<Fila[]>([])
const error = ref<string | null>(null)
const carregant = ref(false)
const filtre = ref<FiltreEstat>('totes')
const districte = ref<number | null>(null)
const seccio = ref<number | null>(null)
const taula = ref<HTMLTableElement | null>(null)

const FILTRES: { id: FiltreEstat; nom: string }[] = [
  { id: 'tancades', nom: 'Meses tancades' },
  { id: 'obertes', nom: 'Meses obertes' },
  { id: 'totes', nom: 'Totes les meses' },
]

const numAvancos = computed(() => conv.value?.num_avances ?? 3)
const potEscriure = computed(() => !!conv.value?.entrada_participacio)
/** With 2 advances there is no Avanç 3 column (it is still saved as avanç 2). */
const columnes = computed(() => CAMPS.slice(0, numAvancos.value))
const meses = computed(() => files.value.map((f) => f.mesa))
const resumObert = usePlegable('participacio-resum')
const resum = computed(() => resumParticipacio(meses.value, numAvancos.value))
const districtes = computed(() => [...new Set(meses.value.map((m) => m.distrito))].sort((a, b) => a - b))
const seccions = computed(() =>
  districte.value === null
    ? []
    : [...new Set(meses.value.filter((m) => m.distrito === districte.value).map((m) => m.seccion))].sort(
        (a, b) => a - b,
      ),
)
const visibles = computed(() => {
  const ids = new Set(filtraMeses(meses.value, filtre.value, districte.value, seccio.value).map((m) => m.id))
  return files.value.filter((f) => ids.has(f.mesa.id))
})

const totals = computed(() =>
  totalsFiles(
    visibles.value.map((f) => ({
      censo: f.mesa.censo,
      oberta: f.oberta,
      valors: f.valors,
      total_votantes: f.mesa.total_votantes ?? null,
      escrutada: !!f.mesa.escrutada,
    })),
  ),
)
/** Columns of the grid, for the message line under a row: 6 fixed, advances with their %, final and scrutinised. */
const numColumnes = computed(() => 6 + 2 * columnes.value.length + 2)

const codi = (m: MesaParticipacio) => `${m.distrito}-${m.seccion}-${m.letra}`
const nomFiltre = (f: FiltreEstat) => FILTRES.find((x) => x.id === f)?.nom ?? ''
const etiquetaEstat = (c: ConvocatoriaGestio) => ETIQUETA_ESTAT[c.estado_participacio]
const hora = (i: number) => conv.value?.hores_avancos[i] ?? null
const automatic = (c: Camp) => numAvancos.value === 2 && c === 'avanc3'

function filaDe(m: MesaParticipacio): Fila {
  return reactive({
    mesa: m,
    oberta: m.abierta,
    valors: { avanc1: m.avance1, avanc2: m.avance2, avanc3: m.avance3 },
    estat: null,
    errors: {},
    missatge: '',
    servidor: null,
    pendent: false,
  }) as Fila
}

function aplica(f: Fila, m: MesaParticipacio) {
  f.mesa = m
  f.oberta = m.abierta
  f.valors = { avanc1: m.avance1, avanc2: m.avance2, avanc3: m.avance3 }
  f.servidor = null
}

async function carrega() {
  carregant.value = true
  error.value = null
  try {
    const r = await participacio.llista('totes')
    conv.value = r.convocatoria
    files.value = r.meses.map(filaDe)
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'No s’ha pogut contactar amb el servei.'
  } finally {
    carregant.value = false
  }
}

function canviat(f: Fila): boolean {
  const m = f.mesa
  return (
    f.oberta !== m.abierta ||
    f.valors.avanc1 !== m.avance1 ||
    f.valors.avanc2 !== m.avance2 ||
    (numAvancos.value === 3 && f.valors.avanc3 !== m.avance3)
  )
}

async function desa(f: Fila) {
  if (!potEscriure.value || f.estat === 'conflicte') return
  if (f.estat === 'desant') {
    f.pendent = true // the latest values are sent when the current save ends
    return
  }
  if (numAvancos.value === 2) f.valors.avanc3 = f.valors.avanc2
  f.errors = validaAvancos(f.mesa.censo, numAvancos.value, f.valors)
  if (Object.keys(f.errors).length) {
    f.estat = 'error'
    f.missatge = 'La fila no s’ha desat.'
    return
  }
  if (!canviat(f)) {
    if (f.estat === 'error') f.estat = null
    return
  }
  f.estat = 'desant'
  f.missatge = ''
  const enviat = { oberta: f.oberta, ...f.valors }
  try {
    const m = await participacio.desa(f.mesa.id, {
      version: f.mesa.version,
      oberta: enviat.oberta,
      avanc1: enviat.avanc1,
      avanc2: enviat.avanc2,
      avanc3: numAvancos.value === 3 ? enviat.avanc3 : null,
    })
    // Keep anything typed in the row while it was being saved (it is sent afterwards).
    const valors = { ...f.valors }
    const oberta = f.oberta
    const tocada =
      oberta !== enviat.oberta || CAMPS.some((c) => valors[c] !== enviat[c])
    aplica(f, m)
    f.estat = 'desat'
    if (tocada) {
      f.valors = valors
      f.oberta = oberta
    }
  } catch (e) {
    f.pendent = false
    if (e instanceof ApiError) {
      const info = e.info as { codi?: string; camps?: Partial<Record<Camp, string>>; mesa?: MesaParticipacio }
      if (info.codi === 'VERSIO_OBSOLETA') {
        f.estat = 'conflicte'
        f.servidor = info.mesa ?? null
        f.missatge = e.message
      } else if (info.codi === 'MODUL_NO_OBERT') {
        f.estat = 'error'
        f.missatge = e.message
        await carregaConvocatoria()
      } else {
        f.estat = 'error'
        f.errors = info.camps ?? {}
        f.missatge = e.message
      }
    } else {
      f.estat = 'error'
      f.missatge = 'No s’ha pogut contactar amb el servei.'
    }
    return
  }
  if (f.pendent) {
    f.pendent = false
    await desa(f)
  }
}

async function carregaConvocatoria() {
  try {
    conv.value = await participacio.convocatoria()
  } catch {
    /* the list keeps the last known state */
  }
}

async function recarregaFila(f: Fila) {
  try {
    aplica(f, f.servidor ?? (await participacio.mesa(f.mesa.id)))
    f.estat = null
    f.errors = {}
    f.missatge = ''
  } catch (e) {
    f.missatge = e instanceof ApiError ? e.message : 'No s’ha pogut recarregar la mesa.'
  }
}

/** Enter: save the row and go to the same column of the next row (as Tab does to the next cell). */
async function enter(ev: KeyboardEvent, f: Fila, columna: string) {
  ev.preventDefault()
  const camps = [...(taula.value?.querySelectorAll<HTMLInputElement>(`[data-columna="${columna}"]`) ?? [])]
  const actual = ev.target as HTMLInputElement
  const seguent = camps[camps.indexOf(actual) + 1]
  void desa(f)
  await nextTick()
  seguent?.focus()
  seguent?.select?.()
}

/** Arrow keys move between rows and columns and never change a value (as in the escrutini). */
function navega(ev: KeyboardEvent) {
  const tecla = ev.key
  if (tecla !== 'ArrowUp' && tecla !== 'ArrowDown' && tecla !== 'ArrowLeft' && tecla !== 'ArrowRight') return
  const actual = ev.target as HTMLElement
  if (!actual.matches?.('[data-columna]')) return
  ev.preventDefault()
  const files = [...(taula.value?.querySelectorAll<HTMLElement>('tbody tr.fila') ?? [])].map((tr) => [
    ...tr.querySelectorAll<HTMLElement>('[data-columna]:not(:disabled)'),
  ])
  const fila = files.findIndex((cel) => cel.includes(actual))
  if (fila < 0) return
  const nova = celaVeina(files, fila, files[fila]!.indexOf(actual), tecla, (e) => e.getAttribute('data-columna'))
  if (!nova) return
  nova.focus()
  if (nova instanceof HTMLInputElement && nova.type !== 'checkbox') nova.select()
}

function triaDistricte(v: string) {
  districte.value = v === '' ? null : Number(v)
  seccio.value = null
}

function valorEnter(f: Fila, c: Camp, ev: Event) {
  const v = (ev.target as HTMLInputElement).value
  f.valors[c] = v === '' ? 0 : Number(v)
}

onMounted(carrega)
</script>

<template>
  <section aria-labelledby="titol-participacio">
    <BotoTornar to="/gestio" text="Gestió" />
    <h1 id="titol-participacio" class="titol-pagina">Participació: obertura i avanços</h1>

    <Avis v-if="error">{{ error }}</Avis>
    <p v-if="carregant && !conv">Carregant…</p>

    <template v-if="conv">
      <p class="capcalera">
        <strong>{{ conv.codigo }} · {{ conv.nombre }}</strong>
        <span class="insignia" :class="`insignia--${conv.estado_participacio}`">
          Participació: {{ etiquetaEstat(conv) }}
        </span>
        <button type="button" class="boto boto--petit" :disabled="carregant" @click="carrega">Actualitza</button>
      </p>
      <Avis v-if="conv.dades_de_prova" tipus="avis">DADES DE PROVA: el mòdul de participació està en proves.</Avis>
      <Avis v-if="!conv.entrada_participacio" tipus="avis">
        El mòdul de participació està en {{ etiquetaEstat(conv) }}: només es pot consultar.
      </Avis>

      <details class="plegable" :open="resumObert" @toggle="resumObert = ($event.target as HTMLDetailsElement).open">
        <summary>
          <span class="plegable__titol">Estat de la participació</span>
          <span class="plegable__resum">
            <template v-for="a in resum.avancos" :key="a.avanc">Avanç {{ a.avanc }}: {{ a.meses_informades }}/{{ resum.meses }} · </template>
            obertes {{ resum.obertes }}/{{ resum.meses }}
          </span>
        </summary>
      <ul class="comptadors" aria-label="Meses informades de cada avanç">
        <li v-for="a in resum.avancos" :key="a.avanc" class="comptador card">
          <span class="comptador__nom">Avanç {{ a.avanc }}<template v-if="hora(a.avanc - 1)"> · {{ hora(a.avanc - 1) }}</template></span>
          <span class="comptador__xifra">{{ a.meses_informades }} / {{ resum.meses }}</span>
          <progress :value="a.meses_informades" :max="resum.meses || 1" :aria-label="`Avanç ${a.avanc}: meses informades`" />
          <small>{{ pct(a.meses_informades, resum.meses) }} de les meses · participació {{ pct(a.votants, a.cens_informades) }}</small>
        </li>
        <li class="comptador card">
          <span class="comptador__nom">Meses obertes</span>
          <span class="comptador__xifra">{{ resum.obertes }} / {{ resum.meses }}</span>
          <progress :value="resum.obertes" :max="resum.meses || 1" aria-label="Meses obertes" />
          <small>{{ pct(resum.obertes, resum.meses) }}</small>
        </li>
      </ul>
      </details>

      <div class="filtres">
        <div class="segmentat" role="group" aria-label="Filtre per estat de la mesa">
          <button v-for="b in FILTRES" :key="b.id" type="button" :aria-pressed="filtre === b.id" @click="filtre = b.id">
            {{ b.nom }}
          </button>
        </div>
        <div class="camp">
          <label for="f-districte">Districte</label>
          <select id="f-districte" :value="districte ?? ''" @change="triaDistricte(($event.target as HTMLSelectElement).value)">
            <option value="">Tots</option>
            <option v-for="d in districtes" :key="d" :value="d">{{ d }}</option>
          </select>
        </div>
        <div class="camp">
          <label for="f-seccio">Secció</label>
          <select id="f-seccio" v-model="seccio" :disabled="districte === null">
            <option :value="null">Totes</option>
            <option v-for="s in seccions" :key="s" :value="s">{{ s }}</option>
          </select>
        </div>
        <span class="insignia insignia--vigent filtre-actiu">{{ nomFiltre(filtre) }}</span>
      </div>

      <div class="taula-contenidor">
        <table ref="taula" class="taula rejilla">
          <caption>{{ visibles.length }} meses · Tab o Enter desen la fila · les fletxes mouen per la taula</caption>
          <thead>
            <tr>
              <th scope="col" class="num">Districte</th>
              <th scope="col" class="num">Secció</th>
              <th scope="col">Mesa</th>
              <th scope="col">Col·legi</th>
              <th scope="col" class="num">Cens</th>
              <th scope="col">Oberta</th>
              <template v-for="(c, i) in columnes" :key="c">
                <th scope="col" class="num">
                  Avanç {{ i + 1 }}<template v-if="hora(i)"><br /><small>{{ hora(i) }}</small></template>
                </th>
                <th v-if="!automatic(c)" scope="col" class="num pct" :title="`Avanç ${i + 1} / cens`">% {{ i + 1 }}</th>
              </template>
              <th scope="col" class="num pct" title="Total votants de l’escrutini / cens">Particip.<br /><small>final</small></th>
              <th scope="col">Escrutada</th>
            </tr>
          </thead>
          <tbody @keydown="navega">
            <template v-for="f in visibles" :key="f.mesa.id">
            <tr class="fila" :class="{ 'fila--error': f.estat === 'error' || f.estat === 'conflicte' }">
              <td class="num">{{ f.mesa.distrito }}</td>
              <td class="num">{{ f.mesa.seccion }}</td>
              <th scope="row">
                {{ f.mesa.letra }}
                <span class="marca-fila" aria-live="polite">
                  <span v-if="f.estat === 'desant'" class="marca-fila__desant" title="Desant…">Desant…</span>
                  <span v-else-if="f.estat === 'desat'" class="marca-fila__ok" title="Desada">✓<span class="sr-only"> Desada</span></span>
                </span>
              </th>
              <td class="colegi" :title="f.mesa.colegio ?? ''">{{ f.mesa.colegio ?? '—' }}</td>
              <td class="num">{{ f.mesa.censo.toLocaleString('ca') }}</td>
              <td>
                <input v-model="f.oberta" type="checkbox" data-columna="oberta" :disabled="!potEscriure || f.estat === 'conflicte'"
                  :aria-label="`Mesa ${codi(f.mesa)} oberta`" @change="desa(f)" @keydown.enter="enter($event, f, 'oberta')" />
              </td>
              <template v-for="(c, i) in columnes" :key="c">
              <td class="num">
                <span v-if="automatic(c)" class="automatic" :title="`L'avanç 3 és igual a l'avanç 2`">
                  {{ f.valors.avanc2 }} <small>= avanç 2</small>
                </span>
                <template v-else>
                  <input :value="f.valors[c]" type="number" inputmode="numeric" min="0" :max="f.mesa.censo" class="xifra"
                    :class="{ 'xifra--error': f.errors[c] }" :data-columna="c" :disabled="!potEscriure || f.estat === 'conflicte'"
                    :aria-label="`Avanç ${i + 1} de la mesa ${codi(f.mesa)}`" :aria-invalid="!!f.errors[c]"
                    :aria-describedby="f.errors[c] ? `errors-${f.mesa.id}` : undefined" :title="f.errors[c] ?? ''"
                    @input="valorEnter(f, c, $event)" @change="desa(f)" @keydown.enter="enter($event, f, c)" />
                </template>
              </td>
              <td v-if="!automatic(c)" class="num pct">{{ f.valors[c] > 0 ? pct(f.valors[c], f.mesa.censo) : '—' }}</td>
              </template>
              <td class="num pct" :title="f.mesa.total_votantes != null ? `${f.mesa.total_votantes} votants` : 'Sense total votants'">
                {{ f.mesa.total_votantes != null ? pct(f.mesa.total_votantes, f.mesa.censo) : '—' }}
              </td>
              <td>
                <span v-if="f.mesa.escrutada" class="escrutada">✓ Sí</span>
                <span v-else class="no-escrutada">No</span>
              </td>
            </tr>
            <tr v-if="f.estat === 'error' || f.estat === 'conflicte'" class="fila-missatge">
              <td :colspan="numColumnes" aria-live="polite">
                <span class="ko">Mesa {{ codi(f.mesa) }}: {{ f.missatge }}</span>
                <button v-if="f.estat === 'conflicte'" type="button" class="boto boto--petit" @click="recarregaFila(f)">Recarrega</button>
                <ul v-if="f.estat === 'error' && Object.keys(f.errors).length" :id="`errors-${f.mesa.id}`" class="errors-fila" role="alert">
                  <li v-for="(msg, camp) in f.errors" :key="camp">{{ msg }}</li>
                </ul>
              </td>
            </tr>
            </template>
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" colspan="4">Total · {{ totals.meses }} meses</th>
              <td class="num">{{ totals.censo.toLocaleString('ca') }}</td>
              <td>{{ totals.obertes }} / {{ totals.meses }}</td>
              <template v-for="(c, i) in columnes" :key="c">
                <td class="num">{{ totals[c].votants.toLocaleString('ca') }}</td>
                <td v-if="!automatic(c)" class="num pct" :title="`Avanç ${i + 1} / cens de les meses informades`">
                  {{ pct(totals[c].votants, totals[c].cens_informades) }}
                </td>
              </template>
              <td class="num pct" :title="`${totals.votants.toLocaleString('ca')} votants / cens de les meses amb total votants`">
                {{ pct(totals.votants, totals.cens_votants) }}
              </td>
              <td>{{ totals.escrutades }} / {{ totals.meses }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </template>
  </section>
</template>

<style scoped>
.capcalera {
  display: flex;
  gap: 0.6rem;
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
  accent-color: var(--color-red);
}
.botons {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}
.filtre-actiu {
  align-self: center;
}
.rejilla input.xifra {
  width: 5.5rem;
  text-align: right;
  font: inherit;
  padding: 0.2rem 0.35rem;
  border: 1px solid var(--color-border);
  border-radius: 6px;
}
.rejilla input.xifra:focus {
  outline: 3px solid var(--color-focus);
  outline-offset: 1px;
}
.rejilla input.xifra--error {
  border-color: var(--color-red);
  background: var(--color-red-light);
}
.errors-fila {
  margin: 0.2rem 0 0;
  padding-left: 1rem;
  color: var(--color-red-dark);
  font-size: 0.85rem;
}
.automatic {
  white-space: nowrap;
}
.automatic small {
  color: var(--color-text-muted);
}
.fila--error td {
  background: var(--color-red-light);
}
.colegi {
  max-width: 14rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pct {
  color: var(--color-text-muted);
  white-space: nowrap;
}
.marca-fila__ok {
  color: var(--color-ok-dark);
  font-weight: 700;
  margin-left: 0.3rem;
}
.marca-fila__desant {
  color: var(--color-text-muted);
  font-size: 0.8rem;
  font-weight: 400;
  margin-left: 0.3rem;
}
.escrutada {
  color: var(--color-ok-dark);
  font-weight: 600;
  white-space: nowrap;
}
.no-escrutada {
  color: var(--color-text-muted);
}
/* Línia de missatge sota una fila amb error o conflicte (abans columna «Estat»). */
.fila-missatge td {
  background: var(--color-red-light);
  white-space: normal;
}
.fila-missatge .ko {
  color: var(--color-red-dark);
  font-weight: 600;
  margin-right: 0.5rem;
}
.rejilla tfoot th,
.rejilla tfoot td {
  border-top: 2px solid var(--color-text-muted);
  background: var(--color-bg);
  font-weight: 700;
}
.rejilla tfoot .pct {
  color: var(--color-text);
}
</style>
