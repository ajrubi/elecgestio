<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Informació pública · Participació. Es fa servir abans de l'escrutini.
// Convocatòria destacada: la vigent si té dades publicades; si no, la més recent. Mostra els avanços i la
// participació final del municipi i per districte, i la compara amb les altres convocatòries del mateix
// tipus com el portal eleccions: participació i abstenció per convocatòria i mapa de calor dels avanços.
// Totes les taules s'ordenen per columna (per defecte, de la més recent a la més antiga), la taula
// de participació i abstenció també és un mapa de calor i es pot triar quines convocatòries es comparen.
// Descàrrega CSV i PDF de tot el que es veu (amb la selecció i l'ordre de cada taula).
import { computed, ref, watch } from 'vue'
import {
  fmtNum,
  fmtPct,
  publica,
  type AmbitAvancos,
  type Avancos,
  type Comparativa,
  type FilaComparativa,
} from '../../api/public'
import Avis from '../../components/Avis.vue'
import CapPublica from '../../components/public/CapPublica.vue'
import BotonsDescarrega from '../../components/public/BotonsDescarrega.vue'
import SelectorConvocatories from '../../components/public/SelectorConvocatories.vue'
import type { Cela, DocumentExport } from '../../utils/exportacio'
import { useActualitzacio } from '../../composables/actualitzacio'
import { useOrdenacio } from '../../composables/ordenacio'
import { calorAbstencio, calorParticipacio, rang } from '../../utils/calor'
import EnConstruccio from './EnConstruccio.vue'

interface Dades {
  avancos: Avancos
  comparativa: Comparativa
}

async function carrega(): Promise<Dades> {
  const c = await publica.actual()
  const [avancos, comparativa] = await Promise.all([publica.avancos(c.id), publica.comparativa(c.id)])
  return { avancos, comparativa }
}
const { dades, error, senseConvocatoria, carregant, actualitza } = useActualitzacio(carrega)

const conv = computed(() => dades.value?.avancos.convocatoria ?? null)
const total = computed(() => dades.value?.avancos.total ?? null)
const destacada = computed(() => dades.value?.comparativa.convocatories.find((c) => c.destacada) ?? null)
const tipus = computed(() => dades.value?.comparativa.tipus ?? conv.value?.tipus ?? '')
const columnes = computed(() => (conv.value?.hores_avancos ?? []).map((h, i) => ({ nom: `Avanç ${i + 1}`, hora: h })))
const pctAvanc = (a: AmbitAvancos, i: number) => fmtPct(a.avancos?.[i]?.pct ?? null)
const pctDe = (a: AmbitAvancos, i: number) => a.avancos?.[i]?.pct ?? null

// ------------------------------------------------------------------ per districte (ordenable)
type ClauDistricte = 'districte' | 'a0' | 'a1' | 'a2' | 'final'
const districtes = computed(() => dades.value?.avancos.districtes ?? [])
type FilaDistricte = AmbitAvancos & { districte: number }
const ordDistr = useOrdenacio<FilaDistricte, ClauDistricte>(
  districtes,
  {
    districte: (d) => d.districte,
    a0: (d) => pctDe(d, 0),
    a1: (d) => pctDe(d, 1),
    a2: (d) => pctDe(d, 2),
    final: (d) => d.final?.participacio ?? null,
  },
  'districte',
)

// ------------------------------------------------------------------ comparativa
const convocatories = computed(() => dades.value?.comparativa.convocatories ?? [])
/** Ids of the convocatòries being compared. New ones come in selected; the current one, always. */
const seleccio = ref<number[]>([])
const conegudes = new Set<number>()
watch(
  convocatories,
  (cs) => {
    const noves = cs.filter((c) => !conegudes.has(c.id)).map((c) => c.id)
    noves.forEach((id) => conegudes.add(id))
    if (noves.length) seleccio.value = [...new Set([...seleccio.value, ...noves])]
  },
  { immediate: true },
)
const comparades = computed(() => convocatories.value.filter((c) => c.destacada || seleccio.value.includes(c.id)))
/** Bars: in time order, left to right. */
const perBarres = computed(() => [...comparades.value].sort((a, b) => a.fecha.localeCompare(b.fecha)))

type ClauParticipacio = 'any' | 'nombre' | 'cens' | 'participacio' | 'abstencio'
const perData = (a: FilaComparativa, b: FilaComparativa) => b.fecha.localeCompare(a.fecha)
// per defecte, de la més recent a la més antiga
const ordPart = useOrdenacio<FilaComparativa, ClauParticipacio>(
  comparades,
  {
    any: (c) => c.fecha,
    nombre: (c) => c.nombre,
    cens: (c) => c.cens,
    participacio: (c) => c.participacio,
    abstencio: (c) => c.abstencio,
  },
  'any',
  perData,
  'desc',
)

const columnesMapa = computed(() => {
  const n = dades.value?.comparativa.max_avancos ?? 2
  return [...Array.from({ length: n }, (_, i) => `Avanç ${i + 1}`), 'Final']
})
function valorMapa(c: FilaComparativa, i: number): number | null {
  const n = columnesMapa.value.length - 1
  if (i === n) return c.participacio
  if (i >= c.num_avances || !c.avancos) return null
  return c.avancos[i]?.pct ?? null
}
type ClauMapa = 'any' | 'nombre' | 'c0' | 'c1' | 'c2' | 'c3'
const ordMapa = useOrdenacio<FilaComparativa, ClauMapa>(
  comparades,
  {
    any: (c) => c.fecha,
    nombre: (c) => c.nombre,
    c0: (c) => valorMapa(c, 0),
    c1: (c) => valorMapa(c, 1),
    c2: (c) => valorMapa(c, 2),
    c3: (c) => valorMapa(c, 3),
  },
  'any',
  perData,
  'desc',
)
const clauMapa = (i: number) => `c${i}` as ClauMapa
// El color de cada taula va del valor més baix al més alt de la mateixa taula, per veure les diferències.
const rangDistr = computed(() =>
  rang(districtes.value.flatMap((d) => [...columnes.value.map((_, i) => pctDe(d, i)), d.final?.participacio ?? null])),
)
const rangPart = computed(() => rang(comparades.value.map((c) => c.participacio)))
const rangAbst = computed(() => rang(comparades.value.map((c) => c.abstencio)))
const rangMapa = computed(() => rang(comparades.value.flatMap((c) => columnesMapa.value.map((_, i) => valorMapa(c, i)))))
const estilDistr = (v: number | null) => calorParticipacio(v, rangDistr.value)
const estilCela = (v: number | null) => calorParticipacio(v, rangMapa.value)
/** Arrow of a sortable header. */
const fletxa = (aria: string) => (aria === 'ascending' ? '▲' : aria === 'descending' ? '▼' : '↕')
function etiquetaBarra(c: FilaComparativa) {
  const base = `${c.nombre} (${data(c.fecha)})`
  if (c.participacio === null) return `${base}: sense dades de participació final${c.destacada ? ' (convocatòria actual)' : ''}`
  return `${base}: participació ${fmtPct(c.participacio)}, abstenció ${fmtPct(c.abstencio)}, cens ${fmtNum(c.cens_escrutat)}${c.destacada ? ' (convocatòria actual)' : ''}`
}
const data = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('ca')

// ------------------------------------------------------------------ descàrrega CSV i PDF
function documentParticipacio(): DocumentExport | null {
  const c = conv.value
  const t = total.value
  if (!c || !t) return null
  const f = t.final && t.final.participacio !== null ? t.final : null
  const municipi: Cela[][] = [
    ['Cens', '', destacada.value?.cens ?? t.final?.cens ?? null, null, t.avancos?.[0]?.meses ?? t.final?.meses ?? null, null],
    ...(t.avancos ?? []).map((a, i): Cela[] => [`Avanç ${a.avanc}`, c.hores_avancos[i] ?? '', a.votants, { v: a.pct, t: 'pct' }, a.meses_informades, a.meses]),
    ...(f
      ? [
          ['Participació final', '', f.total_vots, { v: f.participacio, t: 'pct' }, f.meses_escrutades, f.meses] as Cela[],
          ['Abstenció', '', f.abstencio_vots, { v: f.abstencio, t: 'pct' }, null, null] as Cela[],
          ['Escrutat (% del cens)', '', f.cens_escrutat, { v: f.pct_escrutat_cens, t: 'pct' }, null, null] as Cela[],
        ]
      : [['Participació final', 'Pendent de l’escrutini', null, null, null, null] as Cela[]]),
  ]
  const cols = columnes.value
  const avisos: string[] = []
  if (!t.avancos) avisos.push('Els avanços de participació encara no són públics.')
  if (c.participacio.visible && c.participacio.dades_de_prova) avisos.push('DADES DE PROVA: la participació està en proves.')
  if (c.escrutini.visible && c.escrutini.dades_de_prova) avisos.push('DADES DE PROVA: l’escrutini està en proves.')
  return {
    apartat: 'Participació',
    fitxer: 'participacio',
    convocatoria: c,
    context: [
      ['Àmbit', 'Tot el municipi i per districte'],
      ['Comparada amb', comparades.value.filter((x) => !x.destacada).map((x) => `${x.nombre} (${x.any})`).join(', ') || 'Cap'],
    ],
    avisos,
    actualitzat: c.actualitzat,
    blocs: [
      {
        titol: 'Participació al municipi',
        nota: 'Cada avanç: votants sobre el cens de les meses informades. Final: votants de l’escrutini.',
        columnes: [
          { nom: 'Concepte' },
          { nom: 'Hora' },
          { nom: 'Electors / votants', tipus: 'num' },
          { nom: '%', tipus: 'pct' },
          { nom: 'Meses informades', tipus: 'num' },
          { nom: 'Meses', tipus: 'num' },
        ],
        files: municipi,
      },
      {
        titol: 'Participació per districte',
        columnes: [
          { nom: 'Districte' },
          ...cols.map((x) => ({ nom: x.hora ? `${x.nom} · ${x.hora}` : x.nom, tipus: 'pct' as const })),
          { nom: 'Final', tipus: 'pct' },
        ],
        files: ordDistr.ordenades.value.map((d): Cela[] => [d.districte, ...cols.map((_, i) => pctDe(d, i)), d.final?.participacio ?? null]),
        peu: [['Municipi', ...cols.map((_, i) => pctDe(t, i)), t.final?.participacio ?? null]],
      },
      {
        titol: `Participació i abstenció · ${tipus.value}`,
        nota: 'Evolució per convocatòria (les convocatòries triades a la pantalla).',
        columnes: [
          { nom: 'Any' },
          { nom: 'Convocatòria' },
          { nom: 'Cens', tipus: 'num' },
          { nom: 'Votants', tipus: 'num' },
          { nom: 'Participació', tipus: 'pct' },
          { nom: 'Abstenció', tipus: 'pct' },
          { nom: 'Observacions' },
        ],
        files: ordPart.ordenades.value.map((x): Cela[] => [
          x.any,
          x.nombre,
          x.cens,
          x.votants,
          x.participacio,
          x.abstencio,
          [x.destacada ? 'Actual' : '', x.dades_de_prova ? 'Dades de prova' : ''].filter(Boolean).join(' · '),
        ]),
      },
      {
        titol: `Participació per avanços · ${tipus.value}`,
        nota: 'Participació a l’hora de cada avanç; «Final» és la de l’escrutini.',
        columnes: [{ nom: 'Convocatòria' }, { nom: 'Any' }, ...columnesMapa.value.map((x) => ({ nom: x, tipus: 'pct' as const }))],
        files: ordMapa.ordenades.value.map((x): Cela[] => [
          x.destacada ? `${x.nombre} (actual)` : x.nombre,
          x.any,
          ...columnesMapa.value.map((_, i) => valorMapa(x, i)),
        ]),
      },
    ],
  }
}
</script>

<template>
  <EnConstruccio v-if="senseConvocatoria" />
  <p v-else-if="!dades && carregant">Carregant…</p>
  <Avis v-else-if="!dades && error">{{ error }}</Avis>
  <section v-else-if="dades && conv && total" aria-labelledby="titol-participacio">
    <CapPublica :conv="conv" :carregant="carregant" :error="error" @actualitza="actualitza">
      <template #eines><BotonsDescarrega :document="documentParticipacio" /></template>
    </CapPublica>

    <!-- Convocatòria destacada: municipi -->
    <h2 id="titol-participacio" class="subtitol">Participació al municipi</h2>
    <Avis v-if="!total.avancos" tipus="avis">Els avanços de participació encara no són públics.</Avis>
    <ul class="targetes" aria-label="Participació al municipi">
      <li class="targeta card">
        <span class="targeta__nom">Cens</span>
        <span class="targeta__xifra">{{ fmtNum(destacada?.cens ?? total.final?.cens ?? null) }}</span>
        <small>electors · {{ total.avancos?.[0]?.meses ?? total.final?.meses ?? '—' }} meses</small>
      </li>
      <li v-for="(a, i) in total.avancos ?? []" :key="a.avanc" class="targeta card">
        <span class="targeta__nom">Avanç {{ a.avanc }}<template v-if="conv.hores_avancos[i]"> · {{ conv.hores_avancos[i] }}</template></span>
        <span class="targeta__xifra">{{ fmtPct(a.pct) }}</span>
        <progress :value="a.pct ?? 0" max="100" :aria-label="`Avanç ${a.avanc}: participació`" />
        <small>{{ fmtNum(a.votants) }} votants · {{ a.meses_informades }} / {{ a.meses }} meses informades</small>
      </li>
      <li class="targeta targeta--final card">
        <span class="targeta__nom">Participació final</span>
        <template v-if="total.final && total.final.participacio !== null">
          <span class="targeta__xifra">{{ fmtPct(total.final.participacio) }}</span>
          <progress :value="total.final.participacio" max="100" aria-label="Participació final" />
          <small>
            {{ fmtNum(total.final.total_vots) }} votants · abstenció {{ fmtPct(total.final.abstencio) }} ·
            escrutat {{ fmtPct(total.final.pct_escrutat_cens) }} del cens
          </small>
        </template>
        <template v-else>
          <span class="targeta__xifra targeta__xifra--buida">—</span>
          <small>Pendent de l’escrutini</small>
        </template>
      </li>
    </ul>

    <h2 class="subtitol">Per districte</h2>
    <div class="taula-contenidor card">
      <table class="taula">
        <caption>Participació de cada avanç i final per districte</caption>
        <thead>
          <tr>
            <th scope="col" :aria-sort="ordDistr.ariaSort('districte')">
              <button type="button" class="ordena" @click="ordDistr.ordena('districte')">Districte <span class="fletxa" aria-hidden="true">{{ fletxa(ordDistr.ariaSort('districte')) }}</span></button>
            </th>
            <th v-for="(c, i) in columnes" :key="c.nom" scope="col" class="num" :aria-sort="ordDistr.ariaSort(`a${i}` as ClauDistricte)">
              <button type="button" class="ordena" @click="ordDistr.ordena(`a${i}` as ClauDistricte)">
                {{ c.nom }}<template v-if="c.hora"> · {{ c.hora }}</template> <span class="fletxa" aria-hidden="true">{{ fletxa(ordDistr.ariaSort(`a${i}` as ClauDistricte)) }}</span>
              </button>
            </th>
            <th scope="col" class="num" :aria-sort="ordDistr.ariaSort('final')">
              <button type="button" class="ordena" @click="ordDistr.ordena('final')">Final <span class="fletxa" aria-hidden="true">{{ fletxa(ordDistr.ariaSort('final')) }}</span></button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in ordDistr.ordenades.value" :key="d.districte">
            <th scope="row">{{ d.districte }}</th>
            <td v-for="(c, i) in columnes" :key="c.nom" class="num" :style="estilDistr(pctDe(d, i))">{{ pctAvanc(d, i) }}</td>
            <td class="num" :style="estilDistr(d.final?.participacio ?? null)">{{ fmtPct(d.final?.participacio ?? null) }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Municipi</th>
            <td v-for="(c, i) in columnes" :key="c.nom" class="num">{{ pctAvanc(total, i) }}</td>
            <td class="num">{{ fmtPct(total.final?.participacio ?? null) }}</td>
          </tr>
        </tfoot>
      </table>
    </div>

    <!-- Comparativa amb les convocatòries del mateix tipus (com el portal eleccions) -->
    <h2 class="subtitol">Comparativa amb les eleccions de tipus {{ tipus }}</h2>
    <SelectorConvocatories v-model="seleccio" :convocatories="convocatories" />

    <h2 class="subtitol">Participació i abstenció · {{ tipus }}</h2>
    <p class="nota">Evolució per convocatòria. Destacada, la convocatòria actual.</p>
    <div class="card comparativa">
      <div class="llegenda" aria-hidden="true">
        <span><i class="mostra mostra--participacio"></i>Participació</span>
        <span><i class="mostra mostra--abstencio"></i>Abstenció</span>
        <span><i class="mostra mostra--nd"></i>Sense dades</span>
      </div>
      <div class="barres-scroll">
        <ul class="barres" role="list">
          <li v-for="c in perBarres" :key="c.id" class="barres__grup" :class="{ 'barres__grup--destacada': c.destacada }">
            <span v-if="c.destacada" class="barres__actual">Actual</span>
            <div class="barres__barra" tabindex="0" role="img" :aria-label="etiquetaBarra(c)" :title="etiquetaBarra(c)">
              <template v-if="c.participacio !== null">
                <span class="segment segment--abstencio" :style="{ height: `${c.abstencio}%` }"></span>
                <span class="segment segment--participacio" :style="{ height: `${c.participacio}%` }"></span>
              </template>
              <span v-else class="segment segment--nd" style="height: 100%"></span>
            </div>
            <span class="barres__etiqueta">{{ c.any }}</span>
          </li>
        </ul>
      </div>
    </div>

    <div class="taula-contenidor card">
      <table class="taula comparativa-taula">
        <caption>Participació i abstenció per convocatòria de tipus {{ tipus }}. Fes clic a una capçalera per ordenar.</caption>
        <thead>
          <tr>
            <th v-for="col in [
              { k: 'any', nom: 'Any', num: true },
              { k: 'nombre', nom: 'Convocatòria', num: false },
              { k: 'cens', nom: 'Cens', num: true },
              { k: 'participacio', nom: 'Participació', num: true },
              { k: 'abstencio', nom: 'Abstenció', num: true },
            ] as const" :key="col.k" scope="col" :class="{ num: col.num }" :aria-sort="ordPart.ariaSort(col.k)">
              <button type="button" class="ordena" @click="ordPart.ordena(col.k)">{{ col.nom }} <span class="fletxa" aria-hidden="true">{{ fletxa(ordPart.ariaSort(col.k)) }}</span></button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in ordPart.ordenades.value" :key="c.id" :class="{ destacada: c.destacada }" :aria-current="c.destacada ? 'true' : undefined">
            <td class="num">{{ c.any }}</td>
            <th scope="row">
              {{ c.nombre }}
              <span v-if="c.destacada" class="insignia insignia--vigent">Actual</span>
              <span v-if="c.dades_de_prova" class="insignia">Dades de prova</span>
            </th>
            <td class="num">{{ fmtNum(c.cens) }}</td>
            <td class="num mapa__cela" :style="calorParticipacio(c.participacio, rangPart)">{{ fmtPct(c.participacio) }}</td>
            <td class="num mapa__cela" :style="calorAbstencio(c.abstencio, rangAbst)">{{ fmtPct(c.abstencio) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h2 class="subtitol">Participació per avanços · {{ tipus }}</h2>
    <p class="nota">
      Cada cel·la és la participació (votants sobre el cens de les meses informades) a l’hora de cada avanç;
      «Final» és la participació de l’escrutini. L’abstenció és sempre 100 % menys la participació. El color
      va del valor més baix (més clar) al més alt (més intens) de les convocatòries comparades.
    </p>
    <div class="taula-contenidor card">
      <table class="taula mapa">
        <caption class="sr-only">Participació per avanços i convocatòria de tipus {{ tipus }}</caption>
        <thead>
          <tr>
            <th scope="col" :aria-sort="ordMapa.ariaSort('any')">
              <button type="button" class="ordena" @click="ordMapa.ordena('any')">Convocatòria <span class="fletxa" aria-hidden="true">{{ fletxa(ordMapa.ariaSort('any')) }}</span></button>
            </th>
            <th v-for="(col, i) in columnesMapa" :key="col" scope="col" class="num" :aria-sort="ordMapa.ariaSort(clauMapa(i))">
              <button type="button" class="ordena" @click="ordMapa.ordena(clauMapa(i))">{{ col }} <span class="fletxa" aria-hidden="true">{{ fletxa(ordMapa.ariaSort(clauMapa(i))) }}</span></button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in ordMapa.ordenades.value" :key="c.id" :class="{ destacada: c.destacada }" :aria-current="c.destacada ? 'true' : undefined">
            <th scope="row">
              {{ c.nombre }} <span class="text-suau">({{ c.any }})</span>
              <span v-if="c.destacada" class="insignia insignia--vigent">Actual</span>
            </th>
            <td v-for="(col, i) in columnesMapa" :key="col" class="num mapa__cela" :style="estilCela(valorMapa(c, i))"
              :title="valorMapa(c, i) === null ? `${c.nombre} · ${col}: sense dades` : `${c.nombre} · ${col}: ${fmtPct(valorMapa(c, i))} participació, ${fmtPct(100 - valorMapa(c, i)!)} abstenció`">
              {{ fmtPct(valorMapa(c, i)) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.targetes {
  list-style: none;
  padding: 0;
  margin: 0 0 1rem;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr));
  gap: 0.6rem;
}
.targeta {
  display: grid;
  gap: 0.25rem;
  align-content: start;
}
.targeta__nom {
  font-weight: 600;
}
.targeta__xifra {
  font-size: 1.6rem;
  font-weight: 700;
  color: var(--color-red-dark);
}
.targeta__xifra--buida {
  color: var(--color-text-muted);
}
.targeta progress {
  width: 100%;
  accent-color: var(--color-red);
}
.targeta small {
  color: var(--color-text-muted);
}
.targeta--final {
  border-color: var(--color-red-dark);
}
.nota {
  color: var(--color-text-muted);
  margin: -0.25rem 0 0.75rem;
  font-size: 0.9rem;
}
.comparativa {
  margin-bottom: 1rem;
}
.llegenda {
  display: flex;
  gap: 1rem;
  flex-wrap: wrap;
  font-size: 0.85rem;
  margin-bottom: 0.75rem;
}
.mostra {
  display: inline-block;
  width: 0.8rem;
  height: 0.8rem;
  border-radius: 2px;
  margin-right: 0.35rem;
  vertical-align: -1px;
}
.mostra--participacio,
.segment--participacio {
  background: #da291c;
}
.mostra--abstencio,
.segment--abstencio {
  background: #f0a39d;
}
.mostra--nd,
.segment--nd {
  background: var(--color-nd);
}
.barres-scroll {
  overflow-x: auto;
}
.barres {
  list-style: none;
  margin: 0;
  padding: 1.4rem 0 0;
  display: flex;
  gap: 0.6rem;
  align-items: flex-end;
  min-height: 15rem;
}
.barres__grup {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.35rem;
  min-width: 2.6rem;
}
.barres__barra {
  width: 2.4rem;
  height: 12rem;
  display: flex;
  flex-direction: column;
  border-radius: 3px;
  overflow: hidden;
}
.barres__barra:focus {
  outline: 3px solid var(--color-focus);
  outline-offset: 2px;
}
.barres__etiqueta {
  font-size: 0.8rem;
  color: var(--color-text-muted);
}
.barres__grup--destacada .barres__barra {
  box-shadow: 0 0 0 3px var(--color-white), 0 0 0 5px var(--color-red-dark);
}
.barres__grup--destacada .barres__etiqueta {
  font-weight: 700;
  color: var(--color-red-dark);
}
.barres__actual {
  position: absolute;
  top: -1.4rem;
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--color-red-dark);
  text-transform: uppercase;
}
.taula tr.destacada th,
.taula tr.destacada td {
  font-weight: 700;
  border-top: 2px solid var(--color-red-dark);
  border-bottom: 2px solid var(--color-red-dark);
}
.taula tr.destacada th {
  background: var(--color-red-light);
}
.mapa__cela {
  min-width: 6rem;
  text-align: center;
}
.ordena {
  all: unset;
  cursor: pointer;
  font-weight: 600;
}
.ordena:focus-visible {
  outline: 3px solid var(--color-focus);
  outline-offset: 2px;
}
.fletxa {
  color: var(--color-text-muted);
  font-size: 0.75em;
}
th[aria-sort='ascending'] .fletxa,
th[aria-sort='descending'] .fletxa {
  color: var(--color-red-dark);
}
.text-suau {
  color: var(--color-text-muted);
  font-weight: 400;
}
.taula tfoot th,
.taula tfoot td {
  font-weight: 700;
  border-top: 2px solid var(--color-text-muted);
}
</style>
