<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Administració · Partits equivalents. Una mateixa força política es pot presentar amb sigles
// diferents a cada convocatòria (JUNTS el 2023, JxCAT el 2026, JUNTSCAT…). Aquí es relacionen perquè
// «Vots a partits» les compari com un sol partit. Es pot treure una candidatura del grup o desfer-lo.
import { computed, onMounted, ref, watch } from 'vue'
import { equivalents, type GrupEquivalent, type OpcioEquivalent, type Parelles } from '../../api/admin'
import Avis from '../../components/Avis.vue'
import BotoTornar from '../../components/BotoTornar.vue'
import { confirma, useAccio } from '../../composables/accio'

const { enCurs, error, executa } = useAccio()
const grups = ref<GrupEquivalent[]>([])
const parelles = ref<Parelles | null>(null)
const convocatoria = ref<number | null>(null)
const referencia = ref<number | null>(null)
const missatge = ref('')

async function carregaGrups() {
  grups.value = (await executa(() => equivalents.grups())) ?? grups.value
}
async function carregaParelles() {
  const r = await executa(() => equivalents.parelles(convocatoria.value, referencia.value))
  if (r) {
    parelles.value = r
    convocatoria.value = r.convocatoria.id
    referencia.value = r.referencia?.id ?? null
  }
  triaNova.value = null
  triaAbsent.value = null
}
onMounted(async () => {
  await Promise.all([carregaGrups(), carregaParelles()])
})
function canviaConvocatoria() {
  referencia.value = null // the previous one of its type
  void carregaParelles()
}

const etiqueta = (o: OpcioEquivalent) => `${o.siglas}${o.anys.length ? ` (${o.anys.join(', ')})` : ''}`

async function relaciona(ids: number[]) {
  const g = await executa(() => equivalents.relaciona(ids))
  if (!g) return
  missatge.value = `Relacionats: ${g.opcions.map((o) => o.siglas).join(' = ')}. «Vots a partits» ja els compara.`
  await Promise.all([carregaGrups(), carregaParelles()])
  if (cerca.value) await busca()
  seleccio.value = []
}

// ------------------------------------------------------------------ des de la comparativa
const triaNova = ref<number | null>(null)
const triaAbsent = ref<number | null>(null)
const nova = computed(() => parelles.value?.noves.find((o) => o.id === triaNova.value) ?? null)
const absent = computed(() => parelles.value?.absents.find((o) => o.id === triaAbsent.value) ?? null)

// ------------------------------------------------------------------ cerca al catàleg
const cerca = ref('')
const resultats = ref<OpcioEquivalent[]>([])
const seleccio = ref<OpcioEquivalent[]>([])
let espera: number | undefined
watch(cerca, () => {
  window.clearTimeout(espera)
  espera = window.setTimeout(() => void busca(), 250)
})
async function busca() {
  if (cerca.value.trim().length < 2) {
    resultats.value = []
    return
  }
  resultats.value = (await executa(() => equivalents.cerca(cerca.value.trim()))) ?? []
}
const triada = (o: OpcioEquivalent) => seleccio.value.some((x) => x.id === o.id)
function commuta(o: OpcioEquivalent) {
  seleccio.value = triada(o) ? seleccio.value.filter((x) => x.id !== o.id) : [...seleccio.value, o]
}
const grupDe = (o: OpcioEquivalent) => grups.value.find((g) => g.grup_id === o.grup_id)

// ------------------------------------------------------------------ grups
async function treu(g: GrupEquivalent, o: OpcioEquivalent) {
  const r = await executa(() => equivalents.treu(o.id))
  if (r === null && error.value) return
  missatge.value =
    g.opcions.length <= 2
      ? `S’ha desfet el grup ${g.opcions.map((x) => x.siglas).join(' = ')}.`
      : `${o.siglas} ja no està relacionada amb ${g.opcions.filter((x) => x.id !== o.id).map((x) => x.siglas).join(', ')}.`
  await Promise.all([carregaGrups(), carregaParelles()])
}
async function desfes(g: GrupEquivalent) {
  const ok = await confirma({
    titol: 'Desfer el grup',
    missatge: `Les candidatures ${g.opcions.map((x) => x.siglas).join(', ')} deixaran de comparar-se com un sol partit.`,
    detall: ['No es canvia cap resultat; es pot tornar a relacionar quan calgui.'],
    boto: 'Desfés el grup',
    perill: true,
  })
  if (!ok) return
  const fet = await executa(async () => {
    await equivalents.desfes(g.grup_id)
    return true
  })
  if (!fet) return
  missatge.value = `S’ha desfet el grup ${g.opcions.map((x) => x.siglas).join(' = ')}.`
  await Promise.all([carregaGrups(), carregaParelles()])
}
</script>

<template>
  <section aria-labelledby="titol-equivalents">
    <BotoTornar to="/admin" text="Administració" />
    <h1 id="titol-equivalents" class="titol-pagina">Partits equivalents</h1>
    <p class="intro">
      Una mateixa força política es pot presentar amb sigles diferents a cada convocatòria (per exemple, JUNTS el 2023 i
      JxCAT el 2026). Relaciona-les aquí perquè <strong>Dades convocatòria · Vots a partits</strong> les compari com un sol
      partit. Un grup pot tenir tantes sigles com calgui. Treure’n una o desfer el grup no canvia cap resultat.
    </p>

    <Avis v-if="error">{{ error }}</Avis>
    <p v-if="missatge" class="exit" role="status">{{ missatge }}</p>

    <!-- 1. Des de la comparativa -->
    <section class="card bloc" aria-labelledby="titol-parelles">
      <h2 id="titol-parelles" class="subtitol">Candidatures sense parella</h2>
      <form class="filtres" @submit.prevent>
        <div class="camp">
          <label for="eq-conv">Convocatòria</label>
          <select id="eq-conv" v-model="convocatoria" @change="canviaConvocatoria">
            <option v-for="c in parelles?.convocatories ?? []" :key="c.id" :value="c.id">{{ c.nombre }}</option>
          </select>
        </div>
        <div class="camp">
          <label for="eq-ref">Comparada amb</label>
          <select id="eq-ref" v-model="referencia" :disabled="!parelles?.referencies.length" @change="carregaParelles">
            <option v-if="!parelles?.referencies.length" :value="null">No n’hi ha cap altra del mateix tipus</option>
            <option v-for="c in parelles?.referencies ?? []" :key="c.id" :value="c.id">{{ c.nombre }}</option>
          </select>
        </div>
      </form>

      <template v-if="parelles && parelles.referencia">
        <div v-if="parelles.suggeriments.length" class="suggeriments">
          <h3 class="subtitol-petit">Suggeriments</h3>
          <ul>
            <li v-for="s in parelles.suggeriments" :key="`${s.nova.id}-${s.absent.id}`" class="suggeriment">
              <span class="parella">
                <span class="xip"><i class="punt" :style="{ background: s.nova.color }"></i><strong>{{ s.nova.siglas }}</strong> <small>{{ s.nova.nombre }}</small></span>
                <span aria-hidden="true" class="igual">=</span>
                <span class="xip"><i class="punt" :style="{ background: s.absent.color }"></i><strong>{{ s.absent.siglas }}</strong> <small>{{ s.absent.nombre }}</small></span>
              </span>
              <button type="button" class="boto boto--principal boto--petit" :disabled="enCurs"
                @click="relaciona([s.nova.id, s.absent.id])">
                Relaciona <span class="sr-only">{{ s.nova.siglas }} i {{ s.absent.siglas }}</span>
              </button>
            </li>
          </ul>
        </div>

        <p v-if="!parelles.noves.length && !parelles.absents.length" class="buit">
          Totes les candidatures de {{ parelles.convocatoria.nombre }} tenen parella a {{ parelles.referencia.nombre }}.
        </p>
        <div v-else class="columnes">
          <fieldset class="llista-opcions">
            <legend>Noves a {{ parelles.convocatoria.nombre }} <span class="compte">{{ parelles.noves.length }}</span></legend>
            <label v-for="o in parelles.noves" :key="o.id" class="opcio" :class="{ 'opcio--triada': triaNova === o.id }">
              <input v-model="triaNova" type="radio" name="nova" :value="o.id" />
              <i class="punt" :style="{ background: o.color }"></i>
              <strong>{{ o.siglas }}</strong> <small>{{ o.nombre }}</small>
              <span v-if="o.grup_id" class="etiqueta">ja en un grup</span>
            </label>
            <p v-if="!parelles.noves.length" class="buit">Cap.</p>
          </fieldset>
          <fieldset class="llista-opcions">
            <legend>No es presenten des de {{ parelles.referencia.nombre }} <span class="compte">{{ parelles.absents.length }}</span></legend>
            <label v-for="o in parelles.absents" :key="o.id" class="opcio" :class="{ 'opcio--triada': triaAbsent === o.id }">
              <input v-model="triaAbsent" type="radio" name="absent" :value="o.id" />
              <i class="punt" :style="{ background: o.color }"></i>
              <strong>{{ o.siglas }}</strong> <small>{{ o.nombre }}</small>
              <span v-if="o.grup_id" class="etiqueta">ja en un grup</span>
            </label>
            <p v-if="!parelles.absents.length" class="buit">Cap.</p>
          </fieldset>
        </div>
        <p class="accions">
          <button type="button" class="boto boto--principal" :disabled="!nova || !absent || enCurs"
            @click="relaciona([nova!.id, absent!.id])">
            <template v-if="nova && absent">Relaciona {{ nova.siglas }} = {{ absent.siglas }}</template>
            <template v-else>Tria una candidatura de cada llista</template>
          </button>
        </p>
      </template>
      <p v-else-if="parelles" class="buit">Aquesta convocatòria no té cap altra del mateix tipus per comparar.</p>
    </section>

    <!-- 2. Cerca al catàleg -->
    <section class="card bloc" aria-labelledby="titol-cerca">
      <h2 id="titol-cerca" class="subtitol">Relaciona des del catàleg</h2>
      <p class="nota">Per relacionar sigles de qualsevol convocatòria (també més de dues alhora).</p>
      <label class="cerca">
        <span class="sr-only">Cerca per sigles o nom</span>
        <input v-model="cerca" type="search" placeholder="Cerca per sigles o nom (mínim 2 lletres)…" />
      </label>
      <p v-if="seleccio.length" class="seleccio">
        <span v-for="o in seleccio" :key="o.id" class="xip">
          <i class="punt" :style="{ background: o.color }"></i>{{ etiqueta(o) }}
          <button type="button" class="treu" :aria-label="`Treu ${o.siglas} de la selecció`" @click="commuta(o)">×</button>
        </span>
        <button type="button" class="boto boto--principal boto--petit" :disabled="seleccio.length < 2 || enCurs"
          @click="relaciona(seleccio.map((o) => o.id))">
          Relaciona les {{ seleccio.length }} seleccionades
        </button>
      </p>
      <ul v-if="resultats.length" class="resultats">
        <li v-for="o in resultats" :key="o.id">
          <label class="opcio" :class="{ 'opcio--triada': triada(o) }">
            <input type="checkbox" :checked="triada(o)" @change="commuta(o)" />
            <i class="punt" :style="{ background: o.color }"></i>
            <strong>{{ o.siglas }}</strong> <small>{{ o.nombre }}</small>
            <span class="anys">{{ o.anys.length ? o.anys.join(', ') : 'sense convocatòries' }}</span>
            <span v-if="grupDe(o)" class="etiqueta">= {{ grupDe(o)!.opcions.filter((x) => x.id !== o.id).map((x) => x.siglas).join(', ') }}</span>
          </label>
        </li>
      </ul>
      <p v-else-if="cerca.trim().length >= 2 && !enCurs" class="buit">Cap candidatura coincideix amb la cerca.</p>
    </section>

    <!-- 3. Grups -->
    <section class="card bloc" aria-labelledby="titol-grups">
      <h2 id="titol-grups" class="subtitol">Partits relacionats <span class="compte">{{ grups.length }}</span></h2>
      <p v-if="!grups.length" class="buit">Encara no hi ha cap partit relacionat.</p>
      <ul v-else class="grups">
        <li v-for="g in grups" :key="g.grup_id" class="grup">
          <span class="grup__membres">
            <template v-for="(o, i) in g.opcions" :key="o.id">
              <span v-if="i" aria-hidden="true" class="igual">=</span>
              <span class="xip" :title="o.nombre">
                <i class="punt" :style="{ background: o.color }"></i><strong>{{ o.siglas }}</strong>
                <small v-if="o.anys.length">{{ o.anys.join(', ') }}</small>
                <button type="button" class="treu" :disabled="enCurs" :aria-label="`Treu ${o.siglas} del grup`" @click="treu(g, o)">×</button>
              </span>
            </template>
          </span>
          <button type="button" class="boto boto--petit" :disabled="enCurs" @click="desfes(g)">
            Desfés <span class="sr-only">el grup {{ g.opcions.map((o) => o.siglas).join(', ') }}</span>
          </button>
        </li>
      </ul>
    </section>
  </section>
</template>

<style scoped>
.intro {
  max-width: 70ch;
}
.bloc {
  margin-bottom: 1rem;
}
.exit {
  border-left: 4px solid var(--color-ok-dark);
  background: var(--color-ok-light);
  padding: 0.5rem 0.75rem;
  border-radius: 4px;
}
.filtres {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1rem;
  margin-bottom: 0.75rem;
}
.camp {
  display: grid;
  gap: 0.2rem;
}
.camp label {
  font-size: 0.8rem;
  font-weight: 700;
  text-transform: uppercase;
  color: var(--color-text-muted);
}
.camp select {
  min-width: 16rem;
}
.subtitol-petit {
  font-size: 1rem;
  margin: 0.5rem 0;
}
.suggeriments ul,
.resultats,
.grups {
  list-style: none;
  margin: 0;
  padding: 0;
}
.suggeriment,
.grup {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 0;
  border-bottom: 1px solid var(--color-border);
}
.suggeriments {
  margin-bottom: 1rem;
  padding: 0.25rem 0.75rem 0.5rem;
  border-radius: 8px;
  background: color-mix(in srgb, var(--color-ok-light) 60%, var(--color-white));
}
.parella,
.grup__membres {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}
.igual {
  font-weight: 700;
  color: var(--color-text-muted);
}
.xip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.2rem 0.6rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
}
.xip small,
.opcio small,
.anys {
  color: var(--color-text-muted);
}
.punt {
  display: inline-block;
  width: 0.75rem;
  height: 0.75rem;
  border-radius: 50%;
  border: 1px solid rgb(0 0 0 / 0.15);
  flex: none;
}
.treu {
  all: unset;
  cursor: pointer;
  font-weight: 700;
  padding: 0 0.2rem;
  color: var(--color-text-muted);
}
.treu:hover,
.treu:focus-visible {
  color: var(--color-red-dark);
  outline: 2px solid var(--color-focus);
  border-radius: 4px;
}
.columnes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr));
  gap: 1rem;
}
.llista-opcions {
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 0.5rem 0.75rem;
  max-height: 22rem;
  overflow-y: auto;
}
.llista-opcions legend {
  font-weight: 700;
  padding: 0 0.3rem;
}
.compte {
  font-weight: 400;
  color: var(--color-text-muted);
  margin-left: 0.3rem;
}
.opcio {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
  padding: 0.3rem 0.4rem;
  border-radius: 6px;
  cursor: pointer;
}
.opcio:hover {
  background: var(--color-bg);
}
.opcio--triada {
  background: var(--color-red-light);
}
.opcio input {
  accent-color: var(--color-red);
}
.etiqueta {
  font-size: 0.75rem;
  padding: 0 0.45rem;
  border-radius: 999px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  color: var(--color-text-muted);
}
.accions {
  margin: 0.75rem 0 0;
}
.cerca input {
  font: inherit;
  width: min(100%, 28rem);
  padding: 0.4rem 0.8rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
}
.seleccio {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}
.nota,
.buit {
  color: var(--color-text-muted);
}
</style>
