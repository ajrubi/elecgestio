<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Fitxa d'una mesa: finestra emergent des de «Resum per mesa i partits». Cens, avanços,
// participació, vots i candidatures (gràfic amb el % de la mesa i, com a marca, el del municipi).
// Esc o «Tanca» la tanquen; ← i → passen a la mesa anterior o següent de la taula.
// Indicadors agrupats (participació i vots) i els votants de cada avanç i els vots de cada
// candidatura destacats al costat del %.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { fmtNum, fmtPct, type ConvocatoriaPublica, type FilaMesa, type PartitMesa } from '../../api/public'

const props = defineProps<{
  mesa: FilaMesa
  partits: PartitMesa[]
  conv: ConvocatoriaPublica
  /** % of each party over the valid votes of the municipality (opcion_id → %). */
  municipi: Record<number, number | null>
  posicio: number
  total: number
}>()
const emit = defineEmits<{ tanca: []; anterior: []; seguent: [] }>()

const dialeg = ref<HTMLElement | null>(null)
const botoTanca = ref<HTMLButtonElement | null>(null)
let abansDObrir: HTMLElement | null = null

const codi = computed(() => `${props.mesa.distrito}-${props.mesa.seccion}-${props.mesa.letra}`)
const pct = (part: number | null | undefined, total: number | null | undefined) =>
  part === null || part === undefined || !total ? null : Math.round((10000 * part) / total) / 100
const valids = computed(() =>
  props.mesa.vots_partits === null || props.mesa.blancs === null ? null : props.mesa.vots_partits + props.mesa.blancs,
)
const participacio = computed(() => pct(props.mesa.total_vots, props.mesa.censo))

const avancos = computed(() => {
  const n = props.conv.num_avances
  const vals = [props.mesa.avance1, props.mesa.avance2, props.mesa.avance3].slice(0, n)
  const files = vals.map((v, i) => ({
    nom: `Avanç ${i + 1}`,
    hora: props.conv.hores_avancos[i] ?? '',
    votants: v,
    pct: v ? pct(v, props.mesa.censo) : null,
  }))
  return [...files, { nom: 'Final', hora: props.mesa.hora_comunicada ?? '', votants: props.mesa.total_vots, pct: participacio.value }]
})

const resultats = computed(() =>
  props.partits
    .map((p) => {
      const vots = props.mesa.vots?.[String(p.opcion_id)] ?? 0
      return { ...p, votsMesa: vots, pct: pct(vots, valids.value), municipi: props.municipi[p.opcion_id] ?? null }
    })
    .filter((p) => p.votsMesa > 0)
    .sort((a, b) => b.votsMesa - a.votsMesa),
)
const senseVots = computed(() => props.partits.length - resultats.value.length)
const escala = computed(() =>
  Math.max(1, ...resultats.value.flatMap((p) => [p.pct ?? 0, p.municipi ?? 0])),
)
const amplada = (v: number | null) => `${(100 * (v ?? 0)) / escala.value}%`
function etiquetaPartit(p: (typeof resultats.value)[number]) {
  return `${p.siglas}: ${fmtNum(p.votsMesa)} vots, ${fmtPct(p.pct)} dels vàlids de la mesa; municipi ${fmtPct(p.municipi)}`
}

// ------------------------------------------------------------------ teclat i focus
function tecla(ev: KeyboardEvent) {
  if (ev.key === 'Escape') {
    ev.preventDefault()
    emit('tanca')
  } else if (ev.key === 'ArrowLeft' && !(ev.target as HTMLElement).matches('input, select, textarea')) {
    if (props.posicio > 1) emit('anterior')
  } else if (ev.key === 'ArrowRight' && !(ev.target as HTMLElement).matches('input, select, textarea')) {
    if (props.posicio < props.total) emit('seguent')
  } else if (ev.key === 'Tab' && dialeg.value) {
    // keep the focus inside the window
    const focusables = [...dialeg.value.querySelectorAll<HTMLElement>('button:not(:disabled), [href], [tabindex="0"]')]
    if (!focusables.length) return
    const primer = focusables[0]!
    const darrer = focusables[focusables.length - 1]!
    if (ev.shiftKey && document.activeElement === primer) {
      ev.preventDefault()
      darrer.focus()
    } else if (!ev.shiftKey && document.activeElement === darrer) {
      ev.preventDefault()
      primer.focus()
    }
  }
}
onMounted(async () => {
  abansDObrir = document.activeElement as HTMLElement | null
  document.body.classList.add('sense-scroll')
  await nextTick()
  botoTanca.value?.focus()
})
onBeforeUnmount(() => {
  document.body.classList.remove('sense-scroll')
  abansDObrir?.focus?.()
})
watch(
  () => props.mesa.id,
  async () => {
    await nextTick()
    dialeg.value?.querySelector('.fm__cos')?.scrollTo?.({ top: 0 })
  },
)
</script>

<template>
  <Teleport to="body">
    <div class="fm__fons" @click.self="emit('tanca')">
      <div ref="dialeg" class="fm" role="dialog" aria-modal="true" aria-labelledby="fm-titol" @keydown="tecla">
        <header class="fm__cap">
          <div>
            <p class="fm__posicio">Mesa {{ posicio }} de {{ total }}</p>
            <h2 id="fm-titol" class="fm__titol">Mesa {{ codi }}</h2>
            <p class="fm__collegi">{{ mesa.colegi ?? 'Col·legi sense nom' }}</p>
          </div>
          <div class="fm__estat">
            <span v-if="mesa.oberta === true" class="fm__xip fm__xip--ok">Oberta</span>
            <span v-else-if="mesa.oberta === false" class="fm__xip">No oberta</span>
            <span v-if="mesa.comunicada === true" class="fm__xip fm__xip--ok">Escrutada<template v-if="mesa.hora_comunicada"> · {{ mesa.hora_comunicada }}</template></span>
            <span v-else-if="mesa.comunicada === false" class="fm__xip fm__xip--pendent">Pendent d’escrutini</span>
          </div>
          <button ref="botoTanca" type="button" class="fm__tanca" aria-label="Tanca la fitxa de la mesa" @click="emit('tanca')">×</button>
        </header>

        <div class="fm__cos">
          <div class="fm__grups">
            <section class="fm__grup" aria-label="Participació de la mesa">
              <h3 class="fm__grup-titol">Participació</h3>
              <ul class="fm__indicadors">
                <li><span>Cens</span><strong>{{ fmtNum(mesa.censo) }}</strong><small>electors</small></li>
                <li class="fm__ind--destacat">
                  <span>Participació</span><strong>{{ fmtPct(participacio) }}</strong>
                  <small>{{ fmtNum(mesa.total_vots) }} votants</small>
                </li>
                <li>
                  <span>Abstenció</span><strong>{{ fmtPct(participacio === null ? null : Math.round((100 - participacio) * 100) / 100) }}</strong>
                  <small>{{ mesa.total_vots === null ? '—' : fmtNum(mesa.censo - mesa.total_vots) }} electors</small>
                </li>
              </ul>
            </section>
            <section class="fm__grup" aria-label="Vots de la mesa">
              <h3 class="fm__grup-titol">Vots</h3>
              <ul class="fm__indicadors">
                <li><span>Vàlids</span><strong>{{ fmtNum(valids) }}</strong><small>candidatures + blancs</small></li>
                <li><span>A candidatures</span><strong>{{ fmtNum(mesa.vots_partits) }}</strong><small>{{ fmtPct(pct(mesa.vots_partits, valids)) }} dels vàlids</small></li>
                <li><span>En blanc</span><strong>{{ fmtNum(mesa.blancs) }}</strong><small>{{ fmtPct(pct(mesa.blancs, valids)) }} dels vàlids</small></li>
                <li><span>Nuls</span><strong>{{ fmtNum(mesa.nuls) }}</strong><small>{{ fmtPct(pct(mesa.nuls, mesa.total_vots)) }} dels emesos</small></li>
              </ul>
            </section>
          </div>

          <section class="fm__bloc" aria-labelledby="fm-avancos">
            <h3 id="fm-avancos" class="fm__subtitol">Participació al llarg del dia</h3>
            <ul class="fm__avancos">
              <li v-for="a in avancos" :key="a.nom" :class="{ 'fm__avanc--final': a.nom === 'Final' }">
                <span class="fm__avanc-nom">{{ a.nom }}<small v-if="a.hora">{{ ` · ${a.hora}` }}</small></span>
                <span class="fm__pista" role="img" :aria-label="`${a.nom}: ${fmtPct(a.pct)} (${fmtNum(a.votants)} votants)`">
                  <span class="fm__omplert" :style="{ width: `${a.pct ?? 0}%` }"></span>
                </span>
                <span class="fm__avanc-valor"><strong>{{ fmtPct(a.pct) }}</strong> <span class="fm__xifra">{{ fmtNum(a.votants) }} <small>votants</small></span></span>
              </li>
            </ul>
          </section>

          <section class="fm__bloc" aria-labelledby="fm-partits">
            <h3 id="fm-partits" class="fm__subtitol">Vots per candidatura</h3>
            <p v-if="mesa.comunicada !== true" class="fm__buit">
              {{ mesa.comunicada === false ? 'Aquesta mesa encara no s’ha escrutat.' : 'Els resultats de l’escrutini encara no són públics.' }}
            </p>
            <template v-else>
              <p class="fm__llegenda" aria-hidden="true">
                <span><i class="fm__mostra"></i>% de la mesa</span>
                <span><i class="fm__mostra fm__mostra--municipi"></i>% del municipi</span>
              </p>
              <ul class="fm__partits">
                <li v-for="p in resultats" :key="p.opcion_id" class="fm__partit" role="img" :aria-label="etiquetaPartit(p)">
                  <span class="fm__sigles" :title="p.nombre"><i class="fm__punt" :style="{ background: p.color }"></i>{{ p.siglas }}</span>
                  <span class="fm__barra-pista">
                    <span class="fm__barra" :style="{ width: amplada(p.pct), background: p.color }"></span>
                    <span v-if="p.municipi !== null" class="fm__marca" :style="{ left: amplada(p.municipi) }"></span>
                  </span>
                  <span class="fm__partit-valor"><strong>{{ fmtPct(p.pct) }}</strong> <span class="fm__xifra">{{ fmtNum(p.votsMesa) }} <small>vots</small></span></span>
                </li>
              </ul>
              <p v-if="senseVots" class="fm__nota">
                {{ senseVots === 1 ? 'Hi ha 1 candidatura més sense vots' : `Hi ha ${senseVots} candidatures més sense vots` }} en aquesta mesa.
              </p>
            </template>
          </section>
        </div>

        <footer class="fm__peu">
          <button type="button" class="fm__nav" :disabled="posicio <= 1" @click="emit('anterior')">← Mesa anterior</button>
          <span class="fm__ajuda">Fletxes ← → per canviar de mesa · Esc per tancar</span>
          <button type="button" class="fm__nav" :disabled="posicio >= total" @click="emit('seguent')">Mesa següent →</button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.fm__fons {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: grid;
  place-items: center;
  padding: 1rem;
  background: rgb(20 16 18 / 0.45);
}
.fm {
  width: min(100%, 860px);
  max-height: calc(100vh - 2rem);
  display: flex;
  flex-direction: column;
  background: var(--color-white);
  border-radius: 14px;
  box-shadow: 0 20px 50px rgb(0 0 0 / 0.25);
  overflow: hidden;
}
.fm__cap {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 0.75rem;
  align-items: start;
  padding: 1rem 1.25rem 0.75rem;
  border-bottom: 1px solid var(--color-border);
  border-top: 5px solid var(--color-red);
}
.fm__posicio {
  margin: 0;
  font-size: 0.8rem;
  color: var(--color-text-muted);
}
.fm__titol {
  margin: 0;
  color: var(--color-red-dark);
  font-size: 1.5rem;
}
.fm__collegi {
  margin: 0.1rem 0 0;
  font-weight: 600;
}
.fm__estat {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  justify-content: flex-end;
}
.fm__xip {
  padding: 0.15rem 0.6rem;
  border-radius: 999px;
  font-size: 0.85rem;
  font-weight: 700;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
}
.fm__xip--ok {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
  border-color: transparent;
}
.fm__xip--pendent {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
  border-color: transparent;
}
.fm__tanca {
  font: inherit;
  font-size: 1.5rem;
  line-height: 1;
  width: 2.2rem;
  height: 2.2rem;
  border-radius: 50%;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
}
.fm__tanca:hover {
  border-color: var(--color-red-dark);
}
.fm__cos {
  overflow-y: auto;
  padding: 1rem 1.25rem;
}
.fm__grups {
  display: grid;
  gap: 0.6rem;
  margin-bottom: 1rem;
}
.fm__grup {
  display: grid;
  grid-template-columns: 7.5rem 1fr;
  align-items: center;
  gap: 0.6rem;
}
@media (max-width: 640px) {
  .fm__grup {
    grid-template-columns: 1fr;
  }
}
.fm__grup-titol {
  margin: 0;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--color-red-dark);
}
.fm__indicadors {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 0.4rem;
}
@media (max-width: 480px) {
  .fm__indicadors {
    grid-auto-flow: row;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.fm__indicadors li {
  display: grid;
  gap: 0.1rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.fm__indicadors span {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--color-text-muted);
}
.fm__indicadors strong {
  font-size: 1.2rem;
}
.fm__indicadors small {
  color: var(--color-text-muted);
  font-size: 0.75rem;
}
.fm__ind--destacat {
  background: var(--color-red-light);
  border-color: transparent !important;
}
.fm__ind--destacat strong {
  color: var(--color-red-dark);
}
.fm__bloc {
  margin-bottom: 1rem;
}
.fm__subtitol {
  font-size: 1rem;
  margin: 0 0 0.5rem;
  color: var(--color-red-dark);
}
.fm__avancos,
.fm__partits {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.4rem;
}
.fm__avancos li,
.fm__partit {
  display: grid;
  grid-template-columns: 7.5rem 1fr 11rem;
  gap: 0.6rem;
  align-items: center;
}
.fm__avanc-nom small,
.fm__xifra small {
  color: var(--color-text-muted);
  font-weight: 400;
}
/* Votants i vots destacats al costat del % */
.fm__xifra {
  display: inline-block;
  min-width: 5.2rem;
  margin-left: 0.4rem;
  padding: 0.05rem 0.45rem;
  border-radius: 6px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  font-weight: 700;
  text-align: right;
}
.fm__pista {
  height: 0.8rem;
  border-radius: 999px;
  background: var(--color-bg);
  overflow: hidden;
}
.fm__omplert {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-red) 55%, white);
}
.fm__avanc--final .fm__omplert {
  background: var(--color-red);
}
.fm__avanc--final .fm__avanc-nom {
  font-weight: 700;
}
.fm__avanc-valor,
.fm__partit-valor {
  text-align: right;
  white-space: nowrap;
}
.fm__llegenda {
  display: flex;
  gap: 1rem;
  font-size: 0.8rem;
  color: var(--color-text-muted);
  margin: 0 0 0.5rem;
}
.fm__mostra {
  display: inline-block;
  width: 1.2rem;
  height: 0.6rem;
  border-radius: 2px;
  background: var(--color-text);
  margin-right: 0.35rem;
  vertical-align: middle;
}
.fm__mostra--municipi {
  width: 3px;
  height: 0.9rem;
}
.fm__sigles {
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.fm__punt {
  display: inline-block;
  width: 0.7rem;
  height: 0.7rem;
  border-radius: 50%;
  margin-right: 0.4rem;
  border: 1px solid rgb(0 0 0 / 0.15);
}
.fm__barra-pista {
  position: relative;
  height: 1.1rem;
}
.fm__barra {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: 0 4px 4px 0;
  min-width: 2px;
}
.fm__marca {
  position: absolute;
  top: -0.2rem;
  bottom: -0.2rem;
  width: 3px;
  margin-left: -1.5px;
  border-radius: 2px;
  background: var(--color-text);
  box-shadow: 0 0 0 1px var(--color-white);
}
.fm__buit,
.fm__nota {
  color: var(--color-text-muted);
}
.fm__peu {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1.25rem;
  border-top: 1px solid var(--color-border);
  background: var(--color-bg);
}
.fm__nav {
  font: inherit;
  font-weight: 600;
  padding: 0.35rem 0.9rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
}
.fm__nav:disabled {
  opacity: 0.5;
  cursor: default;
}
.fm__ajuda {
  font-size: 0.8rem;
  color: var(--color-text-muted);
  text-align: center;
}
@media (max-width: 600px) {
  .fm__avancos li,
  .fm__partit {
    grid-template-columns: 5.5rem 1fr 6.5rem;
  }
  .fm__ajuda {
    display: none;
  }
}
</style>
