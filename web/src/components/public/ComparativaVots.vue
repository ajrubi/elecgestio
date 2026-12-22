<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Vots a partits: barres aparellades per candidatura. Barra gruixuda i sòlida = convocatòria
// actual; barra prima i ratllada del mateix color = referència. Eix amb escala de %, diferència en punts
// en una píndola i sigles anteriors quan han canviat (partits equivalents). Mai només color: sigles,
// xifres i patró ratllat. Al costat del % hi ha el nombre de vots.
import { computed, ref } from 'vue'
import { fmtNum, fmtPct, fmtPp, type PartitComparat } from '../../api/public'
import { clauSigles } from '../../utils/text'

const props = defineProps<{ partits: PartitComparat[]; actual: string; referencia: string | null }>()

const MAX = 10
const totes = ref(false)
const ambVots = computed(() => props.partits.filter((p) => p.vots > 0 || (p.anterior?.vots ?? 0) > 0))
const files = computed(() => (totes.value ? ambVots.value : ambVots.value.slice(0, MAX)))

const maxim = computed(() => Math.max(1, ...files.value.flatMap((p) => [p.pct_valids ?? 0, p.anterior?.pct_valids ?? 0])))
/** Nice top of the axis and step: 5 % steps up to 25 %, 10 % after. */
const pas = computed(() => (maxim.value <= 25 ? 5 : 10))
const sostre = computed(() => Math.ceil(maxim.value / pas.value) * pas.value)
const marques = computed(() => Array.from({ length: sostre.value / pas.value + 1 }, (_, i) => i * pas.value))

// room for the value after the bar: «31,55 % · 14.162 vots»; less on a phone (CSS --cv-etiqueta)
const ETIQUETA = 'var(--cv-etiqueta)'
const amplada = (v: number | null | undefined) => `calc((100% - ${ETIQUETA}) * ${(v ?? 0) / sostre.value})`
const posicio = (v: number) => `calc((100% - ${ETIQUETA}) * ${v / sostre.value})`
const ratllat = (color: string) =>
  `repeating-linear-gradient(135deg, color-mix(in srgb, ${color} 55%, white) 0 5px, color-mix(in srgb, ${color} 25%, white) 5px 9px)`

const siglesAbans = (p: PartitComparat) =>
  p.anterior && clauSigles(p.anterior.siglas) !== clauSigles(p.siglas) ? p.anterior.siglas : null
const signe = (v: number | null) => {
  const r = Math.round((v ?? 0) * 10) / 10
  return r === 0 ? 'igual' : r > 0 ? 'puja' : 'baixa'
}
const fletxa = (v: number | null) => ({ igual: '=', puja: '▲', baixa: '▼' })[signe(v)]
function etiqueta(p: PartitComparat) {
  const ara = `${p.siglas}, ${props.actual}: ${fmtPct(p.pct_valids)} (${fmtNum(p.vots)} vots)`
  if (!props.referencia) return ara
  if (!p.anterior) return `${ara}; candidatura nova, no es presentava el ${props.referencia}`
  const abans = siglesAbans(p) ? ` com a ${p.anterior.siglas}` : ''
  return `${ara}; ${props.referencia}${abans}: ${fmtPct(p.anterior.pct_valids)} (${fmtNum(p.anterior.vots)} vots); diferència ${fmtPp(p.dif_pp)}`
}
</script>

<template>
  <div class="cv">
    <p class="cv__llegenda" aria-hidden="true">
      <span><i class="cv__mostra cv__mostra--ara"></i>{{ actual }}</span>
      <span v-if="referencia"><i class="cv__mostra cv__mostra--abans"></i>{{ referencia }}</span>
    </p>
    <div class="cv__graf">
      <ul class="cv__files" role="list">
        <li v-for="p in files" :key="p.opcion_id" class="cv__fila" role="img" :aria-label="etiqueta(p)">
          <span class="cv__partit">
            <span class="cv__punt" :style="{ background: p.color }"></span>
            <span class="cv__sigles" :title="p.nombre">{{ p.siglas }}</span>
            <small v-if="siglesAbans(p)" class="cv__abans">abans {{ siglesAbans(p) }}</small>
          </span>
          <span class="cv__barres">
            <span class="cv__eix" aria-hidden="true">
              <i v-for="m in marques" :key="m" :style="{ left: posicio(m) }"></i>
            </span>
            <span class="cv__linia">
              <span class="cv__barra cv__barra--ara" :style="{ width: amplada(p.pct_valids), background: p.color }"></span>
              <span class="cv__valor">{{ fmtPct(p.pct_valids) }} <span class="cv__vots">· {{ fmtNum(p.vots) }} vots</span></span>
            </span>
            <span v-if="referencia" class="cv__linia cv__linia--abans">
              <template v-if="p.anterior">
                <span class="cv__barra cv__barra--abans" :style="{ width: amplada(p.anterior.pct_valids), background: ratllat(p.color) }"></span>
                <span class="cv__valor cv__valor--abans">{{ fmtPct(p.anterior.pct_valids) }} <span class="cv__vots">· {{ fmtNum(p.anterior.vots) }} vots</span></span>
              </template>
              <span v-else class="cv__valor cv__valor--abans">no es presentava</span>
            </span>
          </span>
          <span v-if="referencia" class="cv__dif">
            <span v-if="p.anterior" class="cv__pindola" :class="`cv__pindola--${signe(p.dif_pp)}`">
              <span aria-hidden="true">{{ fletxa(p.dif_pp) }}</span> {{ fmtPp(p.dif_pp) }}
            </span>
            <span v-else class="cv__pindola cv__pindola--nova">nova</span>
          </span>
        </li>
      </ul>
      <div class="cv__escala" aria-hidden="true">
        <span class="cv__escala-buit"></span>
        <span class="cv__escala-pista">
          <span v-for="m in marques" :key="m" :style="{ left: posicio(m) }">{{ m }} %</span>
        </span>
        <span v-if="referencia" class="cv__escala-buit cv__escala-buit--dif"></span>
      </div>
    </div>
    <button v-if="ambVots.length > MAX" type="button" class="cv__totes" :aria-expanded="totes" @click="totes = !totes">
      {{ totes ? `Mostra només les ${MAX} més votades` : `Mostra-les totes (${ambVots.length})` }}
    </button>
  </div>
</template>

<style scoped>
.cv {
  --cv-etiqueta: 10.5rem;
}
.cv__llegenda {
  display: flex;
  flex-wrap: wrap;
  gap: 1.25rem;
  font-size: 0.85rem;
  margin: 0 0 0.75rem;
}
.cv__mostra {
  display: inline-block;
  width: 1.6rem;
  border-radius: 3px;
  margin-right: 0.4rem;
  vertical-align: middle;
}
.cv__mostra--ara {
  height: 0.8rem;
  background: var(--color-text);
}
.cv__mostra--abans {
  height: 0.45rem;
  background: repeating-linear-gradient(135deg, #8a8f99 0 4px, #d3d6dc 4px 7px);
}
.cv__files {
  list-style: none;
  margin: 0;
  padding: 0;
}
.cv__fila,
.cv__escala {
  display: grid;
  grid-template-columns: 8.5rem 1fr 6.5rem;
  gap: 0.75rem;
  align-items: center;
}
.cv__fila {
  padding: 0.45rem 0;
  border-bottom: 1px solid color-mix(in srgb, var(--color-border) 60%, transparent);
}
.cv__fila:hover {
  background: color-mix(in srgb, var(--color-red-light) 45%, transparent);
}
.cv__partit {
  display: grid;
  grid-template-columns: auto 1fr;
  column-gap: 0.45rem;
  align-items: center;
  min-width: 0;
}
.cv__punt {
  width: 0.8rem;
  height: 0.8rem;
  border-radius: 50%;
  border: 1px solid rgb(0 0 0 / 0.15);
  grid-row: span 2;
}
.cv__sigles {
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cv__abans {
  color: var(--color-text-muted);
  font-size: 0.75rem;
}
.cv__barres {
  position: relative;
  display: grid;
  gap: 0.2rem;
}
.cv__eix i {
  position: absolute;
  top: -0.45rem;
  bottom: -0.45rem;
  width: 1px;
  background: color-mix(in srgb, var(--color-border) 70%, transparent);
}
.cv__eix i:first-child {
  background: var(--color-text-muted);
}
.cv__linia {
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 1.25rem;
}
.cv__linia--abans {
  min-height: 0.75rem;
}
.cv__barra {
  display: block;
  border-radius: 0 4px 4px 0;
  min-width: 2px;
  transition: width 0.4s ease;
}
.cv__barra--ara {
  height: 1.25rem;
  box-shadow: inset 0 -2px 0 rgb(0 0 0 / 0.12);
}
.cv__barra--abans {
  height: 0.6rem;
}
.cv__valor {
  font-weight: 700;
  font-size: 0.9rem;
  white-space: nowrap;
}
.cv__vots {
  font-weight: 600;
  color: var(--color-text-muted);
}
.cv__valor--abans {
  font-weight: 400;
  font-size: 0.78rem;
  color: var(--color-text-muted);
}
.cv__dif {
  text-align: right;
}
.cv__pindola {
  display: inline-block;
  padding: 0.15rem 0.55rem;
  border-radius: 999px;
  font-weight: 700;
  font-size: 0.85rem;
  white-space: nowrap;
}
.cv__pindola--puja {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.cv__pindola--baixa {
  background: var(--color-red-light);
  color: var(--color-red-dark);
}
.cv__pindola--igual {
  background: var(--color-bg);
  color: var(--color-text-muted);
}
.cv__pindola--nova {
  background: #e8f0fb;
  color: #1f4e8a;
}
.cv__escala {
  margin-top: 0.3rem;
  font-size: 0.75rem;
  color: var(--color-text-muted);
}
.cv__escala-pista {
  position: relative;
  height: 1rem;
}
.cv__escala-pista span {
  position: absolute;
  transform: translateX(-50%);
  white-space: nowrap;
}
.cv__escala-pista span:first-child {
  transform: none;
}
.cv__totes {
  margin-top: 0.75rem;
  font: inherit;
  font-size: 0.9rem;
  padding: 0.3rem 0.9rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
}
.cv__totes:hover {
  border-color: var(--color-red-dark);
}
@media (max-width: 600px) {
  .cv__fila,
  .cv__escala {
    grid-template-columns: 5.5rem 1fr 5rem;
    gap: 0.4rem;
  }
  .cv {
    --cv-etiqueta: 4.8rem;
  }
  /* poc espai: el valor passa a la línia de sota de la barra */
  .cv__linia {
    flex-wrap: wrap;
  }
}
@media (prefers-reduced-motion: reduce) {
  .cv__barra {
    transition: none;
  }
}
</style>
