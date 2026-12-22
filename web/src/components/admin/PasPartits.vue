<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { convocatories, opcions, type Opcio, type ResultatPartits } from '../../api/admin'
import { useAccio } from '../../composables/accio'
import { contrastBaix, normalitzaColor } from '../../utils/colors'
import { claveCerca, coincideix } from '../../utils/text'
import Avis from '../Avis.vue'
import AltaPartitDialeg from './AltaPartitDialeg.vue'

const props = defineProps<{ convocatoriaId: number; bloquejat?: boolean }>()
const emit = defineEmits<{ desat: [] }>()

interface Fila {
  opcion_id: number
  siglas: string
  nombre: string
  color_cataleg: string
  color: string // '' = el del catàleg
}

const cataleg = ref<Opcio[]>([])
const files = ref<Fila[]>([])
const cerca = ref('')
const obert = ref(false)
const actiu = ref(0)
const campCerca = ref<HTMLInputElement | null>(null)
const MAX_RESULTATS = 50
const alta = ref<InstanceType<typeof AltaPartitDialeg> | null>(null)
const resultat = ref<ResultatPartits | null>(null)
const { enCurs, error, executa } = useAccio()

const disponibles = computed(() =>
  cataleg.value.filter((o) => o.activa && !files.value.some((f) => f.opcion_id === o.id)),
)
/** Search by sigles or name, without case nor accents; exact sigles first, then alphabetical. */
const resultats = computed(() => {
  const q = cerca.value.trim()
  const llista = q ? disponibles.value.filter((o) => coincideix(`${o.siglas} ${o.nombre}`, q)) : disponibles.value
  const exacta = (o: Opcio) => (claveCerca(o.siglas) === claveCerca(q) ? 0 : claveCerca(o.siglas).startsWith(claveCerca(q)) ? 1 : 2)
  return [...llista].sort((a, b) => exacta(a) - exacta(b) || a.siglas.localeCompare(b.siglas, 'ca'))
})
const visibles = computed(() => resultats.value.slice(0, MAX_RESULTATS))
watch(cerca, () => {
  actiu.value = 0
  obert.value = true
})
const colorEfectiu = (f: Fila) => normalitzaColor(f.color) ?? f.color_cataleg
const colorsRepetits = computed(() => {
  const vistos = new Map<string, number>()
  files.value.forEach((f) => vistos.set(colorEfectiu(f), (vistos.get(colorEfectiu(f)) ?? 0) + 1))
  return new Set([...vistos].filter(([, n]) => n > 1).map(([c]) => c))
})

async function carrega() {
  const [c, p] = await Promise.all([executa(() => opcions.llista()), executa(() => convocatories.partits(props.convocatoriaId))])
  if (c) cataleg.value = c
  if (p)
    files.value = p.map((x) => ({
      opcion_id: x.opcion_id,
      siglas: x.siglas,
      nombre: x.nombre,
      color_cataleg: x.color_cataleg,
      color: x.color ?? '',
    }))
}

function afegeix(o: Opcio | undefined) {
  if (!o || props.bloquejat) return
  files.value.push({ opcion_id: o.id, siglas: o.siglas, nombre: o.nombre, color_cataleg: o.color, color: '' })
  cerca.value = ''
  actiu.value = 0
  obert.value = false
  void nextTick(() => campCerca.value?.focus()) // ready for the next party of the acta
}

/** New party from the dialog: into the catalogue and at the end of this convocatòria's list. */
function creat(o: Opcio) {
  cataleg.value = [...cataleg.value, o]
  afegeix(o)
}

function obreAlta() {
  obert.value = false
  void alta.value?.obre(cerca.value)
}

function tecla(ev: KeyboardEvent) {
  const n = visibles.value.length
  if (ev.key === 'ArrowDown') {
    ev.preventDefault()
    obert.value = true
    actiu.value = n ? (actiu.value + 1) % n : 0
  } else if (ev.key === 'ArrowUp') {
    ev.preventDefault()
    actiu.value = n ? (actiu.value - 1 + n) % n : 0
  } else if (ev.key === 'Enter') {
    ev.preventDefault()
    if (obert.value) afegeix(visibles.value[actiu.value])
  } else if (ev.key === 'Escape') {
    obert.value = false
  }
}

function tanca() {
  // after a click on an option (mousedown keeps the focus), close the list when leaving the field
  setTimeout(() => (obert.value = false), 150)
}

function mou(i: number, delta: number) {
  const j = i + delta
  if (j < 0 || j >= files.value.length) return
  const copia = [...files.value]
  ;[copia[i], copia[j]] = [copia[j], copia[i]]
  files.value = copia
}

function posaOrdre(i: number, valor: number) {
  const desti = Math.min(Math.max(1, valor), files.value.length) - 1
  if (Number.isNaN(desti) || desti === i) return
  const copia = [...files.value]
  const [f] = copia.splice(i, 1)
  copia.splice(desti, 0, f)
  files.value = copia
}

function treu(i: number) {
  files.value = files.value.filter((_, k) => k !== i)
}

async function desa() {
  const invalid = files.value.find((f) => f.color && !normalitzaColor(f.color))
  if (invalid) {
    error.value = `El color de ${invalid.siglas} no és vàlid.`
    return
  }
  const r = await executa(() =>
    convocatories.desaPartits(
      props.convocatoriaId,
      files.value.map((f, i) => ({ opcion_id: f.opcion_id, orden: i + 1, color: f.color ? normalitzaColor(f.color) : null })),
    ),
  )
  if (r) {
    resultat.value = r
    emit('desat')
  }
}

onMounted(carrega)
</script>

<template>
  <div>
    <p class="ajuda">
      L’ordre és l’<strong>ENTEL</strong>: el mateix ordre que a l’acta d’escrutini, que és com sortiran els partits a la
      pantalla d’entrada de vots. Si falta una formació,
      <button type="button" class="enllac" aria-haspopup="dialog" :disabled="bloquejat" @click="obreAlta">
        dona-la d’alta al catàleg</button> sense sortir d’aquesta pantalla.
    </p>
    <Avis v-if="error">{{ error }}</Avis>
    <div class="cercador">
      <label for="pp-cerca">Afegir formació</label>
      <input
        id="pp-cerca"
        ref="campCerca"
        v-model="cerca"
        type="search"
        role="combobox"
        autocomplete="off"
        placeholder="Escriu sigles o nom (p. ex. «psc», «esquerra republicana»)"
        :disabled="bloquejat"
        :aria-expanded="obert"
        aria-controls="pp-resultats"
        aria-autocomplete="list"
        :aria-activedescendant="obert && visibles.length ? `pp-op-${visibles[actiu]?.id}` : undefined"
        aria-describedby="pp-cerca-ajuda"
        @focus="obert = true"
        @blur="tanca"
        @keydown="tecla"
      />
      <small id="pp-cerca-ajuda">
        {{ resultats.length }} de {{ disponibles.length }} formacions actives disponibles. ↑ ↓ per triar, Enter per afegir.
      </small>
      <ul v-show="obert && !bloquejat" id="pp-resultats" role="listbox" class="resultats" aria-label="Formacions trobades">
        <li
          v-for="(o, i) in visibles"
          :id="`pp-op-${o.id}`"
          :key="o.id"
          role="option"
          :aria-selected="i === actiu"
          :class="{ actiu: i === actiu }"
          @mousedown.prevent="afegeix(o)"
          @mousemove="actiu = i"
        >
          <span class="mostra-color" :style="{ background: o.color }" aria-hidden="true" />
          <strong>{{ o.siglas }}</strong> <span class="nom">{{ o.nombre }}</span>
        </li>
        <li v-if="!visibles.length" class="buit" role="presentation">
          Cap formació coincideix.
          <button type="button" class="enllac" aria-haspopup="dialog" @mousedown.prevent="obreAlta">
            Dona-la d’alta al catàleg</button>.
        </li>
        <li v-else-if="resultats.length > visibles.length" class="buit" role="presentation">
          … i {{ resultats.length - visibles.length }} més: afina la cerca.
        </li>
      </ul>
    </div>
    <div class="taula-contenidor">
      <table class="taula">
        <caption>{{ files.length }} partits a la convocatòria</caption>
        <thead>
          <tr>
            <th scope="col" class="num">ENTEL</th>
            <th scope="col">Sigles</th>
            <th scope="col">Nom</th>
            <th scope="col">Color en aquesta convocatòria</th>
            <th scope="col">Ordre</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(f, i) in files" :key="f.opcion_id">
            <td class="num">
              <input class="ordre" type="number" :value="i + 1" min="1" :max="files.length" :disabled="bloquejat"
                :aria-label="`Ordre de ${f.siglas}`"
                @change="posaOrdre(i, Number(($event.target as HTMLInputElement).value))" />
            </td>
            <th scope="row">
              <span class="mostra-color" :style="{ background: colorEfectiu(f) }" />{{ f.siglas }}
            </th>
            <td>{{ f.nombre }}</td>
            <td>
              <input v-model="f.color" class="color" maxlength="7" :placeholder="f.color_cataleg" :disabled="bloquejat"
                :aria-label="`Color de ${f.siglas} (buit = el del catàleg)`" />
              <span v-if="colorsRepetits.has(colorEfectiu(f))" class="avis-petit">Color repetit</span>
              <span v-if="contrastBaix(colorEfectiu(f))" class="avis-petit">Poc contrast</span>
            </td>
            <td>
              <button type="button" class="boto boto--petit" :disabled="i === 0 || bloquejat" :aria-label="`Puja ${f.siglas}`"
                @click="mou(i, -1)">↑</button>
              <button type="button" class="boto boto--petit" :disabled="i === files.length - 1 || bloquejat"
                :aria-label="`Baixa ${f.siglas}`" @click="mou(i, 1)">↓</button>
              <button type="button" class="boto boto--petit" :disabled="bloquejat" @click="treu(i)">Treu</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="barra">
      <button type="button" class="boto boto--principal" :disabled="enCurs || bloquejat || !files.length" @click="desa">
        Desa la llista de partits
      </button>
    </div>
    <AltaPartitDialeg ref="alta" @creat="creat" />
    <Avis v-if="resultat" tipus="ok">
      Llista desada: {{ resultat.partits }} partits.
      <template v-if="resultat.vots"> Opcions de vot per mesa: {{ resultat.vots.registres }} / {{ resultat.vots.esperats }}.</template>
    </Avis>
  </div>
</template>

<style scoped>
.enllac {
  background: none;
  border: none;
  padding: 0;
  font: inherit;
  color: var(--color-red-dark);
  text-decoration: underline;
  cursor: pointer;
}
.enllac:disabled {
  color: var(--color-text-muted);
  cursor: default;
}
.cercador {
  position: relative;
  max-width: 44rem;
  margin: 0.6rem 0 1rem;
}
.cercador label {
  display: block;
  font-weight: 600;
  margin-bottom: 0.25rem;
}
.cercador input {
  width: 100%;
  font: inherit;
  padding: 0.45rem 0.6rem;
  border: 1px solid var(--color-border);
  border-radius: 8px;
}
.cercador input:focus {
  outline: 3px solid var(--color-focus);
  outline-offset: 1px;
}
.cercador small {
  display: block;
  color: var(--color-text-muted);
  font-size: 0.85rem;
  margin-top: 0.2rem;
}
.resultats {
  position: absolute;
  z-index: 10;
  left: 0;
  right: 0;
  top: 4.6rem;
  max-height: 20rem;
  overflow-y: auto;
  list-style: none;
  margin: 0;
  padding: 0.25rem 0;
  background: var(--color-white);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.12);
}
.resultats li {
  padding: 0.35rem 0.7rem;
  cursor: pointer;
}
.resultats li.actiu {
  background: var(--color-red-light);
}
.resultats li.buit {
  cursor: default;
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.resultats .nom {
  color: var(--color-text-muted);
}
.ordre {
  width: 4rem;
  font: inherit;
  padding: 0.2rem 0.3rem;
}
.color {
  width: 6.5rem;
  font: inherit;
  padding: 0.2rem 0.4rem;
}
.avis-petit {
  margin-left: 0.4rem;
  font-size: 0.8rem;
  color: var(--color-pending-dark);
  font-weight: 600;
}
</style>
