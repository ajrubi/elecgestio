<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Dades convocatòria · Resum per mesa i partits. Com «Resultats per mesa» del portal
// eleccions: targetes, filtres, taula ordenable amb districte, secció i mesa fixos a l'esquerra, l'estat,
// els avanços, els vots i una columna per candidatura (la més votada del municipi primer). En clicar una
// mesa s'obre la seva fitxa (FitxaMesa): cens, avanços, participació, vots i gràfic de candidatures.
// Totals de les meses filtrades (avanços i vots de cada candidatura) en targetes i al peu de la taula,
// destacats i amb el %, i descàrrega CSV i PDF del que es veu.
import { computed, ref } from 'vue'
import { fmtNum, fmtPct, publica, type EstatMeses, type FilaMesa, type PartitMesa } from '../../api/public'
import Avis from '../../components/Avis.vue'
import CapPublica from '../../components/public/CapPublica.vue'
import BotonsDescarrega from '../../components/public/BotonsDescarrega.vue'
import FitxaMesa from '../../components/public/FitxaMesa.vue'
import { textAmbit, type BlocExport, type Cela, type DocumentExport } from '../../utils/exportacio'
import { useActualitzacio } from '../../composables/actualitzacio'
import EnConstruccio from './EnConstruccio.vue'

async function carrega(): Promise<EstatMeses> {
  const c = await publica.actual()
  return publica.meses(c.id)
}
const { dades, error, senseConvocatoria, carregant, actualitza } = useActualitzacio(carrega)

type ClauFixa = keyof Omit<FilaMesa, 'vots' | 'colegi' | 'id'>
/** A fixed column, or `p<opcion_id>` for the votes of a party. */
type Clau = ClauFixa | `p${number}`
const COLUMNES: { clau: ClauFixa; nom: string; num?: boolean }[] = [
  { clau: 'censo', nom: 'Cens', num: true },
  { clau: 'oberta', nom: 'Oberta' },
  { clau: 'comunicada', nom: 'Comunicada' },
  { clau: 'hora_comunicada', nom: 'Hora comunicada' },
  { clau: 'avance1', nom: 'Avanç 1', num: true },
  { clau: 'avance2', nom: 'Avanç 2', num: true },
  { clau: 'avance3', nom: 'Avanç 3', num: true },
  { clau: 'vots_partits', nom: 'Vots a partits', num: true },
  { clau: 'nuls', nom: 'Nuls', num: true },
  { clau: 'blancs', nom: 'Blancs', num: true },
  { clau: 'total_vots', nom: 'Total vots', num: true },
]
const FIXES: { clau: ClauFixa; nom: string }[] = [
  { clau: 'distrito', nom: 'Districte' },
  { clau: 'seccion', nom: 'Secció' },
  { clau: 'letra', nom: 'Mesa' },
]

const districte = ref<number | null>(null)
const seccio = ref<number | null>(null)
const mesaFiltre = ref<number | null>(null)
const oberta = ref<'totes' | 'si' | 'no'>('totes')
const estat = ref<'totes' | 'escrutades' | 'pendents'>('totes')
const ordre = ref<{ clau: Clau; asc: boolean }>({ clau: 'distrito', asc: true })

const conv = computed(() => dades.value?.convocatoria ?? null)
const partits = computed<PartitMesa[]>(() => dades.value?.partits ?? [])
const columnes = computed(() => COLUMNES.filter((c) => !(c.clau === 'avance3' && conv.value?.num_avances === 2)))
const totes = computed(() => dades.value?.meses ?? [])
const districtes = computed(() => [...new Set(totes.value.map((m) => m.distrito))].sort((a, b) => a - b))
const seccions = computed(() =>
  [...new Set(totes.value.filter((m) => m.distrito === districte.value).map((m) => m.seccion))].sort((a, b) => a - b),
)
const meses = computed(() => totes.value.filter((m) => m.distrito === districte.value && m.seccion === seccio.value))
function canviaDistricte() {
  seccio.value = null
  mesaFiltre.value = null
}

const vots = (m: FilaMesa, opcio: number) => (m.vots ? (m.vots[String(opcio)] ?? 0) : null)
function valor(m: FilaMesa, clau: Clau): number | string | boolean | null {
  if (clau.startsWith('p') && /^p\d+$/.test(clau)) return vots(m, Number(clau.slice(1)))
  return m[clau as ClauFixa] ?? null
}

const files = computed(() => {
  const llista = totes.value.filter(
    (m) =>
      (districte.value === null || m.distrito === districte.value) &&
      (seccio.value === null || m.seccion === seccio.value) &&
      (mesaFiltre.value === null || m.id === mesaFiltre.value) &&
      (oberta.value === 'totes' || m.oberta === (oberta.value === 'si')) &&
      (estat.value === 'totes' || m.comunicada === (estat.value === 'escrutades')),
  )
  const { clau, asc } = ordre.value
  const num = (m: FilaMesa) => {
    const v = valor(m, clau)
    return v === null || v === undefined ? -1 : typeof v === 'boolean' ? Number(v) : v
  }
  const base = (m: FilaMesa) => `${m.distrito}-${m.seccion}-${m.letra}`
  return [...llista].sort((a, b) => {
    const va = num(a)
    const vb = num(b)
    if (va !== vb) return (va < vb ? -1 : 1) * (asc ? 1 : -1)
    return base(a).localeCompare(base(b), 'ca', { numeric: true })
  })
})
function ordena(clau: Clau) {
  ordre.value = { clau, asc: ordre.value.clau === clau ? !ordre.value.asc : !clau.startsWith('p') }
}
const ariaSort = (clau: Clau) => (ordre.value.clau === clau ? (ordre.value.asc ? 'ascending' : 'descending') : 'none')
const fletxa = (clau: Clau) => (ordre.value.clau === clau ? (ordre.value.asc ? '▲' : '▼') : '↕')

function cel(m: FilaMesa, clau: ClauFixa): string {
  const v = m[clau]
  if (v === null || v === undefined) return '—'
  if (typeof v === 'boolean') return v ? 'Sí' : 'No'
  return typeof v === 'number' ? fmtNum(v) : String(v)
}
/** The most voted party of a scrutinised mesa (shown in bold with its colour). */
function guanyador(m: FilaMesa): number | null {
  if (!m.vots) return null
  let millor: number | null = null
  let max = 0
  for (const p of partits.value) {
    const v = m.vots[String(p.opcion_id)] ?? 0
    if (v > max) {
      max = v
      millor = p.opcion_id
    }
  }
  return millor
}

// ------------------------------------------------------------------ peu: totals de les files visibles
const suma = (fn: (m: FilaMesa) => number | null | undefined) =>
  files.value.reduce<number | null>((s, m) => {
    const v = fn(m)
    return v === null || v === undefined ? s : (s ?? 0) + v
  }, null)
const totalCol = (clau: ClauFixa) =>
  clau === 'oberta'
    ? `${files.value.filter((m) => m.oberta).length}`
    : clau === 'comunicada'
      ? `${files.value.filter((m) => m.comunicada).length}`
      : clau === 'hora_comunicada'
        ? ''
        : fmtNum(suma((m) => m[clau] as number | null))
const totalPartit = (opcio: number) => fmtNum(suma((m) => vots(m, opcio)))

// ------------------------------------------------------------------ totals de la selecció
const pctDe = (part: number | null, total: number | null) =>
  part === null || !total ? null : Math.round((10000 * part) / total) / 100
type ClauAvanc = 'avance1' | 'avance2' | 'avance3'
const CLAUS_AVANC: ClauAvanc[] = ['avance1', 'avance2', 'avance3']
/** Each advance of the visible rows: voters over the census of the mesas that have reported it. */
const totalsAvancos = computed(() =>
  CLAUS_AVANC.slice(0, conv.value?.num_avances ?? 2).map((clau, i) => {
    const informades = files.value.filter((m) => m[clau] !== null && m[clau] !== undefined)
    const votants = informades.reduce((s, m) => s + (m[clau] ?? 0), 0)
    const cens = informades.reduce((s, m) => s + m.censo, 0)
    return { clau, nom: `Avanç ${i + 1}`, hora: conv.value?.hores_avancos[i] ?? null, votants, cens, pct: pctDe(votants, cens), informades: informades.length }
  }),
)
const escrutadesVisibles = computed(() => files.value.filter((m) => m.comunicada === true))
const totalFinal = computed(() => {
  const esc = escrutadesVisibles.value
  const votants = esc.reduce((s, m) => s + (m.total_vots ?? 0), 0)
  const cens = esc.reduce((s, m) => s + m.censo, 0)
  const valids = esc.reduce((s, m) => s + (m.vots_partits ?? 0) + (m.blancs ?? 0), 0)
  const blancs = esc.reduce((s, m) => s + (m.blancs ?? 0), 0)
  const nuls = esc.reduce((s, m) => s + (m.nuls ?? 0), 0)
  const aPartits = esc.reduce((s, m) => s + (m.vots_partits ?? 0), 0)
  return { meses: esc.length, votants, cens, valids, blancs, nuls, aPartits, pct: pctDe(votants, cens) }
})
/** Votes of each party in the visible rows, most voted first, with the % over the valid votes. */
const totalsPartits = computed(() =>
  partits.value
    .map((p) => {
      const v = escrutadesVisibles.value.reduce((s, m) => s + (vots(m, p.opcion_id) ?? 0), 0)
      return { ...p, votsSeleccio: v, pct: pctDe(v, totalFinal.value.valids) }
    })
    .sort((a, b) => b.votsSeleccio - a.votsSeleccio),
)
const maxPartit = computed(() => Math.max(1, ...totalsPartits.value.map((p) => p.votsSeleccio)))
const filtrat = computed(
  () => districte.value !== null || seccio.value !== null || mesaFiltre.value !== null || oberta.value !== 'totes' || estat.value !== 'totes',
)
/** % under each total of the footer: advance participation, final participation, blank and null shares, party shares. */
function pctPeu(clau: ClauFixa): string {
  const t = totalFinal.value
  const avanc = totalsAvancos.value.find((a) => a.clau === clau)
  if (avanc) return fmtPct(avanc.pct)
  if (clau === 'total_vots') return t.meses ? fmtPct(t.pct) : ''
  if (clau === 'vots_partits') return t.meses ? `${fmtPct(pctDe(t.aPartits, t.valids))} vàl.` : ''
  if (clau === 'blancs') return t.meses ? `${fmtPct(pctDe(t.blancs, t.valids))} vàl.` : ''
  if (clau === 'nuls') return t.meses ? `${fmtPct(pctDe(t.nuls, t.votants))} em.` : ''
  return ''
}
const pctPartitPeu = (opcio: number) => {
  const p = totalsPartits.value.find((x) => x.opcion_id === opcio)
  return totalFinal.value.meses && p ? fmtPct(p.pct) : ''
}

// ------------------------------------------------------------------ fitxa de mesa
const oberta_id = ref<number | null>(null)
const index = computed(() => files.value.findIndex((m) => m.id === oberta_id.value))
const mesaOberta = computed(() => (index.value >= 0 ? files.value[index.value]! : null))
const obre = (m: FilaMesa) => (oberta_id.value = m.id)
const tanca = () => (oberta_id.value = null)
function mou(pas: number) {
  const m = files.value[index.value + pas]
  if (m) oberta_id.value = m.id
}
/** % of each party over the valid votes of the whole municipality (scrutinised mesas). */
const municipi = computed<Record<number, number | null>>(() => {
  const esc = totes.value.filter((m) => m.comunicada)
  const valids = esc.reduce((s, m) => s + (m.vots_partits ?? 0) + (m.blancs ?? 0), 0)
  return Object.fromEntries(
    partits.value.map((p) => [p.opcion_id, valids ? Math.round((10000 * p.vots) / valids) / 100 : null]),
  )
})

// ------------------------------------------------------------------ descàrrega CSV i PDF
function documentMeses(): DocumentExport | null {
  const d = dades.value
  const c = conv.value
  if (!d || !c) return null
  const r = d.resum
  const blocs: BlocExport[] = [
    {
      titol: 'Estat de les meses',
      columnes: [{ nom: 'Concepte' }, { nom: 'Meses', tipus: 'num' }, { nom: '% de les meses', tipus: 'pct' }],
      files: [
        ['Meses totals', r.meses, null],
        ['Meses obertes', r.obertes, null],
        ['Escrutades (comunicades)', r.escrutades, r.pct_escrutades],
        ['Pendents', r.pendents, r.pct_pendents],
      ],
    },
  ]
  const t = totalFinal.value
  if (c.participacio.visible || c.escrutini.visible)
    blocs.push({
      titol: `Participació · totals ${filtrat.value ? 'de les meses filtrades' : 'del municipi'} (${files.value.length} meses)`,
      nota: 'Cada avanç: votants sobre el cens de les meses que l’han informat. Final: votants de les meses escrutades.',
      columnes: [
        { nom: 'Moment' },
        { nom: 'Hora' },
        { nom: 'Votants', tipus: 'num' },
        { nom: 'Cens', tipus: 'num' },
        { nom: 'Participació', tipus: 'pct' },
        { nom: 'Meses', tipus: 'num' },
      ],
      files: [
        ...(c.participacio.visible ? totalsAvancos.value.map((a): Cela[] => [a.nom, a.hora ?? '', a.votants, a.cens, a.pct, a.informades]) : []),
        ...(c.escrutini.visible ? [['Final (escrutini)', '', t.votants, t.cens, t.pct, t.meses] as Cela[]] : []),
      ],
    })
  if (c.escrutini.visible && t.meses)
    blocs.push({
      titol: `Vots per candidatura · totals ${filtrat.value ? 'de les meses filtrades' : 'del municipi'}`,
      nota: `% sobre els vots vàlids (candidatures + blancs) de les ${t.meses} meses escrutades de la selecció.`,
      columnes: [{ nom: 'Sigles' }, { nom: 'Candidatura', nomesCsv: true }, { nom: 'Vots', tipus: 'num' }, { nom: '% vàlids', tipus: 'pct' }],
      files: [
        ...totalsPartits.value.map((p): Cela[] => [p.siglas, p.nombre, p.votsSeleccio, p.pct]),
        ['En blanc', '', t.blancs, pctDe(t.blancs, t.valids)],
      ],
      colors: [...totalsPartits.value.map((p) => p.color), null],
      peu: [
        ['Vots vàlids', '', t.valids, t.valids ? 100 : null],
        ['Nuls', '', t.nuls, null],
        ['Votants', '', t.votants, null],
      ],
    })
  const cols = columnes.value
  const celaFixa = (m: FilaMesa, clau: ClauFixa): Cela => {
    const v = m[clau]
    if (v === null || v === undefined) return null
    if (typeof v === 'boolean') return v ? 'Sí' : 'No'
    return v as string | number
  }
  blocs.push({
    titol: 'Resultats per mesa',
    nota: `${files.value.length} meses, en l’ordre de la pantalla. Comunicada = escrutada.`,
    columnes: [
      { nom: 'Districte' },
      { nom: 'Secció' },
      { nom: 'Mesa' },
      { nom: 'Col·legi', nomesCsv: true },
      ...cols.map((col) => ({ nom: col.nom, tipus: col.num ? ('num' as const) : ('text' as const) })),
      ...partits.value.map((p) => ({ nom: p.siglas, tipus: 'num' as const })),
    ],
    files: files.value.map((m) => [
      m.distrito,
      m.seccion,
      m.letra,
      m.colegi ?? '',
      ...cols.map((col) => celaFixa(m, col.clau)),
      ...partits.value.map((p) => vots(m, p.opcion_id)),
    ]),
    peu: [
      [
        `Total · ${files.value.length} meses`,
        null,
        '',
        '',
        ...cols.map((col): Cela => {
          if (col.clau === 'oberta') return files.value.filter((m) => m.oberta).length
          if (col.clau === 'comunicada') return files.value.filter((m) => m.comunicada).length
          if (col.clau === 'hora_comunicada') return ''
          return suma((m) => m[col.clau] as number | null)
        }),
        ...partits.value.map((p) => suma((m) => vots(m, p.opcion_id))),
      ],
      [
        '%',
        null,
        '',
        '',
        ...cols.map((col): Cela => {
          const a = totalsAvancos.value.find((x) => x.clau === col.clau)
          if (a) return { v: a.pct, t: 'pct' }
          if (!t.meses) return ''
          if (col.clau === 'total_vots') return { v: t.pct, t: 'pct' }
          if (col.clau === 'vots_partits') return { v: pctDe(t.aPartits, t.valids), t: 'pct' }
          if (col.clau === 'blancs') return { v: pctDe(t.blancs, t.valids), t: 'pct' }
          if (col.clau === 'nuls') return { v: pctDe(t.nuls, t.votants), t: 'pct' }
          return ''
        }),
        ...partits.value.map((p): Cela => (t.meses ? { v: totalsPartits.value.find((x) => x.opcion_id === p.opcion_id)?.pct ?? null, t: 'pct' } : '')),
      ],
    ],
    fixes: 3,
  })
  const mesa = meses.value.find((m) => m.id === mesaFiltre.value)
  const ordenada = (() => {
    const k = ordre.value.clau
    const nom = k.startsWith('p') ? partits.value.find((p) => `p${p.opcion_id}` === k)?.siglas : [...FIXES, ...COLUMNES].find((x) => x.clau === k)?.nom
    return `${nom ?? k} (${ordre.value.asc ? 'ascendent' : 'descendent'})`
  })()
  return {
    apartat: 'Resum per mesa i partits',
    fitxer: 'meses',
    convocatoria: c,
    context: [
      [
        'Filtres',
        textAmbit([
          districte.value !== null ? `Districte ${districte.value}` : null,
          seccio.value !== null ? `Secció ${seccio.value}` : null,
          mesa ? `Mesa ${mesa.letra}` : null,
          oberta.value !== 'totes' ? `Mesa oberta: ${oberta.value === 'si' ? 'sí' : 'no'}` : null,
          estat.value !== 'totes' ? `Comunicada: ${estat.value === 'escrutades' ? 'sí' : 'no'}` : null,
        ]),
      ],
      ['Ordenada per', ordenada],
      ['Meses', `${files.value.length} de ${totes.value.length}`],
    ],
    avisos: [
      ...(c.participacio.visible && c.participacio.dades_de_prova ? ['DADES DE PROVA: la participació està en proves.'] : []),
      ...(c.escrutini.visible && c.escrutini.dades_de_prova ? ['DADES DE PROVA: l’escrutini està en proves. No són resultats reals.'] : []),
    ],
    actualitzat: c.actualitzat,
    blocs,
  }
}
</script>

<template>
  <EnConstruccio v-if="senseConvocatoria" />
  <p v-else-if="!dades && carregant">Carregant…</p>
  <Avis v-else-if="!dades && error">{{ error }}</Avis>
  <section v-else-if="dades && conv" aria-labelledby="titol-meses">
    <CapPublica :conv="conv" :carregant="carregant" :error="error" @actualitza="actualitza">
      <template #eines><BotonsDescarrega :document="documentMeses" /></template>
    </CapPublica>
    <h2 id="titol-meses" class="subtitol">Resultats per mesa electoral</h2>

    <ul class="targetes">
      <li class="card targeta"><span class="targeta__nom">Meses totals</span><span class="targeta__valor">{{ dades.resum.meses }}</span></li>
      <li class="card targeta"><span class="targeta__nom">Meses obertes</span><span class="targeta__valor">{{ fmtNum(dades.resum.obertes) }}</span></li>
      <li class="card targeta targeta--ok">
        <span class="targeta__nom">Escrutades (comunicades)</span>
        <span class="targeta__valor">{{ fmtNum(dades.resum.escrutades) }}</span>
        <small>{{ fmtPct(dades.resum.pct_escrutades) }} de les meses</small>
      </li>
      <li class="card targeta targeta--pendent">
        <span class="targeta__nom">Pendents</span>
        <span class="targeta__valor">{{ fmtNum(dades.resum.pendents) }}</span>
        <small>{{ fmtPct(dades.resum.pct_pendents) }} de les meses</small>
      </li>
    </ul>
    <p class="ajuda">
      Una mesa «Comunicada» ja s’ha escrutat. El <strong>% d’escrutini</strong> es calcula com fan el Ministeri de l’Interior
      i la Junta Electoral Central: meses comunicades sobre el total. <strong>Fes clic a una mesa</strong> per veure’n la fitxa.
    </p>

    <form class="filtres" aria-label="Filtres de la taula de meses" @submit.prevent>
      <div class="camp">
        <label for="m-districte">Districte</label>
        <select id="m-districte" v-model="districte" @change="canviaDistricte">
          <option :value="null">Tots</option>
          <option v-for="d in districtes" :key="d" :value="d">{{ d }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="m-seccio">Secció</label>
        <select id="m-seccio" v-model="seccio" :disabled="districte === null" @change="mesaFiltre = null">
          <option :value="null">Totes</option>
          <option v-for="s in seccions" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="m-mesa">Mesa</label>
        <select id="m-mesa" v-model="mesaFiltre" :disabled="seccio === null">
          <option :value="null">Totes</option>
          <option v-for="m in meses" :key="m.id" :value="m.id">{{ m.letra }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="m-oberta">Mesa oberta</label>
        <select id="m-oberta" v-model="oberta" :disabled="!conv.participacio.visible">
          <option value="totes">Totes</option>
          <option value="si">Sí</option>
          <option value="no">No</option>
        </select>
      </div>
      <div class="camp">
        <label for="m-estat">Mesa comunicada</label>
        <select id="m-estat" v-model="estat" :disabled="!conv.escrutini.visible">
          <option value="totes">Totes</option>
          <option value="escrutades">Sí (escrutada)</option>
          <option value="pendents">No (pendent)</option>
        </select>
      </div>
    </form>

    <section class="totals card" aria-labelledby="titol-totals">
      <h3 id="titol-totals" class="totals__titol">
        Totals {{ filtrat ? 'de les meses filtrades' : 'del municipi' }} <span class="totals__compte">· {{ files.length }} meses</span>
      </h3>
      <ul v-if="conv.participacio.visible || conv.escrutini.visible" class="totals__avancos">
        <template v-if="conv.participacio.visible">
          <li v-for="a in totalsAvancos" :key="a.clau" class="total-avanc">
            <span class="total-avanc__nom">{{ a.nom }}<template v-if="a.hora"> · {{ a.hora }}</template></span>
            <span class="total-avanc__xifres">
              <strong class="total-avanc__votants">{{ fmtNum(a.votants) }}</strong>
              <span class="total-avanc__pct">{{ fmtPct(a.pct) }}</span>
            </span>
            <small>votants · {{ a.informades }} de {{ files.length }} meses informades</small>
          </li>
        </template>
        <li v-if="conv.escrutini.visible" class="total-avanc total-avanc--final">
          <span class="total-avanc__nom">Final · escrutini</span>
          <span class="total-avanc__xifres">
            <strong class="total-avanc__votants">{{ fmtNum(totalFinal.votants) }}</strong>
            <span class="total-avanc__pct">{{ fmtPct(totalFinal.pct) }}</span>
          </span>
          <small>votants · {{ totalFinal.meses }} de {{ files.length }} meses escrutades</small>
        </li>
      </ul>
      <template v-if="conv.escrutini.visible">
        <h4 class="totals__subtitol">Vots per candidatura <span class="totals__compte">· % sobre els vots vàlids</span></h4>
        <ul v-if="totalFinal.meses" class="totals__partits">
          <li v-for="p in totalsPartits" :key="p.opcion_id" class="total-partit" :style="{ '--color-partit': p.color }"
            :aria-label="`${p.siglas}: ${fmtNum(p.votsSeleccio)} vots, ${fmtPct(p.pct)} dels vàlids`">
            <span class="total-partit__sigles" :title="p.nombre">{{ p.siglas }}</span>
            <strong class="total-partit__vots">{{ fmtNum(p.votsSeleccio) }}</strong>
            <span class="total-partit__pct">{{ fmtPct(p.pct) }}</span>
            <span class="total-partit__pista" aria-hidden="true">
              <span :style="{ width: `${(100 * p.votsSeleccio) / maxPartit}%` }"></span>
            </span>
          </li>
        </ul>
        <p v-else class="totals__buit">Cap mesa escrutada en aquesta selecció.</p>
      </template>
    </section>

    <div class="taula-contenidor taula-meses-contenidor">
      <table class="taula taula-meses">
        <caption>
          {{ files.length }} meses. Fes clic a una capçalera per ordenar i a una mesa per obrir-ne la fitxa.
        </caption>
        <thead>
          <tr>
            <th v-for="(c, i) in FIXES" :key="c.clau" scope="col" class="fixa num" :class="`fixa--${i}`" :aria-sort="ariaSort(c.clau)">
              <button type="button" class="ordena" @click="ordena(c.clau)">{{ c.nom }} <span class="fletxa" aria-hidden="true">{{ fletxa(c.clau) }}</span></button>
            </th>
            <th v-for="c in columnes" :key="c.clau" scope="col" :class="{ num: c.num }" :aria-sort="ariaSort(c.clau)">
              <button type="button" class="ordena" @click="ordena(c.clau)">{{ c.nom }} <span class="fletxa" aria-hidden="true">{{ fletxa(c.clau) }}</span></button>
            </th>
            <th v-for="(p, i) in partits" :key="p.opcion_id" scope="col" class="num partit-col" :class="{ 'partit-col--primera': i === 0 }"
              :style="{ '--color-partit': p.color }" :aria-sort="ariaSort(`p${p.opcion_id}`)">
              <button type="button" class="ordena" :title="p.nombre" @click="ordena(`p${p.opcion_id}`)">
                {{ p.siglas }} <span class="fletxa" aria-hidden="true">{{ fletxa(`p${p.opcion_id}`) }}</span>
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="m in files" :key="m.id" class="fila-mesa" @click="obre(m)">
            <td class="fixa fixa--0 num">{{ m.distrito }}</td>
            <td class="fixa fixa--1 num">{{ m.seccion }}</td>
            <th scope="row" class="fixa fixa--2">
              <button type="button" class="obre-mesa" :aria-label="`Obre la fitxa de la mesa ${m.distrito}-${m.seccion}-${m.letra}`" @click.stop="obre(m)">
                {{ m.letra }}
              </button>
            </th>
            <template v-for="c in columnes" :key="c.clau">
              <td v-if="c.clau === 'comunicada'">
                <span v-if="m.comunicada === true" class="etiqueta etiqueta--ok">Escrutada</span>
                <span v-else-if="m.comunicada === false" class="etiqueta etiqueta--pendent">Pendent</span>
                <span v-else>—</span>
              </td>
              <td v-else-if="c.clau === 'oberta'">
                <span v-if="m.oberta === true" class="etiqueta etiqueta--oberta">Sí</span>
                <span v-else-if="m.oberta === false" class="etiqueta">No</span>
                <span v-else>—</span>
              </td>
              <td v-else :class="{ num: c.num }">{{ cel(m, c.clau) }}</td>
            </template>
            <td v-for="(p, i) in partits" :key="p.opcion_id" class="num partit-col" :class="{
              'partit-col--primera': i === 0,
              'partit-col--guanya': guanyador(m) === p.opcion_id,
            }" :style="{ '--color-partit': p.color }">
              {{ fmtNum(vots(m, p.opcion_id)) }}
            </td>
          </tr>
          <tr v-if="!files.length">
            <td :colspan="3 + columnes.length + partits.length" class="buit">Cap mesa coincideix amb els filtres.</td>
          </tr>
        </tbody>
        <tfoot v-if="files.length">
          <tr>
            <th scope="row" colspan="3" class="fixa fixa--0 fixa--peu">Total · {{ files.length }} meses</th>
            <td v-for="c in columnes" :key="c.clau" :class="{ num: c.num, 'peu-avanc': c.clau.startsWith('avance') }">
              <span class="peu__total">{{ totalCol(c.clau) }}</span>
              <small v-if="pctPeu(c.clau)" class="peu__pct">{{ pctPeu(c.clau) }}</small>
            </td>
            <td v-for="(p, i) in partits" :key="p.opcion_id" class="num partit-col peu-partit" :class="{ 'partit-col--primera': i === 0 }"
              :style="{ '--color-partit': p.color }">
              <span class="peu__total">{{ totalPartit(p.opcion_id) }}</span>
              <small v-if="pctPartitPeu(p.opcion_id)" class="peu__pct">{{ pctPartitPeu(p.opcion_id) }}</small>
            </td>
          </tr>
        </tfoot>
      </table>
    </div>

    <FitxaMesa v-if="mesaOberta" :mesa="mesaOberta" :partits="partits" :conv="conv" :municipi="municipi"
      :posicio="index + 1" :total="files.length" @tanca="tanca" @anterior="mou(-1)" @seguent="mou(1)" />
  </section>
</template>

<style scoped>
.targetes {
  list-style: none;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
  gap: 0.6rem;
}
.targeta {
  display: grid;
  gap: 0.15rem;
}
.targeta__nom {
  font-size: 0.9rem;
  color: var(--color-text-muted);
}
.targeta__valor {
  font-size: 1.5rem;
  font-weight: 700;
}
.targeta--ok {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.targeta--pendent {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.filtres {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1rem;
  margin-bottom: 1rem;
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
.ordena {
  background: none;
  border: 0;
  padding: 0;
  font: inherit;
  font-weight: 700;
  color: inherit;
  cursor: pointer;
  white-space: nowrap;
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
.etiqueta {
  padding: 0.1rem 0.5rem;
  border-radius: 999px;
  font-size: 0.85rem;
  font-weight: 600;
  background: var(--color-bg);
}
.etiqueta--ok {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.etiqueta--oberta {
  background: #e8f0fb;
  color: #1f4e8a;
}
.etiqueta--pendent {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
/* Taula ampla: districte, secció i mesa queden fixos a l'esquerra en desplaçar-la. */
.taula-meses-contenidor {
  max-height: 75vh;
  overflow: auto;
}
.taula-meses td,
.taula-meses th {
  white-space: nowrap;
}
.taula-meses thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--color-white);
}
.fixa {
  position: sticky;
  z-index: 1;
  background: var(--color-white);
}
thead .fixa {
  z-index: 3;
}
.fixa--0 {
  left: 0;
  min-width: 5.5rem;
}
.fixa--1 {
  left: 5.5rem;
  min-width: 4.5rem;
}
.fixa--2 {
  left: 10rem;
  min-width: 4rem;
  box-shadow: 2px 0 0 var(--color-border);
}
.fixa--peu {
  box-shadow: 2px 0 0 var(--color-border);
}
.fila-mesa {
  cursor: pointer;
}
.fila-mesa:hover td,
.fila-mesa:hover th {
  background: color-mix(in srgb, var(--color-red-light) 60%, var(--color-white));
}
.obre-mesa {
  font: inherit;
  font-weight: 700;
  min-width: 2.2rem;
  padding: 0.1rem 0.5rem;
  border-radius: 999px;
  border: 1px solid var(--color-red-dark);
  background: var(--color-white);
  color: var(--color-red-dark);
  cursor: pointer;
}
.obre-mesa:hover,
.obre-mesa:focus-visible {
  background: var(--color-red);
  color: var(--color-white);
}
thead .partit-col {
  border-top: 5px solid var(--color-partit, transparent);
}
.partit-col--primera {
  border-left: 2px solid var(--color-border);
}
.partit-col--guanya {
  font-weight: 800;
  box-shadow: inset 0 -3px 0 var(--color-partit);
}
/* Peu destacat (sempre visible en desplaçar la taula), amb el % sota de cada total */
.taula-meses tfoot th,
.taula-meses tfoot td {
  position: sticky;
  bottom: 0;
  background: var(--color-red-light);
  font-weight: 700;
  font-size: 1.05rem;
  border-top: 3px solid var(--color-red-dark);
  vertical-align: top;
}
.taula-meses tfoot th {
  color: var(--color-red-dark);
}
.peu__total {
  display: block;
}
.peu__pct {
  display: block;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--color-text-muted);
}
.taula-meses tfoot .peu-avanc {
  background: color-mix(in srgb, var(--color-red-light) 70%, var(--color-pending-light));
}
.taula-meses tfoot .peu-partit {
  box-shadow: inset 0 3px 0 var(--color-partit);
}
.taula-meses tfoot .fixa {
  z-index: 3;
}
.buit {
  text-align: center;
  color: var(--color-text-muted);
}
/* Totals de la selecció */
.totals {
  margin-bottom: 1rem;
  padding: 1rem 1.25rem;
}
.totals__titol,
.totals__subtitol {
  margin: 0 0 0.6rem;
  color: var(--color-red-dark);
  font-size: 1rem;
}
.totals__subtitol {
  margin-top: 1rem;
  font-size: 0.95rem;
}
.totals__compte {
  font-weight: 400;
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.totals__avancos,
.totals__partits {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.5rem;
}
.totals__avancos {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr));
}
.total-avanc {
  display: grid;
  gap: 0.15rem;
  padding: 0.7rem 0.9rem;
  border-radius: 10px;
  border: 1px solid var(--color-border);
  border-left: 5px solid color-mix(in srgb, var(--color-red) 55%, white);
}
.total-avanc--final {
  border-left-color: var(--color-red-dark);
  background: var(--color-red-light);
}
.total-avanc__nom {
  font-weight: 600;
}
.total-avanc__xifres {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 0.25rem 0.6rem;
}
.total-avanc__votants {
  font-size: 1.6rem;
  line-height: 1.15;
}
.total-avanc__pct {
  font-weight: 700;
  color: var(--color-red-dark);
}
.total-avanc small,
.totals__buit {
  color: var(--color-text-muted);
}
.totals__partits {
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 9.5rem), 1fr));
}
.total-partit {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: baseline;
  gap: 0.1rem 0.4rem;
  padding: 0.55rem 0.75rem 0.6rem;
  border-radius: 10px;
  border: 1px solid var(--color-border);
  border-top: 5px solid var(--color-partit);
}
.total-partit__sigles {
  grid-column: 1 / -1;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.total-partit__vots {
  font-size: 1.3rem;
}
.total-partit__pct {
  font-weight: 600;
  color: var(--color-text-muted);
}
.total-partit__pista {
  grid-column: 1 / -1;
  height: 0.35rem;
  border-radius: 999px;
  background: var(--color-bg);
  overflow: hidden;
}
.total-partit__pista span {
  display: block;
  height: 100%;
  background: var(--color-partit);
}
</style>
