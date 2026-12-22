<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Mesa } from '../../api/admin'
import { useOrdenacio } from '../../composables/ordenacio'

// Meses generades al pas 3: resum per districte i detall ordenable amb el cens i el col·legi.
const props = defineProps<{ meses: Mesa[]; colegis: Record<number, string> }>()

const contenidor = ref<HTMLElement | null>(null)
const nomesSenseColegi = ref(false)
const fmt = (n: number) => n.toLocaleString('ca')
const colegi = (m: Mesa) => (m.colegio_id !== null ? (props.colegis[m.colegio_id] ?? `#${m.colegio_id}`) : null)

const senseColegi = computed(() => props.meses.filter((m) => m.colegio_id === null).length)
const censTotal = computed(() => props.meses.reduce((s, m) => s + m.censo, 0))

const perDistricte = computed(() => {
  const out = new Map<number, { districte: number; meses: number; cens: number; senseColegi: number }>()
  for (const m of props.meses) {
    const d = out.get(m.distrito) ?? { districte: m.distrito, meses: 0, cens: 0, senseColegi: 0 }
    d.meses += 1
    d.cens += m.censo
    d.senseColegi += m.colegio_id === null ? 1 : 0
    out.set(m.distrito, d)
  }
  return [...out.values()].sort((a, b) => a.districte - b.districte)
})
const pct = (n: number) => (censTotal.value ? `${((n / censTotal.value) * 100).toLocaleString('ca', { maximumFractionDigits: 1 })} %` : '—')

const visibles = computed(() => (nomesSenseColegi.value ? props.meses.filter((m) => m.colegio_id === null) : props.meses))
const ordreNatural = (a: Mesa, b: Mesa) => a.distrito - b.distrito || a.seccion - b.seccion || a.letra.localeCompare(b.letra)
type Col = 'districte' | 'seccio' | 'mesa' | 'colegi' | 'cens'
const { ordenades, ordena, ariaSort, columna, sentit } = useOrdenacio<Mesa, Col>(
  visibles,
  {
    districte: (m) => m.distrito,
    seccio: (m) => m.seccion,
    mesa: (m) => m.letra,
    colegi: (m) => colegi(m),
    cens: (m) => m.censo,
  },
  'districte',
  ordreNatural,
)
const COLUMNES: { id: Col; nom: string; num?: boolean }[] = [
  { id: 'districte', nom: 'Districte', num: true },
  { id: 'seccio', nom: 'Secció', num: true },
  { id: 'mesa', nom: 'Mesa' },
  { id: 'colegi', nom: 'Col·legi' },
  { id: 'cens', nom: 'Cens', num: true },
]

/** Takes the focus to the table (after generating the mesas). */
function enfoca() {
  contenidor.value?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
  contenidor.value?.focus({ preventScroll: true })
}
defineExpose({ enfoca })
</script>

<template>
  <section ref="contenidor" class="meses-generades" tabindex="-1" aria-labelledby="mg-titol">
    <h3 id="mg-titol">Meses generades</h3>

    <dl class="resum">
      <div><dt>Meses</dt><dd>{{ fmt(meses.length) }}</dd></div>
      <div><dt>Cens</dt><dd>{{ fmt(censTotal) }}</dd></div>
      <div><dt>Districtes</dt><dd>{{ perDistricte.length }}</dd></div>
      <div :class="{ 'resum--avis': senseColegi }"><dt>Sense col·legi</dt><dd>{{ fmt(senseColegi) }}</dd></div>
    </dl>

    <div class="taula-contenidor">
      <table class="taula taula--compacta">
        <caption>Per districte</caption>
        <thead>
          <tr>
            <th scope="col">Districte</th>
            <th scope="col" class="num">Meses</th>
            <th scope="col" class="num">Cens</th>
            <th scope="col" class="num">% del cens</th>
            <th scope="col" class="num">Sense col·legi</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in perDistricte" :key="d.districte">
            <th scope="row">{{ d.districte }}</th>
            <td class="num">{{ fmt(d.meses) }}</td>
            <td class="num">{{ fmt(d.cens) }}</td>
            <td class="num">{{ pct(d.cens) }}</td>
            <td class="num" :class="{ avis: d.senseColegi }">{{ fmt(d.senseColegi) }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Total</th>
            <td class="num">{{ fmt(meses.length) }}</td>
            <td class="num">{{ fmt(censTotal) }}</td>
            <td class="num">100 %</td>
            <td class="num">{{ fmt(senseColegi) }}</td>
          </tr>
        </tfoot>
      </table>
    </div>

    <div v-if="senseColegi" class="filtres">
      <div class="camp camp--check">
        <input id="mg-sense-colegi" v-model="nomesSenseColegi" type="checkbox" />
        <label for="mg-sense-colegi">Només les meses sense col·legi</label>
      </div>
    </div>

    <div class="taula-contenidor taula-contenidor--alta">
      <table class="taula taula--compacta">
        <caption>
          {{ fmt(ordenades.length) }} meses · ordenades per {{ COLUMNES.find((c) => c.id === columna)!.nom.toLowerCase() }}
          ({{ sentit === 'asc' ? 'ascendent' : 'descendent' }})
        </caption>
        <thead>
          <tr>
            <th v-for="c in COLUMNES" :key="c.id" scope="col" :class="{ num: c.num }" :aria-sort="ariaSort(c.id)">
              <button type="button" class="ordena" @click="ordena(c.id)">
                {{ c.nom }}
                <span class="fletxa" aria-hidden="true">{{ columna === c.id ? (sentit === 'asc' ? '▲' : '▼') : '↕' }}</span>
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="m in ordenades" :key="m.id">
            <td class="num">{{ m.distrito }}</td>
            <td class="num">{{ m.seccion }}</td>
            <th scope="row">{{ m.letra }}</th>
            <td :class="{ avis: m.colegio_id === null }">{{ colegi(m) ?? 'Sense col·legi' }}</td>
            <td class="num">{{ fmt(m.censo) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.meses-generades {
  margin-top: 1rem;
  border-radius: 8px;
}
.meses-generades:focus {
  outline: 3px solid var(--color-focus);
  outline-offset: 4px;
}
h3 {
  margin: 0 0 0.25rem;
  font-size: 1.05rem;
}
.resum--avis dd {
  color: var(--color-pending-dark);
}
.taula tbody th,
.taula tfoot th {
  background: transparent;
}
.taula--compacta th,
.taula--compacta td {
  padding: 0.3rem 0.5rem;
}
.taula tfoot th,
.taula tfoot td {
  font-weight: 700;
  border-top: 2px solid var(--color-border);
}
.taula-contenidor--alta {
  max-height: 28rem;
  overflow-y: auto;
  border: 1px solid var(--color-border);
  border-radius: 8px;
}
.taula-contenidor--alta thead th {
  position: sticky;
  top: 0;
  z-index: 1;
}
.taula-contenidor--alta caption {
  padding-left: 0.5rem;
}
td.avis {
  color: var(--color-pending-dark);
  font-weight: 600;
}
.ordena {
  all: unset;
  cursor: pointer;
  display: inline-flex;
  gap: 0.3rem;
  align-items: center;
  font-weight: 600;
}
.ordena:focus-visible {
  outline: 3px solid var(--color-focus);
  outline-offset: 2px;
}
th.num .ordena {
  justify-content: flex-end;
  width: 100%;
}
.fletxa {
  font-size: 0.75rem;
  color: var(--color-text-muted);
}
th[aria-sort='ascending'] .fletxa,
th[aria-sort='descending'] .fletxa {
  color: var(--color-red-dark);
}
</style>
