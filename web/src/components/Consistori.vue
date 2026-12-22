<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Repartiment de regidors: hemicicle amb un punt per regidor, del color de cada
// candidatura, i la llista amb vots, % i regidors. Es recalcula amb cada mesa escrutada: és provisional fins
// que s'escruta l'última. El fan servir la informació pública (Vots a partits) i la gestió (Escrutini).
// Línia de la majoria absoluta i joc de majories: s'arrosseguen (o es cliquen, o es marquen a la
// taula) els partits a l'esquerra de la línia i es veu si la coalició hi arriba. No canvia cap dada.
import { computed, ref } from 'vue'
import type { Consistori } from '../api/public'
import { angleMajoria, anglePunt, escons, posicioInsercio } from '../utils/hemicicle'

const props = withDefaults(
  defineProps<{
    dades: Consistori
    /** Seats of each option in the reference convocatòria (opcion_id → seats), to show the change. */
    anteriors?: Record<number, number | null> | null
    /** Year or name of the reference, for «2023: 9». */
    referencia?: string | null
    titolId?: string
    /** The majority game (drag parties to make coalitions). */
    joc?: boolean
  }>(),
  { anteriors: null, referencia: null, titolId: 'titol-consistori', joc: true },
)

const num = (v: number) => v.toLocaleString('ca')
const pct = (v: number | null) => (v === null ? '—' : `${v.toLocaleString('ca', { maximumFractionDigits: 2 })} %`)
const quocient = (v: number) => v.toLocaleString('ca', { maximumFractionDigits: 2 })

const ambRegidors = computed(() => props.dades.partits.filter((p) => p.regidors > 0 || p.sorteig))
const senseRegidors = computed(() => props.dades.partits.filter((p) => p.supera_llindar && p.regidors === 0 && !p.sorteig))
const sotaLlindar = computed(() => props.dades.partits.filter((p) => !p.supera_llindar))
const ambMajoria = computed(() => props.dades.partits.find((p) => p.regidors >= props.dades.majoria) ?? null)

// ------------------------------------------------------------------ joc de majories
/** Parties of the coalition, in their order from the left (ids). */
const coalicio = ref<number[]>([])
const ambEscons = computed(() => props.dades.partits.filter((p) => p.regidors > 0))
const perId = computed(() => new Map(ambEscons.value.map((p) => [p.opcion_id, p])))
/** Only parties that still have seats (the data is refreshed during the scrutiny). */
const coalicioActual = computed(() => coalicio.value.filter((id) => perId.value.has(id)))
const enCoalicio = (id: number) => coalicioActual.value.includes(id)
const seientsCoalicio = computed(() => coalicioActual.value.reduce((a, id) => a + perId.value.get(id)!.regidors, 0))
const teMajoria = computed(() => seientsCoalicio.value >= props.dades.majoria)
const ordre = computed(() => [
  ...coalicioActual.value.map((id) => perId.value.get(id)!),
  ...ambEscons.value.filter((p) => !enCoalicio(p.opcion_id)),
])

function commuta(id: number) {
  coalicio.value = enCoalicio(id) ? coalicioActual.value.filter((x) => x !== id) : [...coalicioActual.value, id]
}
function desfes() {
  coalicio.value = []
}

/** One dot per seat, left to right: the coalition, the other parties by seats, then the draw and the empty ones. */
const geometria = computed(() => escons(props.dades.total))
const linia = computed(() => {
  const g = geometria.value
  const a = angleMajoria(g.escons, props.dades.majoria)
  const r0 = Math.max(0, g.rInt - g.radi * 0.5) // starts at the inner row: the centre keeps the figure
  const r1 = g.rExt + g.radi + 4
  return {
    angle: a,
    x1: 200 + r0 * Math.cos(a),
    y1: g.cy - r0 * Math.sin(a),
    x2: 200 + r1 * Math.cos(a),
    y2: g.cy - r1 * Math.sin(a),
  }
})
const punts = computed(() => {
  const colors: { id: number | null; color: string; siglas: string; estat: 'assignat' | 'sorteig' | 'pendent' }[] = []
  for (const p of ordre.value) for (let i = 0; i < p.regidors; i++) colors.push({ id: p.opcion_id, color: p.color, siglas: p.siglas, estat: 'assignat' })
  for (let i = 0; i < (props.dades.sorteig?.regidors ?? 0); i++) colors.push({ id: null, color: '#ffffff', siglas: 'sorteig', estat: 'sorteig' })
  return geometria.value.escons.map((e, i) => ({
    ...e,
    ...(colors[i] ?? { id: null, color: '#ffffff', siglas: '', estat: 'pendent' as const }),
  }))
})

// arrossegar: es mou el partit sencer; deixar-lo a l'esquerra de la línia l'afegeix a la coalició
const svg = ref<SVGSVGElement | null>(null)
const arrossega = ref<{ id: number; x: number; y: number; x0: number; y0: number } | null>(null)
function puntSvg(ev: PointerEvent): { x: number; y: number } | null {
  const ctm = svg.value?.getScreenCTM?.()
  if (!ctm || !svg.value) return null
  const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(ctm.inverse())
  return { x: p.x, y: p.y }
}
function comenca(ev: PointerEvent, id: number | null) {
  if (!props.joc || id === null) return
  const p = puntSvg(ev)
  arrossega.value = { id, x: p?.x ?? 0, y: p?.y ?? 0, x0: p?.x ?? 0, y0: p?.y ?? 0 }
  try {
    svg.value?.setPointerCapture?.(ev.pointerId)
  } catch {
    // ignore (no capture on this pointer)
  }
}
function mou(ev: PointerEvent) {
  const a = arrossega.value
  const p = a && puntSvg(ev)
  if (a && p) Object.assign(a, { x: p.x, y: p.y })
}
const costatEsquerre = computed(() => {
  const a = arrossega.value
  return a ? anglePunt(a.x, a.y, geometria.value.cy) > linia.value.angle : false
})
function deixa() {
  const a = arrossega.value
  arrossega.value = null
  if (!a) return
  if (Math.hypot(a.x - a.x0, a.y - a.y0) < 6) {
    commuta(a.id) // un clic (o un toc) commuta el partit
    return
  }
  const angle = anglePunt(a.x, a.y, geometria.value.cy)
  const resta = coalicioActual.value.filter((x) => x !== a.id)
  if (angle <= linia.value.angle) {
    coalicio.value = resta
    return
  }
  // on cau: després dels seients que queden a l'esquerra del punt
  const abans = geometria.value.escons.filter((e) => e.angle > angle).length
  const blocs = resta.map((id) => ({ id, n: perId.value.get(id)!.regidors }))
  const pos = posicioInsercio(blocs, abans)
  coalicio.value = [...resta.slice(0, pos), a.id, ...resta.slice(pos)]
}
const arrossegat = computed(() => (arrossega.value ? perId.value.get(arrossega.value.id) ?? null : null))

const descripcio = computed(() => {
  const d = props.dades
  if (!d.assignats && !d.sorteig) return `${d.total} regidors: encara no n’hi ha cap d’assignat.`
  const llista = ambRegidors.value.map((p) => `${p.siglas} ${p.regidors}`).join(', ')
  const sorteig = d.sorteig ? `; ${d.sorteig.regidors} per sorteig entre ${d.sorteig.partits.join(' i ')}` : ''
  return `${d.provisional ? 'Repartiment provisional' : 'Repartiment'} de ${d.total} regidors: ${llista}${sorteig}.`
})

function dif(opcio: number, ara: number): { text: string; signe: 'puja' | 'baixa' | 'igual' } | null {
  if (!props.anteriors) return null
  const abans = props.anteriors[opcio]
  if (abans === undefined || abans === null) return null
  const d = ara - abans
  return { text: d > 0 ? `+${d}` : d < 0 ? `−${-d}` : '=', signe: d > 0 ? 'puja' : d < 0 ? 'baixa' : 'igual' }
}
</script>

<template>
  <section class="card consistori" :aria-labelledby="titolId">
    <header class="consistori__cap">
      <h2 :id="titolId" class="consistori__titol">Repartiment de regidors</h2>
      <span v-if="dades.provisional" class="estat estat--provisional">
        Provisional · {{ pct(dades.pct_escrutat) }} escrutat ({{ dades.meses_escrutades }} de {{ dades.meses }} meses)
      </span>
      <span v-else class="estat estat--complet">Escrutini complet</span>
    </header>

    <p v-if="!dades.meses_escrutades" class="nota">
      Encara no hi ha cap mesa escrutada: el repartiment començarà amb la primera.
    </p>

    <div class="consistori__cos">
      <figure class="hemicicle">
        <svg
          ref="svg"
          :viewBox="`0 0 400 ${geometria.alt}`"
          role="img"
          :aria-label="descripcio"
          :class="{ joc, 'amb-coalicio': coalicioActual.length > 0, arrossegant: !!arrossega }"
          @pointermove="mou"
          @pointerup="deixa"
          @pointercancel="arrossega = null"
        >
          <path
            v-if="arrossega && costatEsquerre"
            class="zona-coalicio"
            :d="`M 200 ${geometria.cy} L ${linia.x2} ${linia.y2} A ${geometria.rExt + geometria.radi + 4} ${geometria.rExt + geometria.radi + 4} 0 0 0 ${200 - geometria.rExt - geometria.radi - 4} ${geometria.cy} Z`"
          />
          <circle
            v-for="p in punts"
            :key="p.i"
            :cx="p.x"
            :cy="p.y"
            :r="geometria.radi"
            :fill="p.color"
            :class="[
              `seient seient--${p.estat}`,
              {
                'seient--coalicio': p.id !== null && enCoalicio(p.id),
                'seient--arrossegat': arrossega && p.id === arrossega.id,
              },
            ]"
            @pointerdown.prevent="comenca($event, p.id)"
          >
            <title>{{ p.estat === 'assignat' ? p.siglas : p.estat === 'sorteig' ? 'Per sorteig' : 'Sense assignar' }}</title>
          </circle>
          <line
            class="linia-majoria"
            :class="{ 'linia-majoria--assolida': teMajoria }"
            :x1="linia.x1"
            :y1="linia.y1"
            :x2="linia.x2"
            :y2="linia.y2"
          />
          <text :x="linia.x2" :y="Math.max(11, linia.y2 - 5)" class="linia-majoria__text" text-anchor="middle">
            majoria {{ dades.majoria }}
          </text>
          <circle
            v-if="arrossega && arrossegat"
            :cx="arrossega.x"
            :cy="arrossega.y"
            :r="geometria.radi * 1.15"
            :fill="arrossegat.color"
            class="fantasma"
          />
          <text x="200" :y="geometria.cy - 16" class="hemicicle__xifra" text-anchor="middle">{{
            coalicioActual.length ? seientsCoalicio : dades.total
          }}</text>
          <text x="200" :y="geometria.cy + 4" class="hemicicle__text" text-anchor="middle">{{
            coalicioActual.length ? 'coalició' : 'regidors'
          }}</text>
        </svg>
        <figcaption>
          {{ dades.total }} regidors · majoria absoluta: <strong>{{ dades.majoria }}</strong>
          <template v-if="ambMajoria"> · <strong>{{ ambMajoria.siglas }}</strong> la té</template>
        </figcaption>
        <div v-if="joc && ambEscons.length > 1" class="joc" aria-live="polite">
          <p v-if="!coalicioActual.length" class="joc__ajuda">
            Prova majories: arrossega partits a l’esquerra de la línia, clica’ls o marca’ls a la taula.
          </p>
          <p v-else class="joc__resultat" :class="{ 'joc__resultat--ok': teMajoria }">
            <span>{{ coalicioActual.map((id) => `${perId.get(id)!.siglas} ${perId.get(id)!.regidors}`).join(' + ') }}</span>
            = <strong>{{ seientsCoalicio }}</strong>
            <span class="joc__veredicte">{{
              teMajoria ? '· majoria absoluta' : `· en falten ${dades.majoria - seientsCoalicio}`
            }}</span>
            <button type="button" class="joc__desfes" @click="desfes">Desfés</button>
          </p>
        </div>
      </figure>

      <div class="consistori__llista">
        <table class="taula-regidors">
          <caption class="sr-only">Regidors per candidatura{{ dades.provisional ? ' (provisional)' : '' }}</caption>
          <thead>
            <tr>
              <th v-if="joc" scope="col" class="col-coalicio"><span class="sr-only">Coalició</span></th>
              <th scope="col">Candidatura</th>
              <th scope="col" class="num col-vots">Vots</th>
              <th scope="col" class="num">% vàlids</th>
              <th scope="col" class="num">Regidors</th>
              <th v-if="anteriors" scope="col" class="num">{{ referencia ?? 'Abans' }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in [...ambRegidors, ...senseRegidors]" :key="p.opcion_id" :class="{ zero: p.regidors === 0 && !p.sorteig }">
              <td v-if="joc" class="col-coalicio">
                <input
                  v-if="p.regidors > 0"
                  type="checkbox"
                  :checked="enCoalicio(p.opcion_id)"
                  :aria-label="`${p.siglas} a la coalició`"
                  @change="commuta(p.opcion_id)"
                />
              </td>
              <th scope="row">
                <span class="mostra" :style="{ background: p.color }" aria-hidden="true"></span>
                <abbr :title="p.nombre">{{ p.siglas }}</abbr>
                <span v-if="p.sorteig" class="etiqueta etiqueta--sorteig">sorteig</span>
              </th>
              <td class="num col-vots">{{ num(p.vots) }}</td>
              <td class="num">{{ pct(p.pct_valids) }}</td>
              <td class="num regidors">
                <strong>{{ p.regidors }}</strong>
                <span v-if="p.regidors >= dades.majoria" class="etiqueta etiqueta--majoria">majoria</span>
              </td>
              <td v-if="anteriors" class="num">
                <template v-if="dif(p.opcion_id, p.regidors)">
                  {{ anteriors[p.opcion_id] }}
                  <span class="dif" :class="`dif--${dif(p.opcion_id, p.regidors)!.signe}`">({{ dif(p.opcion_id, p.regidors)!.text }})</span>
                </template>
                <template v-else>—</template>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="sotaLlindar.length" class="nota sota-llindar">
          <strong>Sota la barrera del {{ dades.llindar_pct }} %</strong>
          <template v-if="dades.llindar_vots"> ({{ num(dades.llindar_vots) }} vots)</template>:
          <span v-for="(p, i) in sotaLlindar" :key="p.opcion_id">{{ i ? ', ' : '' }}{{ p.siglas }} {{ pct(p.pct_valids) }}</span>
        </p>
      </div>
    </div>

    <p v-if="dades.sorteig" class="avis-sorteig" role="status">
      <strong>Empat:</strong> {{ dades.sorteig.regidors === 1 ? 'l’últim regidor' : `els últims ${dades.sorteig.regidors} regidors` }}
      es decideix per sorteig entre {{ dades.sorteig.partits.join(' i ') }} (mateix quocient i mateixos vots). L’aplicació
      no fa el sorteig: el resol la Junta Electoral.
    </p>
    <ul v-else-if="dades.darrer" class="frontera">
      <li>
        <span class="frontera__nom">{{ `Últim regidor (núm. ${dades.darrer.regidor}): ` }}</span>
        <strong>{{ dades.darrer.siglas }}</strong>
        <small>{{ ` · quocient ${quocient(dades.darrer.quocient)}` }}</small>
      </li>
      <li v-if="dades.seguent">
        <span class="frontera__nom">{{ 'El prendria: ' }}</span>
        <strong>{{ dades.seguent.siglas }}</strong>
        <small>{{ `, amb ${num(dades.seguent.vots_falten)} ${dades.seguent.vots_falten === 1 ? 'vot' : 'vots'} més` }}</small>
      </li>
    </ul>

    <details class="com-es-calcula">
      <summary>Com es calcula</summary>
      <p>
        Llei D’Hondt (LOREG, art. 180) sobre tot el municipi, amb les meses escrutades fins ara. Només hi entren les
        candidatures amb almenys el {{ dades.llindar_pct }} % dels vots vàlids (candidatures + blancs; els nuls no compten).
        Els vots de cada candidatura es divideixen per 1, 2, 3… i els {{ dades.total }} quocients més alts donen els regidors.
        Si dos quocients empaten, el regidor és per a la candidatura amb més vots; si també tenen els mateixos vots, es
        decideix per sorteig.
      </p>
    </details>
  </section>
</template>

<style scoped>
.consistori {
  padding: 1rem 1.1rem;
  margin: 1rem 0;
}
.consistori__cap {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.4rem 0.8rem;
}
.consistori__titol {
  margin: 0;
  font-size: 1.15rem;
}
@media (max-width: 480px) {
  .col-vots {
    display: none;
  }
  .taula-regidors th,
  .taula-regidors td {
    padding: 0.35rem 0.3rem;
  }
}
.estat {
  font-size: 0.85rem;
  font-weight: 600;
  padding: 0.1rem 0.55rem;
  border-radius: 999px;
}
.estat--provisional {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.estat--complet {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.consistori__cos {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) minmax(280px, 1.1fr);
  gap: 1rem 1.5rem;
  align-items: center;
  margin-top: 0.6rem;
}
@media (max-width: 760px) {
  .consistori__cos {
    grid-template-columns: 1fr;
  }
}
.hemicicle {
  margin: 0;
  text-align: center;
}
.hemicicle svg {
  width: 100%;
  max-width: 440px;
  height: auto;
}
.seient {
  stroke: rgba(0, 0, 0, 0.25);
  stroke-width: 1;
}
.joc .seient--assignat {
  cursor: grab;
  touch-action: none;
}
.arrossegant .seient--assignat {
  cursor: grabbing;
}
.amb-coalicio .seient--assignat:not(.seient--coalicio) {
  opacity: 0.35;
}
.seient--arrossegat {
  opacity: 0.25 !important;
}
.fantasma {
  stroke: var(--color-text);
  stroke-width: 2;
  pointer-events: none;
}
.zona-coalicio {
  fill: var(--color-ok-light);
  opacity: 0.6;
  pointer-events: none;
}
.linia-majoria {
  stroke: var(--color-text-muted);
  stroke-width: 2;
  stroke-dasharray: 5 4;
  pointer-events: none;
}
.linia-majoria--assolida {
  stroke: var(--color-ok-dark);
}
.linia-majoria__text {
  font-size: 11px;
  fill: var(--color-text-muted);
  pointer-events: none;
}
.joc {
  margin-top: 0.4rem;
  font-size: 0.92rem;
}
.joc__ajuda {
  margin: 0;
  color: var(--color-text-muted);
}
.joc__resultat {
  margin: 0;
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: center;
  gap: 0.2rem 0.4rem;
  padding: 0.3rem 0.7rem;
  border-radius: 8px;
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.joc__resultat--ok {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.joc__desfes {
  border: 0;
  background: none;
  color: inherit;
  text-decoration: underline;
  font: inherit;
  cursor: pointer;
}
.col-coalicio {
  width: 1.6rem;
  padding-right: 0 !important;
}
.col-coalicio input {
  width: 1rem;
  height: 1rem;
  accent-color: var(--color-ok-dark);
}
.seient--sorteig {
  stroke: var(--color-pending-dark);
  stroke-width: 2;
  stroke-dasharray: 3 2;
}
.seient--pendent {
  stroke: var(--color-nd);
  stroke-width: 1.5;
}
.hemicicle__xifra {
  font-size: 34px;
  font-weight: 700;
  fill: var(--color-text);
}
.hemicicle__text {
  font-size: 14px;
  fill: var(--color-text-muted);
}
.hemicicle figcaption {
  font-size: 0.95rem;
  color: var(--color-text-muted);
}
.taula-regidors {
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}
.consistori__llista {
  overflow-x: auto;
}
.taula-regidors th,
.taula-regidors td {
  white-space: nowrap;
  padding: 0.35rem 0.5rem;
  border-bottom: 1px solid var(--color-border);
  text-align: left;
}
.taula-regidors thead th {
  font-size: 0.85rem;
  color: var(--color-text-muted);
}
.taula-regidors tbody th {
  font-weight: 600;
  white-space: nowrap;
}
.taula-regidors .num {
  text-align: right;
}
.taula-regidors .regidors strong {
  font-size: 1.2rem;
}
.taula-regidors tr.zero {
  color: var(--color-text-muted);
}
.mostra {
  display: inline-block;
  width: 0.8rem;
  height: 0.8rem;
  border-radius: 3px;
  margin-right: 0.4rem;
  vertical-align: -1px;
  box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.2);
}
abbr {
  text-decoration: none;
}
.etiqueta {
  font-size: 0.72rem;
  font-weight: 700;
  border-radius: 4px;
  padding: 0 0.35rem;
  margin-left: 0.35rem;
  vertical-align: 1px;
}
.etiqueta--majoria {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.etiqueta--sorteig {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.dif {
  font-size: 0.85rem;
  font-weight: 600;
}
.dif--puja {
  color: var(--color-ok-dark);
}
.dif--baixa {
  color: var(--color-red-dark);
}
.dif--igual {
  color: var(--color-text-muted);
}
.nota {
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.sota-llindar {
  margin: 0.5rem 0 0;
}
.avis-sorteig {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
  border-radius: 8px;
  padding: 0.6rem 0.85rem;
  margin: 0.8rem 0 0;
}
.frontera {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem 1.5rem;
  list-style: none;
  padding: 0.6rem 0.85rem;
  margin: 0.8rem 0 0;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 8px;
}
.frontera__nom,
.frontera small {
  color: var(--color-text-muted);
  white-space: pre-wrap;
}
.com-es-calcula {
  margin-top: 0.8rem;
  font-size: 0.9rem;
}
.com-es-calcula summary {
  cursor: pointer;
  color: var(--color-red-dark);
  font-weight: 600;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
