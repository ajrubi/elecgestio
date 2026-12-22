<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import BotoTornar from '../../components/BotoTornar.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import {
  convocatories,
  estatDe,
  ETIQUETA_ESTAT,
  ETIQUETA_MODUL,
  MODULS,
  type Convocatoria,
  type ConvocatoriaNova,
  type Tipus,
} from '../../api/admin'
import Avis from '../../components/Avis.vue'
import ConvocatoriaForm from '../../components/admin/ConvocatoriaForm.vue'
import { useAccio } from '../../composables/accio'
import { coincideix } from '../../utils/text'

// Llista de convocatòries amb cercador, filtres, ordenació i paginació. L'estat de la llista va a la
// URL (?q=&tipus=&any=&estat=&ordre=&sentit=&pag=&mida=) perquè es conservi en tornar enrere.
const router = useRouter()
const route = useRoute()
const aPaperera = typeof route.query.paperera === 'string' ? route.query.paperera : null
const llista = ref<Convocatoria[]>([])
const tipus = ref<Tipus[]>([])
const creant = ref(false)
const { enCurs, error, executa } = useAccio()

type Col = 'codi' | 'nom' | 'tipus' | 'data'
type FiltreEstat = '' | 'vigent' | 'oberta' | 'proves' | 'preparacio' | 'tancada'
const COLUMNES: { id: Col; nom: string }[] = [
  { id: 'codi', nom: 'Codi' },
  { id: 'nom', nom: 'Nom' },
  { id: 'tipus', nom: 'Tipus' },
  { id: 'data', nom: 'Data' },
]
const ESTATS: { id: FiltreEstat; nom: string }[] = [
  { id: '', nom: 'Tots' },
  { id: 'vigent', nom: 'Vigent' },
  { id: 'oberta', nom: 'Algun mòdul obert' },
  { id: 'proves', nom: 'Algun mòdul en proves' },
  { id: 'preparacio', nom: 'En preparació' },
  { id: 'tancada', nom: 'Tancades' },
]
const MIDES = [10, 20, 50, 100]

const q = (k: string) => (typeof route.query[k] === 'string' ? (route.query[k] as string) : '')
const cerca = ref(q('q'))
const filtreTipus = ref(q('tipus'))
const filtreAny = ref(q('any'))
const filtreEstat = ref<FiltreEstat>((q('estat') as FiltreEstat) || '')
const ordre = ref<Col>((['codi', 'nom', 'tipus', 'data'].includes(q('ordre')) ? q('ordre') : 'data') as Col)
const sentit = ref<'asc' | 'desc'>(q('sentit') === 'asc' ? 'asc' : 'desc')
const pagina = ref(Math.max(1, Number(q('pag')) || 1))
const mida = ref(MIDES.includes(Number(q('mida'))) ? Number(q('mida')) : 20)

const nomTipus = (id: number) => tipus.value.find((t) => t.id === id)?.nombre ?? ''
const any = (c: Convocatoria) => c.fecha.slice(0, 4)
const anys = computed(() => [...new Set(llista.value.map(any))].sort().reverse())

function compleixEstat(c: Convocatoria, f: FiltreEstat) {
  const e = MODULS.map((m) => estatDe(c, m))
  if (f === 'vigent') return c.vigente
  if (f === 'oberta') return e.includes('OBERTA')
  if (f === 'proves') return e.includes('PROVES')
  if (f === 'preparacio') return e.every((x) => x === 'PREPARACIO')
  if (f === 'tancada') return e.every((x) => x === 'TANCADA')
  return true
}

const filtrades = computed(() =>
  llista.value.filter(
    (c) =>
      (!cerca.value.trim() || coincideix(`${c.codigo} ${c.nombre} ${nomTipus(c.tipo_id)}`, cerca.value)) &&
      (!filtreTipus.value || String(c.tipo_id) === filtreTipus.value) &&
      (!filtreAny.value || any(c) === filtreAny.value) &&
      compleixEstat(c, filtreEstat.value),
  ),
)
const CLAUS: Record<Col, (c: Convocatoria) => string> = {
  codi: (c) => c.codigo,
  nom: (c) => c.nombre,
  tipus: (c) => nomTipus(c.tipo_id),
  data: (c) => c.fecha,
}
const ordenades = computed(() => {
  const clau = CLAUS[ordre.value]
  const signe = sentit.value === 'asc' ? 1 : -1
  return [...filtrades.value].sort(
    (a, b) => clau(a).localeCompare(clau(b), 'ca', { numeric: true }) * signe || b.fecha.localeCompare(a.fecha),
  )
})
const pagines = computed(() => Math.max(1, Math.ceil(ordenades.value.length / mida.value)))
const visibles = computed(() => ordenades.value.slice((pagina.value - 1) * mida.value, pagina.value * mida.value))
const desde = computed(() => (ordenades.value.length ? (pagina.value - 1) * mida.value + 1 : 0))
const fins = computed(() => Math.min(pagina.value * mida.value, ordenades.value.length))
const hiHaFiltres = computed(() => !!(cerca.value || filtreTipus.value || filtreAny.value || filtreEstat.value))

function ordena(col: Col) {
  if (ordre.value === col) sentit.value = sentit.value === 'asc' ? 'desc' : 'asc'
  else {
    ordre.value = col
    sentit.value = col === 'data' ? 'desc' : 'asc'
  }
}
const ariaSort = (col: Col) => (ordre.value === col ? (sentit.value === 'asc' ? 'ascending' : 'descending') : 'none')

function netejaFiltres() {
  cerca.value = ''
  filtreTipus.value = ''
  filtreAny.value = ''
  filtreEstat.value = ''
}

// a new search or filter goes back to page 1; a page past the end goes to the last one
watch([cerca, filtreTipus, filtreAny, filtreEstat, mida], () => (pagina.value = 1))
watch(pagines, (n) => {
  if (pagina.value > n) pagina.value = n
})
watch([cerca, filtreTipus, filtreAny, filtreEstat, ordre, sentit, pagina, mida], () => {
  const query: Record<string, string> = {}
  if (cerca.value) query.q = cerca.value
  if (filtreTipus.value) query.tipus = filtreTipus.value
  if (filtreAny.value) query.any = filtreAny.value
  if (filtreEstat.value) query.estat = filtreEstat.value
  if (ordre.value !== 'data' || sentit.value !== 'desc') {
    query.ordre = ordre.value
    query.sentit = sentit.value
  }
  if (pagina.value > 1) query.pag = String(pagina.value)
  if (mida.value !== 20) query.mida = String(mida.value)
  void router.replace({ query })
})

async function carrega() {
  const [r, t] = await Promise.all([executa(() => convocatories.llista()), executa(() => convocatories.tipus())])
  if (r) llista.value = r
  if (t) tipus.value = t
}

async function crea(dades: ConvocatoriaNova) {
  const r = await executa((flags) =>
    convocatories.crea({ ...dades, confirmar_data_passada: !!flags.confirmar_data_passada }),
  )
  if (r) await router.push(`/admin/convocatories/${r.id}`)
}

onMounted(carrega)
</script>

<template>
  <section aria-labelledby="titol-convs">
    <BotoTornar to="/admin" text="Administració" />
    <h1 id="titol-convs" class="titol-pagina">Convocatòries</h1>
    <Avis v-if="aPaperera" tipus="ok">
      {{ aPaperera }} és a la paperera. La pots recuperar o esborrar definitivament des de la
      <RouterLink to="/admin/paperera">paperera</RouterLink>.
    </Avis>
    <Avis v-if="error">{{ error }}</Avis>

    <div class="barra">
      <button type="button" class="boto boto--principal" :aria-expanded="creant" @click="creant = !creant">
        Nova convocatòria
      </button>
      <RouterLink class="boto" to="/admin/paperera">Paperera</RouterLink>
    </div>
    <div v-if="creant" class="card">
      <h2 class="subtitol">Pas 1 · Alta de la convocatòria</h2>
      <ConvocatoriaForm :en-curs="enCurs" @desa="crea" />
    </div>

    <form class="filtres" role="search" aria-label="Cerca i filtres de convocatòries" @submit.prevent>
      <div class="camp cerca">
        <label for="cv-cerca">Cerca</label>
        <input id="cv-cerca" v-model="cerca" type="search" placeholder="Codi o nom (p. ex. «C2023», «municipals»)" />
      </div>
      <div class="camp">
        <label for="cv-tipus">Tipus</label>
        <select id="cv-tipus" v-model="filtreTipus">
          <option value="">Tots</option>
          <option v-for="t in tipus" :key="t.id" :value="String(t.id)">{{ t.nombre }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="cv-any">Any</label>
        <select id="cv-any" v-model="filtreAny">
          <option value="">Tots</option>
          <option v-for="a in anys" :key="a" :value="a">{{ a }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="cv-estat">Estat</label>
        <select id="cv-estat" v-model="filtreEstat">
          <option v-for="e in ESTATS" :key="e.id" :value="e.id">{{ e.nom }}</option>
        </select>
      </div>
      <button v-if="hiHaFiltres" type="button" class="boto boto--petit" @click="netejaFiltres">Treu els filtres</button>
    </form>

    <div class="taula-contenidor">
      <table class="taula">
        <caption>
          {{ ordenades.length }} convocatòries<template v-if="hiHaFiltres"> de {{ llista.length }}</template>
        </caption>
        <thead>
          <tr>
            <th v-for="c in COLUMNES" :key="c.id" scope="col" :aria-sort="ariaSort(c.id)">
              <button type="button" class="ordena" @click="ordena(c.id)">
                {{ c.nom }}
                <span class="fletxa" aria-hidden="true">{{ ordre === c.id ? (sentit === 'asc' ? '▲' : '▼') : '↕' }}</span>
              </button>
            </th>
            <th scope="col">Estat</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in visibles" :key="c.id">
            <th scope="row"><RouterLink :to="`/admin/convocatories/${c.id}`">{{ c.codigo }}</RouterLink></th>
            <td>{{ c.nombre }}</td>
            <td>{{ nomTipus(c.tipo_id) }}</td>
            <td>{{ new Date(c.fecha).toLocaleDateString('ca') }}</td>
            <td>
              <span v-for="m in MODULS" :key="m" class="insignia" :class="`insignia--${estatDe(c, m)}`"
                :title="ETIQUETA_MODUL[m]">{{ ETIQUETA_MODUL[m].slice(0, 4) }}. {{ ETIQUETA_ESTAT[estatDe(c, m)] }}</span>
              <span v-if="c.vigente" class="insignia insignia--vigent">Vigent</span>
            </td>
          </tr>
          <tr v-if="!visibles.length && !enCurs">
            <td colspan="5" class="buit">Cap convocatòria compleix la cerca o els filtres.</td>
          </tr>
        </tbody>
      </table>
    </div>

    <nav v-if="ordenades.length" class="barra paginacio" aria-label="Paginació">
      <button type="button" class="boto boto--petit" :disabled="pagina <= 1" @click="pagina = 1">« Primera</button>
      <button type="button" class="boto boto--petit" :disabled="pagina <= 1" @click="pagina--">Anterior</button>
      <span aria-live="polite">{{ desde }}–{{ fins }} de {{ ordenades.length }} · pàgina {{ pagina }} de {{ pagines }}</span>
      <button type="button" class="boto boto--petit" :disabled="pagina >= pagines" @click="pagina++">Següent</button>
      <button type="button" class="boto boto--petit" :disabled="pagina >= pagines" @click="pagina = pagines">Última »</button>
      <span class="espai" />
      <label for="cv-mida">Per pàgina</label>
      <select id="cv-mida" v-model.number="mida">
        <option v-for="n in MIDES" :key="n" :value="n">{{ n }}</option>
      </select>
    </nav>
  </section>
</template>

<style scoped>
.cerca {
  flex: 1 1 18rem;
}
.cerca input {
  width: 100%;
}
.buit {
  text-align: center;
  color: var(--color-text-muted);
}
.paginacio {
  align-items: center;
  margin-top: 0.6rem;
}
.espai {
  flex: 1;
}
</style>
