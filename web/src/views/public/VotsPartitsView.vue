<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Informació pública · Vots a partits. Com «Resultats» del portal eleccions
// (indicadors, % sobre vàlids segons la LOREG, taula i barres amb el color de cada partit), però sempre
// comparat amb una altra convocatòria del mateix tipus: per defecte, l'anterior.
// A les municipals, el repartiment de regidors (D'Hondt) de tot el municipi, i la columna Regidors.
import { computed, ref, watch } from 'vue'
import {
  fmtDif,
  fmtNum,
  fmtPct,
  fmtPp,
  publica,
  type FiltresResum,
  type Indicadors,
  type Territori,
  type VotsPartits,
} from '../../api/public'
import Avis from '../../components/Avis.vue'
import CapPublica from '../../components/public/CapPublica.vue'
import Consistori from '../../components/Consistori.vue'
import ComparativaVots from '../../components/public/ComparativaVots.vue'
import { useActualitzacio } from '../../composables/actualitzacio'
import { useOrdenacio } from '../../composables/ordenacio'
import BotonsDescarrega from '../../components/public/BotonsDescarrega.vue'
import { calorDiferencia } from '../../utils/calor'
import { textAmbit, type BlocExport, type Cela, type DocumentExport } from '../../utils/exportacio'
import { clauSigles, coincideix } from '../../utils/text'
import EnConstruccio from './EnConstruccio.vue'

const filtres = ref<FiltresResum>({ districte: null, seccio: null, mesa: null, collegi: null })
const referencia = ref<number | null>(null)
const territori = ref<Territori | null>(null)

async function carrega(): Promise<VotsPartits> {
  const c = await publica.actual()
  if (!territori.value) territori.value = await publica.territori(c.id)
  return publica.vots(c.id, filtres.value, referencia.value)
}
const { dades, error, senseConvocatoria, carregant, actualitza } = useActualitzacio(carrega)
watch([filtres, referencia], () => void actualitza(), { deep: true })

// ------------------------------------------------------------------ filtres encadenats
const districtes = computed(() => [...new Set(territori.value?.meses.map((m) => m.distrito) ?? [])].sort((a, b) => a - b))
const seccions = computed(() =>
  [...new Set(territori.value?.meses.filter((m) => m.distrito === filtres.value.districte).map((m) => m.seccion) ?? [])].sort(
    (a, b) => a - b,
  ),
)
const meses = computed(
  () => territori.value?.meses.filter((m) => m.distrito === filtres.value.districte && m.seccion === filtres.value.seccio) ?? [],
)
function canviaDistricte() {
  filtres.value.seccio = null
  filtres.value.mesa = null
}
function canviaSeccio() {
  filtres.value.mesa = null
}
const ambitFiltrat = computed(() => Object.values(filtres.value).some((v) => v !== null))
function netejaFiltres() {
  filtres.value = { districte: null, seccio: null, mesa: null, collegi: null }
}

// ------------------------------------------------------------------ dades
const ind = computed(() => dades.value?.indicadors ?? null)
const indRef = computed(() => dades.value?.indicadors_referencia ?? null)
const refConv = computed(() => dades.value?.referencia ?? null)
const refAny = computed(() => (refConv.value ? String(refConv.value.any) : ''))
/** The reference shown in the selector: the chosen one, or the default one the API picked. */
const refTriada = computed({
  get: () => referencia.value ?? refConv.value?.id ?? null,
  set: (v) => (referencia.value = v),
})
const parcial = computed(() => ind.value !== null && (ind.value.pct_escrutat_cens ?? 0) < 100)
const sensePartits = computed(() => (dades.value?.partits ?? []).every((p) => p.vots === 0))

interface Targeta {
  nom: string
  valor: string
  detall?: string
  abans?: string
  dif?: number | null
  difText?: string
  destacada?: boolean
}
const pctSobreValids = (v: number, i: Indicadors) => (i.vots_valids ? Math.round((10000 * v) / i.vots_valids) / 100 : null)
const pp = (a: number | null, b: number | null | undefined) =>
  a === null || b === null || b === undefined ? null : Math.round((a - b) * 100) / 100

// L'escrutat va a part i la resta s'agrupa en «Participació» (cens, participació i abstenció) i «Vots».
const escrutat = computed(() => {
  const i = ind.value
  if (!i) return null
  const e = dades.value?.convocatoria.escrutini
  const estat = e?.dades_de_prova
    ? 'Dades de prova'
    : e?.estat === 'TANCADA'
      ? 'Resultats definitius'
      : (i.pct_escrutat_cens ?? 0) < 100
        ? 'Escrutini en curs · resultats provisionals'
        : 'Escrutini complet · provisional fins al tancament'
  return { ...i, estat, definitiu: e?.estat === 'TANCADA' && !e.dades_de_prova }
})
const grups = computed<{ nom: string; clau: string; targetes: Targeta[] }[]>(() => {
  const i = ind.value
  if (!i) return []
  const r = indRef.value
  const comparacio = (abans: string, dif: number | null, difText: string) => (r ? { abans, dif, difText } : {})
  const difNum = (a: number, b: number | undefined) => (r && b !== undefined ? a - b : null)
  return [
    {
      nom: 'Participació',
      clau: 'participacio',
      targetes: [
        {
          nom: 'Cens', valor: fmtNum(i.cens), detall: 'electors',
          ...comparacio(fmtNum(r?.cens), difNum(i.cens, r?.cens), fmtDif(difNum(i.cens, r?.cens))),
        },
        {
          nom: 'Participació', valor: fmtPct(i.participacio), detall: `${fmtNum(i.total_vots)} votants`, destacada: true,
          ...comparacio(fmtPct(r?.participacio), pp(i.participacio, r?.participacio), fmtPp(pp(i.participacio, r?.participacio))),
        },
        {
          nom: 'Abstenció', valor: fmtPct(i.abstencio), detall: `${fmtNum(i.abstencio_vots)} electors`,
          ...comparacio(fmtPct(r?.abstencio), pp(i.abstencio, r?.abstencio), fmtPp(pp(i.abstencio, r?.abstencio))),
        },
      ],
    },
    {
      nom: 'Vots',
      clau: 'vots',
      targetes: [
        {
          nom: 'Vàlids', valor: fmtNum(i.vots_valids), detall: 'candidatures + blancs',
          ...comparacio(fmtNum(r?.vots_valids), difNum(i.vots_valids, r?.vots_valids), fmtDif(difNum(i.vots_valids, r?.vots_valids))),
        },
        {
          nom: 'A candidatures', valor: fmtNum(i.vots_candidatures), detall: `${fmtPct(pctSobreValids(i.vots_candidatures, i))} dels vàlids`,
          ...comparacio(
            fmtNum(r?.vots_candidatures),
            difNum(i.vots_candidatures, r?.vots_candidatures),
            fmtDif(difNum(i.vots_candidatures, r?.vots_candidatures)),
          ),
        },
        {
          nom: 'En blanc', valor: fmtNum(i.blancs), detall: `${fmtPct(pctSobreValids(i.blancs, i))} dels vàlids`,
          ...comparacio(
            `${fmtNum(r?.blancs)} (${fmtPct(r ? pctSobreValids(r.blancs, r) : null)})`,
            pp(pctSobreValids(i.blancs, i), r ? pctSobreValids(r.blancs, r) : null),
            fmtPp(pp(pctSobreValids(i.blancs, i), r ? pctSobreValids(r.blancs, r) : null)),
          ),
        },
        {
          nom: 'Nuls', valor: fmtNum(i.nuls), detall: `${fmtPct(i.total_vots ? Math.round((10000 * i.nuls) / i.total_vots) / 100 : null)} dels emesos`,
          ...comparacio(fmtNum(r?.nuls), difNum(i.nuls, r?.nuls), fmtDif(difNum(i.nuls, r?.nuls))),
        },
      ],
    },
  ]
})
/** A difference that rounds to 0 (as shown, with one decimal) counts as «equal», with no colour. */
const arrodonit = (v: number | null | undefined) => (v === null || v === undefined ? 0 : Math.round(v * 10) / 10)
const signe = (v: number | null | undefined) => (arrodonit(v) === 0 ? 'igual' : arrodonit(v) > 0 ? 'puja' : 'baixa')
const fletxaDif = (v: number | null | undefined) => (arrodonit(v) === 0 ? '=' : arrodonit(v) > 0 ? '▲' : '▼')

// ------------------------------------------------------------------ regidors
const consistori = computed(() => dades.value?.regidors ?? null)
const ambRegidorsRef = computed(() => !!dades.value?.regidors_referencia)
const regidorsAnteriors = computed<Record<number, number | null> | null>(() =>
  ambRegidorsRef.value
    ? Object.fromEntries((dades.value?.partits ?? []).map((p) => [p.opcion_id, p.anterior?.regidors ?? (p.anterior ? 0 : null)]))
    : null,
)

// ------------------------------------------------------------------ candidatures amb vots ara o abans
const partitsAmbVots = computed(() => (dades.value?.partits ?? []).filter((p) => p.vots > 0 || (p.anterior?.vots ?? 0) > 0))

// ------------------------------------------------------------------ guanys i pèrdues
const variacions = computed(() =>
  partitsAmbVots.value.filter((p) => p.dif_pp !== null).sort((a, b) => (b.dif_pp ?? 0) - (a.dif_pp ?? 0)),
)
const maxVariacio = computed(() => Math.max(1, ...variacions.value.map((p) => Math.abs(p.dif_pp ?? 0))))
const noves = computed(() => (refConv.value ? partitsAmbVots.value.filter((p) => !p.anterior && p.vots > 0) : []))
const desapareguts = computed(() => dades.value?.desapareguts ?? [])

// ------------------------------------------------------------------ taula (cerca i ordenació)
interface FilaTaula {
  clau: string
  siglas: string
  nombre: string
  color: string
  vots: number | null
  pct: number | null
  votsAnt: number | null
  pctAnt: number | null
  difVots: number | null
  difPp: number | null
  absent: boolean
  nova: boolean
  /** Siglas in the reference when they were different (equivalent parties). */
  abans: string | null
  regidors: number | null
  regidorsAnt: number | null
}
const cerca = ref('')
const ambAbsents = ref(true)
const files = computed<FilaTaula[]>(() => {
  const ara = (dades.value?.partits ?? []).map((p) => ({
    clau: `a${p.opcion_id}`,
    siglas: p.siglas,
    nombre: p.nombre,
    color: p.color,
    vots: p.vots,
    pct: p.pct_valids,
    votsAnt: p.anterior?.vots ?? null,
    pctAnt: p.anterior?.pct_valids ?? null,
    difVots: p.dif_vots,
    difPp: p.dif_pp,
    absent: false,
    nova: !!refConv.value && !p.anterior && p.vots > 0,
    abans: p.anterior && clauSigles(p.anterior.siglas) !== clauSigles(p.siglas) ? p.anterior.siglas : null,
    regidors: p.regidors,
    regidorsAnt: p.anterior?.regidors ?? null,
  }))
  const abans = ambAbsents.value
    ? desapareguts.value.map((p) => ({
        clau: `d${p.opcion_id}`,
        siglas: p.siglas,
        nombre: p.nombre,
        color: p.color,
        vots: null,
        pct: null,
        votsAnt: p.vots,
        pctAnt: p.pct_valids,
        difVots: null,
        difPp: null,
        absent: true,
        nova: false,
        abans: null,
        regidors: null,
        regidorsAnt: p.regidors,
      }))
    : []
  return [...ara, ...abans].filter((f) => coincideix(`${f.siglas} ${f.nombre}`, cerca.value))
})
type ClauTaula = 'siglas' | 'vots' | 'pct' | 'regidors' | 'votsAnt' | 'pctAnt' | 'regidorsAnt' | 'difVots' | 'difPp'
const ord = useOrdenacio<FilaTaula, ClauTaula>(
  files,
  {
    siglas: (f) => f.siglas,
    vots: (f) => f.vots,
    pct: (f) => f.pct,
    regidors: (f) => f.regidors,
    regidorsAnt: (f) => f.regidorsAnt,
    votsAnt: (f) => f.votsAnt,
    pctAnt: (f) => f.pctAnt,
    difVots: (f) => f.difVots,
    difPp: (f) => f.difPp,
  },
  'vots',
  (a, b) => (b.votsAnt ?? 0) - (a.votsAnt ?? 0),
  'desc',
)
const columnesTaula = computed(() => [
  { k: 'siglas' as const, nom: 'Candidatura', num: false },
  { k: 'vots' as const, nom: 'Vots', num: true },
  { k: 'pct' as const, nom: '% vàlids', num: true },
  ...(consistori.value ? [{ k: 'regidors' as const, nom: 'Regidors', num: true }] : []),
  ...(refConv.value
    ? [
        { k: 'votsAnt' as const, nom: `Vots ${refAny.value}`, num: true },
        { k: 'pctAnt' as const, nom: `% ${refAny.value}`, num: true },
        ...(consistori.value && ambRegidorsRef.value ? [{ k: 'regidorsAnt' as const, nom: `Reg. ${refAny.value}`, num: true }] : []),
        { k: 'difVots' as const, nom: 'Dif. vots', num: true },
        { k: 'difPp' as const, nom: 'Dif. punts', num: true },
      ]
    : []),
])
const fletxa = (aria: string) => (aria === 'ascending' ? '▲' : aria === 'descending' ? '▼' : '↕')

// ------------------------------------------------------------------ descàrrega CSV i PDF
const textAmbitTriat = () => {
  const f = filtres.value
  const mesa = territori.value?.meses.find((m) => m.id === f.mesa)
  const collegi = territori.value?.collegis.find((c) => c.id === f.collegi)
  return textAmbit([
    f.districte !== null && f.districte !== undefined ? `Districte ${f.districte}` : null,
    f.seccio !== null && f.seccio !== undefined ? `Secció ${f.seccio}` : null,
    mesa ? `Mesa ${mesa.letra}` : null,
    collegi ? `Col·legi ${collegi.nombre}` : null,
  ])
}
function documentVots(): DocumentExport | null {
  const d = dades.value
  const i = ind.value
  if (!d) return null
  const r = indRef.value
  const any = refAny.value
  const blocs: BlocExport[] = []
  if (i && escrutat.value) {
    const pv = (v: number, x: Indicadors) => pctSobreValids(v, x)
    const pe = (v: number, x: Indicadors) => (x.total_vots ? Math.round((10000 * v) / x.total_vots) / 100 : null)
    const fila = (grup: string, nom: string, ara: Cela, abans: Cela, dif: Cela): Cela[] =>
      r ? [grup, nom, ara, abans, dif] : [grup, nom, ara]
    const num = (v: number | null | undefined): Cela => ({ v, t: 'num' })
    const pct = (v: number | null | undefined): Cela => ({ v, t: 'pct' })
    const dpp = (v: number | null | undefined): Cela => ({ v, t: 'pp' })
    const dif = (a: number, b: number | undefined): Cela => ({ v: b === undefined ? null : a - b, t: 'dif' })
    blocs.push({
      titol: 'Indicadors',
      nota: r ? `Comparats amb ${refConv.value?.nombre}. Diferències en punts (pp) per als percentatges.` : undefined,
      columnes: [{ nom: 'Grup' }, { nom: 'Indicador' }, { nom: 'Valor', tipus: 'num' }, ...(r ? [{ nom: any, tipus: 'num' as const }, { nom: 'Diferència', tipus: 'num' as const }] : [])],
      files: [
        fila('Escrutini', 'Escrutat (% del cens)', pct(i.pct_escrutat_cens), pct(r?.pct_escrutat_cens), dpp(pp(i.pct_escrutat_cens, r?.pct_escrutat_cens))),
        fila('Escrutini', 'Meses escrutades', num(i.meses_escrutades), num(r?.meses_escrutades), dif(i.meses_escrutades, r?.meses_escrutades)),
        fila('Escrutini', 'Meses', num(i.meses), num(r?.meses), dif(i.meses, r?.meses)),
        fila('Participació', 'Cens', num(i.cens), num(r?.cens), dif(i.cens, r?.cens)),
        fila('Participació', 'Cens escrutat', num(i.cens_escrutat), num(r?.cens_escrutat), dif(i.cens_escrutat, r?.cens_escrutat)),
        fila('Participació', 'Participació (%)', pct(i.participacio), pct(r?.participacio), dpp(pp(i.participacio, r?.participacio))),
        fila('Participació', 'Votants', num(i.total_vots), num(r?.total_vots), dif(i.total_vots, r?.total_vots)),
        fila('Participació', 'Abstenció (%)', pct(i.abstencio), pct(r?.abstencio), dpp(pp(i.abstencio, r?.abstencio))),
        fila('Participació', 'Abstenció (electors)', num(i.abstencio_vots), num(r?.abstencio_vots), dif(i.abstencio_vots, r?.abstencio_vots)),
        fila('Vots', 'Vots vàlids', num(i.vots_valids), num(r?.vots_valids), dif(i.vots_valids, r?.vots_valids)),
        fila('Vots', 'Vots a candidatures', num(i.vots_candidatures), num(r?.vots_candidatures), dif(i.vots_candidatures, r?.vots_candidatures)),
        fila('Vots', 'En blanc', num(i.blancs), num(r?.blancs), dif(i.blancs, r?.blancs)),
        fila('Vots', 'En blanc (% dels vàlids)', pct(pv(i.blancs, i)), pct(r ? pv(r.blancs, r) : null), dpp(pp(pv(i.blancs, i), r ? pv(r.blancs, r) : null))),
        fila('Vots', 'Nuls', num(i.nuls), num(r?.nuls), dif(i.nuls, r?.nuls)),
        fila('Vots', 'Nuls (% dels emesos)', pct(pe(i.nuls, i)), pct(r ? pe(r.nuls, r) : null), dpp(pp(pe(i.nuls, i), r ? pe(r.nuls, r) : null))),
      ],
    })
  }
  const c = consistori.value
  if (i && c) {
    const ambRef = ambRegidorsRef.value
    blocs.push({
      titol: `Repartiment de regidors (${c.total})`,
      nota:
        `D'Hondt amb les meses escrutades (${fmtNum(c.meses_escrutades)} de ${fmtNum(c.meses)}). Barrera del ${fmtPct(c.llindar_pct)} dels vots vàlids. ` +
        `Majoria absoluta: ${c.majoria}.` +
        (c.provisional ? ' Provisional fins a l’última mesa.' : '') +
        (c.sorteig ? ` Pendent de sorteig: ${c.sorteig.regidors} regidor(s) entre ${c.sorteig.partits.join(', ')}.` : ''),
      columnes: [
        { nom: 'Candidatura' },
        { nom: 'Vots', tipus: 'num' },
        { nom: '% vàlids', tipus: 'pct' },
        { nom: 'Supera la barrera' },
        { nom: 'Regidors', tipus: 'num' },
        ...(ambRef ? [{ nom: `Regidors ${any}`, tipus: 'num' as const }] : []),
      ],
      files: c.partits.map((p) => [
        p.siglas,
        p.vots,
        p.pct_valids,
        p.supera_llindar ? 'Sí' : 'No',
        p.regidors,
        ...(ambRef ? [regidorsAnteriors.value?.[p.opcion_id] ?? null] : []),
      ]),
      colors: c.partits.map((p) => p.color),
      peu: [['Total', c.vots_valids, 100, '', c.assignats, ...(ambRef ? [d.regidors_referencia?.assignats ?? null] : [])]],
    })
  }
  if (i && !sensePartits.value) {
    const fs = ord.ordenades.value
    const cols = columnesTaula.value
    blocs.push({
      titol: 'Resultats per candidatura',
      nota:
        `Vots i % sobre els vots vàlids (LOREG) de les meses escrutades` +
        (refConv.value ? `, comparats amb ${refConv.value.nombre}` : '') +
        (cerca.value ? `. Cerca: «${cerca.value}»` : '') +
        '.',
      columnes: [
        { nom: 'Sigles' },
        { nom: 'Candidatura', nomesCsv: true },
        ...cols.slice(1).map((col) => ({
          nom: col.nom,
          tipus: col.k === 'pct' || col.k === 'pctAnt' ? ('pct' as const) : col.k === 'difVots' ? ('dif' as const) : col.k === 'difPp' ? ('pp' as const) : ('num' as const),
        })),
        ...(refConv.value ? [{ nom: `Sigles ${any}` }, { nom: 'Observacions' }] : []),
      ],
      files: fs.map((f) => [
        f.siglas,
        f.nombre,
        ...cols.slice(1).map((col) => f[col.k] as number | null),
        ...(refConv.value ? [f.abans ?? '', f.nova ? 'Nova' : f.absent ? 'No es presenta' : ''] : []),
      ]),
      colors: fs.map((f) => f.color),
      peu: [
        [
          'Vots vàlids',
          '',
          ...cols.slice(1).map((col): Cela =>
            col.k === 'vots'
              ? i.vots_valids
              : col.k === 'pct'
                ? 100
                : col.k === 'regidors'
                  ? (c?.assignats ?? null)
                  : col.k === 'votsAnt'
                    ? (r?.vots_valids ?? null)
                    : col.k === 'pctAnt'
                      ? (r ? 100 : null)
                      : col.k === 'regidorsAnt'
                        ? (d.regidors_referencia?.assignats ?? null)
                        : col.k === 'difVots'
                          ? (r ? i.vots_valids - r.vots_valids : null)
                          : null,
          ),
          ...(refConv.value ? ['', ''] : []),
        ],
      ],
    })
  }
  const avisos: string[] = []
  const e = d.convocatoria.escrutini
  if (e.dades_de_prova) avisos.push('DADES DE PROVA: l’escrutini està en proves. No són resultats reals.')
  if (!i) avisos.push('Els resultats de l’escrutini encara no són públics.')
  else if (parcial.value) avisos.push(`Escrutini parcial (${fmtPct(i.pct_escrutat_cens)} del cens): els vots encara creixeran.`)
  if (d.ambit_equivalent === false) avisos.push(`Aquest àmbit no existeix a ${refConv.value?.nombre}: no es pot comparar.`)
  return {
    apartat: 'Vots a partits',
    fitxer: 'vots',
    convocatoria: d.convocatoria,
    context: [
      ['Àmbit', textAmbitTriat()],
      ['Comparada amb', refConv.value ? `${refConv.value.nombre} (${refConv.value.any})` : 'Cap'],
      ['Escrutini', escrutat.value?.estat ?? '—'],
    ],
    avisos,
    actualitzat: d.convocatoria.actualitzat,
    blocs,
  }
}
</script>

<template>
  <EnConstruccio v-if="senseConvocatoria" />
  <p v-else-if="!dades && carregant">Carregant…</p>
  <Avis v-else-if="!dades && error">{{ error }}</Avis>
  <section v-else-if="dades" aria-labelledby="titol-vots">
    <CapPublica :conv="dades.convocatoria" :carregant="carregant" :error="error" @actualitza="actualitza">
      <template #eines><BotonsDescarrega :document="documentVots" /></template>
    </CapPublica>

    <form class="filtres card" aria-label="Àmbit i comparació" @submit.prevent>
      <div class="camp camp--referencia">
        <label for="v-referencia">Compara amb</label>
        <select id="v-referencia" v-model="refTriada" :disabled="!dades.referencies.length">
          <option v-if="!dades.referencies.length" :value="null">No hi ha cap altra convocatòria {{ dades.convocatoria.tipus }}</option>
          <option v-for="r in dades.referencies" :key="r.id" :value="r.id">{{ r.nombre }} · {{ r.any }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="v-districte">Districte</label>
        <select id="v-districte" v-model="filtres.districte" @change="canviaDistricte">
          <option :value="null">Tot el municipi</option>
          <option v-for="d in districtes" :key="d" :value="d">{{ d }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="v-seccio">Secció</label>
        <select id="v-seccio" v-model="filtres.seccio" :disabled="filtres.districte === null" @change="canviaSeccio">
          <option :value="null">Totes</option>
          <option v-for="s in seccions" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="v-mesa">Mesa</label>
        <select id="v-mesa" v-model="filtres.mesa" :disabled="filtres.seccio === null">
          <option :value="null">Totes</option>
          <option v-for="m in meses" :key="m.id" :value="m.id">{{ m.letra }}</option>
        </select>
      </div>
      <div class="camp">
        <label for="v-collegi">Col·legi</label>
        <select id="v-collegi" v-model="filtres.collegi">
          <option :value="null">Tots</option>
          <option v-for="c in territori?.collegis ?? []" :key="c.id" :value="c.id">{{ c.nombre }}</option>
        </select>
      </div>
      <button v-if="ambitFiltrat" type="button" class="boto-net" @click="netejaFiltres">Tot el municipi</button>
    </form>

    <Avis v-if="!ind" tipus="avis">Els resultats de l’escrutini encara no són públics.</Avis>
    <template v-else>
      <Avis v-if="dades.ambit_equivalent === false" tipus="avis">
        Aquest àmbit no existeix a {{ refConv?.nombre }} (les seccions, les meses o els col·legis han canviat): no es pot comparar.
      </Avis>
      <p v-if="parcial" class="nota nota--parcial" role="note">
        Escrutini parcial ({{ fmtPct(ind.pct_escrutat_cens) }} del cens): els vots de l’actual encara creixeran. Per comparar,
        fixa’t sobretot en els percentatges.
      </p>

      <h2 id="titol-vots" class="subtitol">
        Indicadors<template v-if="refConv"> <span class="subtitol__comp">comparats amb {{ refConv.nombre }}</span></template>
      </h2>
      <!-- Tres grups alineats en una quadrícula de 4 columnes: l'escrutini (diferenciat), la participació i els vots -->
      <div class="indicadors">
        <section v-if="escrutat" class="grup grup--escrutini" aria-labelledby="grup-escrutini">
          <h3 id="grup-escrutini" class="grup__titol">Escrutini</h3>
          <div class="escrutat" :class="{ 'escrutat--definitiu': escrutat.definitiu }">
            <span class="targeta__nom">Escrutat</span>
            <span class="escrutat__valor">{{ fmtPct(escrutat.pct_escrutat_cens) }} <small>del cens</small></span>
            <span class="escrutat__pista" role="img" :aria-label="`Escrutat ${fmtPct(escrutat.pct_escrutat_cens)} del cens`">
              <span class="escrutat__omplert" :style="{ width: `${Math.min(100, escrutat.pct_escrutat_cens ?? 0)}%` }"></span>
            </span>
            <small class="escrutat__detall">
              <strong>{{ fmtNum(escrutat.meses_escrutades) }}</strong> de {{ fmtNum(escrutat.meses) }} meses ·
              <strong>{{ fmtNum(escrutat.cens_escrutat) }}</strong> electors
            </small>
            <span class="escrutat__estat">{{ escrutat.estat }}</span>
          </div>
        </section>
        <section v-for="g in grups" :key="g.nom" class="grup" :class="`grup--${g.clau}`" :aria-labelledby="`grup-${g.clau}`">
          <h3 :id="`grup-${g.clau}`" class="grup__titol">{{ g.nom }}</h3>
          <ul class="targetes" :style="{ '--n': g.targetes.length }">
            <li v-for="t in g.targetes" :key="t.nom" class="card targeta" :class="{ 'targeta--destacada': t.destacada }">
              <span class="targeta__nom">{{ t.nom }}</span>
              <span class="targeta__valor">{{ t.valor }}</span>
              <small class="targeta__detall">{{ t.detall ?? '\u00a0' }}</small>
              <span v-if="t.abans !== undefined" class="targeta__comp">
                <span>{{ refAny }}: {{ t.abans }}</span>
                <span class="dif" :class="`dif--${signe(t.dif)}`">
                  <span aria-hidden="true">{{ fletxaDif(t.dif) }}</span> {{ t.difText }}
                </span>
              </span>
            </li>
          </ul>
        </section>
      </div>

      <details class="loreg card">
        <summary>Base del % de cada candidatura (LOREG)</summary>
        <p>
          El % de cada candidatura es calcula, segons la Llei Orgànica del Règim Electoral General (LOREG), sobre els
          <strong>vots vàlids</strong> (vots a candidatures + vots en blanc), no sobre el total de vots emesos. Per això el
          vot en blanc abaixa lleugerament el % de tots els partits i el vot nul no els afecta. Les diferències es donen en
          <strong>punts</strong> (pp): 30 % → 32 % és +2 pp.
        </p>
      </details>

      <Consistori v-if="consistori" :dades="consistori" :anteriors="regidorsAnteriors" :referencia="refAny || null" />
      <p v-else-if="dades.convocatoria.amb_regidors && ambitFiltrat" class="nota" role="note">
        El repartiment de regidors es calcula sobre tot el municipi (els districtes i les seccions no són circumscripcions):
        <button type="button" class="enllac" @click="netejaFiltres">mostra tot el municipi</button>.
      </p>

      <Avis v-if="sensePartits" tipus="avis">Encara no hi ha cap mesa escrutada en aquest àmbit.</Avis>
      <template v-else>
        <section class="card bloc" aria-labelledby="titol-ara-abans">
          <h2 id="titol-ara-abans" class="subtitol subtitol--card">Vots per candidatura</h2>
          <p class="nota">% sobre els vots vàlids<template v-if="refConv">, comparat amb {{ refConv.nombre }}</template>.</p>
          <ComparativaVots :partits="dades.partits" :actual="String(new Date(dades.convocatoria.fecha).getFullYear())"
            :referencia="refConv ? refAny : null" />
        </section>

        <div class="dues-columnes">
          <section v-if="refConv" class="card" aria-labelledby="titol-variacio">
            <h2 id="titol-variacio" class="subtitol subtitol--card">Guanys i pèrdues</h2>
            <p class="nota">Diferència en punts respecte de {{ refConv.nombre }}.</p>
            <ul class="variacio" role="list">
              <li v-for="p in variacions" :key="p.opcion_id" class="variacio__fila" role="img"
                :aria-label="`${p.siglas}: ${fmtPp(p.dif_pp)} (${fmtDif(p.dif_vots)} vots)`">
                <span class="variacio__sigles">{{ p.siglas }}</span>
                <span class="variacio__eix">
                  <span class="variacio__meitat variacio__meitat--neg">
                    <span v-if="(p.dif_pp ?? 0) < 0" class="variacio__barra variacio__barra--baixa"
                      :style="{ width: `${(100 * Math.abs(p.dif_pp ?? 0)) / maxVariacio}%` }"></span>
                  </span>
                  <span class="variacio__meitat">
                    <span v-if="(p.dif_pp ?? 0) > 0" class="variacio__barra variacio__barra--puja"
                      :style="{ width: `${(100 * (p.dif_pp ?? 0)) / maxVariacio}%` }"></span>
                  </span>
                </span>
                <span class="variacio__valor dif" :class="`dif--${signe(p.dif_pp)}`">{{ fmtPp(p.dif_pp) }}</span>
              </li>
            </ul>
            <p v-if="noves.length" class="xips-linia">
              <strong>Noves:</strong>
              <span v-for="p in noves" :key="p.opcion_id" class="xip-partit"><i class="mostra-partit" :style="{ background: p.color }"></i>{{ p.siglas }} {{ fmtPct(p.pct_valids) }}</span>
            </p>
            <p v-if="desapareguts.length" class="xips-linia">
              <strong>No es presenten:</strong>
              <span v-for="p in desapareguts" :key="p.opcion_id" class="xip-partit"><i class="mostra-partit" :style="{ background: p.color }"></i>{{ p.siglas }} {{ fmtPct(p.pct_valids) }} el {{ refAny }}</span>
            </p>
          </section>
        </div>

        <section class="card" aria-labelledby="titol-taula-vots">
          <div class="taula-cap">
            <h2 id="titol-taula-vots" class="subtitol subtitol--card">Resultats per candidatura</h2>
            <div class="taula-eines">
              <label class="cerca">
                <span class="sr-only">Cerca una candidatura</span>
                <input v-model="cerca" type="search" placeholder="Cerca candidatura…" />
              </label>
              <label v-if="desapareguts.length" class="interruptor">
                <input v-model="ambAbsents" type="checkbox" /> Inclou les que no es presenten ara
              </label>
            </div>
          </div>
          <div class="taula-contenidor">
            <table class="taula taula-vots">
              <caption>
                Vots i % sobre els vots vàlids de les meses escrutades<template v-if="refConv">, comparats amb {{ refConv.nombre }}</template>.
                Fes clic a una capçalera per ordenar.
              </caption>
              <thead>
                <tr>
                  <th v-for="c in columnesTaula" :key="c.k" scope="col" :class="{ num: c.num }" :aria-sort="ord.ariaSort(c.k)">
                    <button type="button" class="ordena" @click="ord.ordena(c.k)">{{ c.nom }} <span class="fletxa" aria-hidden="true">{{ fletxa(ord.ariaSort(c.k)) }}</span></button>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="f in ord.ordenades.value" :key="f.clau" :class="{ absent: f.absent }">
                  <th scope="row">
                    <span class="mostra-partit" :style="{ background: f.color }" aria-hidden="true"></span>
                    <abbr :title="f.nombre">{{ f.siglas }}</abbr>
                    <small v-if="f.abans" class="abans">abans {{ f.abans }}</small>
                    <span v-if="f.nova" class="etiqueta-nova">nova</span>
                    <span v-if="f.absent" class="etiqueta-absent">no es presenta</span>
                  </th>
                  <td class="num">{{ fmtNum(f.vots) }}</td>
                  <td class="num">
                    <span class="pct-amb-barra">
                      <span class="pct-amb-barra__barra" :style="{ width: `${f.pct ?? 0}%`, background: f.color }" aria-hidden="true"></span>
                      {{ fmtPct(f.pct) }}
                    </span>
                  </td>
                  <td v-if="consistori" class="num cela-regidors">
                    <strong v-if="f.regidors !== null">{{ f.regidors }}</strong><template v-else>—</template>
                  </td>
                  <template v-if="refConv">
                    <td class="num">{{ fmtNum(f.votsAnt) }}</td>
                    <td class="num">{{ fmtPct(f.pctAnt) }}</td>
                    <td v-if="consistori && ambRegidorsRef" class="num">{{ f.regidorsAnt ?? '—' }}</td>
                    <td class="num">{{ fmtDif(f.difVots) }}</td>
                    <td class="num dif-cela" :style="calorDiferencia(f.difPp)">{{ fmtPp(f.difPp) }}</td>
                  </template>
                </tr>
                <tr v-if="!ord.ordenades.value.length">
                  <td :colspan="columnesTaula.length" class="buit">Cap candidatura coincideix amb la cerca.</td>
                </tr>
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">Vots vàlids</th>
                  <td class="num">{{ fmtNum(ind.vots_valids) }}</td>
                  <td class="num">100 %</td>
                  <td v-if="consistori" class="num">{{ consistori.assignats }} / {{ consistori.total }}</td>
                  <template v-if="refConv">
                    <td class="num">{{ fmtNum(indRef?.vots_valids) }}</td>
                    <td class="num">{{ indRef ? '100 %' : '—' }}</td>
                    <td v-if="consistori && ambRegidorsRef" class="num">{{ dades.regidors_referencia?.assignats }}</td>
                    <td class="num">{{ fmtDif(indRef ? ind.vots_valids - indRef.vots_valids : null) }}</td>
                    <td class="num"></td>
                  </template>
                </tr>
              </tfoot>
            </table>
          </div>
        </section>
      </template>
    </template>
  </section>
</template>

<style scoped>
.filtres {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1rem;
  align-items: flex-end;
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
.camp select {
  min-width: 8rem;
  max-width: 100%;
}
.camp--referencia select {
  min-width: 16rem;
  font-weight: 600;
}
.enllac {
  border: 0;
  background: none;
  padding: 0;
  color: var(--color-red-dark);
  text-decoration: underline;
  font: inherit;
  cursor: pointer;
}
.cela-regidors strong {
  font-size: 1.05rem;
}
.boto-net {
  font: inherit;
  padding: 0.3rem 0.9rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
}
.nota {
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.nota--parcial {
  border-left: 4px solid var(--color-pending-dark);
  padding: 0.4rem 0.75rem;
  background: var(--color-white);
}
.subtitol__comp {
  margin-left: 0.5rem;
  font-weight: 400;
  font-size: 0.9rem;
  color: var(--color-text-muted);
}
.subtitol--card {
  margin-top: 0;
}
/* Indicadors agrupats en una quadrícula de 4 columnes perquè totes les targetes tinguin la mateixa
   amplada i quedin alineades: fila 1, Escrutini (1) i Participació (3); fila 2, Vots (4). */
.indicadors {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1rem 0.75rem;
  margin-bottom: 0.5rem;
}
.grup {
  display: grid;
  grid-template-rows: auto 1fr;
  gap: 0.4rem;
}
.grup--participacio {
  grid-column: span 3;
}
.grup--vots {
  grid-column: 1 / -1;
}
.grup__titol {
  margin: 0;
  padding-bottom: 0.25rem;
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--color-text-muted);
  border-bottom: 2px solid var(--color-border);
}
.grup--participacio .grup__titol {
  color: var(--color-red-dark);
  border-bottom-color: var(--color-red);
}
.grup--vots .grup__titol {
  color: var(--color-text);
  border-bottom-color: var(--color-text-muted);
}
.targetes {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(var(--n, 4), minmax(0, 1fr));
  gap: 0.75rem;
}
/* l'escrutat: targeta diferenciada (fons de color, barra de progrés i estat) */
.escrutat {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  padding: 0.9rem 1rem;
  border-radius: var(--radius);
  border: 1px solid color-mix(in srgb, var(--color-pending-dark) 35%, transparent);
  border-left: 6px solid var(--color-pending-dark);
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
.escrutat--definitiu {
  border-color: color-mix(in srgb, var(--color-ok-dark) 35%, transparent);
  border-left-color: var(--color-ok-dark);
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.escrutat .targeta__nom {
  color: var(--color-text);
}
.escrutat__valor {
  font-size: 1.5rem;
  font-weight: 800;
}
.escrutat__valor small {
  font-size: 0.85rem;
  font-weight: 600;
}
.escrutat__pista {
  display: block;
  height: 0.55rem;
  border-radius: 999px;
  background: var(--color-white);
  border: 1px solid rgb(0 0 0 / 0.08);
  overflow: hidden;
}
.escrutat__omplert {
  display: block;
  height: 100%;
  background: currentColor;
}
.escrutat__detall {
  color: var(--color-text);
}
.escrutat__estat {
  margin-top: auto;
  align-self: flex-start;
  font-weight: 700;
  font-size: 0.85rem;
  padding: 0.2rem 0.7rem;
  border-radius: 999px;
  background: var(--color-white);
}
.targeta {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
  padding: 0.9rem 1rem;
}
.targeta__nom {
  font-weight: 600;
}
.targeta__valor {
  font-size: 1.5rem;
  font-weight: 700;
}
.targeta--destacada .targeta__valor {
  color: var(--color-red-dark);
}
.targeta small {
  color: var(--color-text-muted);
}
.targeta__comp {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.1rem 0.4rem;
  margin-top: auto;
  padding-top: 0.35rem;
  border-top: 1px dashed var(--color-border);
  font-size: 0.85rem;
  color: var(--color-text-muted);
}
.dif {
  font-weight: 700;
  white-space: nowrap;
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
.loreg {
  margin: 0.75rem 0 1rem;
}
.loreg summary {
  cursor: pointer;
  font-weight: 600;
}
.loreg p {
  margin: 0.5rem 0 0;
}
.dues-columnes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr));
  gap: 1rem;
  margin-bottom: 1rem;
}
.mostra-partit {
  display: inline-block;
  width: 0.7rem;
  height: 0.7rem;
  border-radius: 50%;
  margin-right: 0.35rem;
  vertical-align: 0;
  border: 1px solid rgb(0 0 0 / 0.15);
}
.etiqueta-nova,
.etiqueta-absent {
  font-size: 0.75rem;
  font-weight: 700;
  padding: 0 0.4rem;
  border-radius: 999px;
  margin-left: 0.3rem;
}
.etiqueta-nova {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.etiqueta-absent {
  background: var(--color-bg);
  color: var(--color-text-muted);
  border: 1px solid var(--color-border);
}
.variacio {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.35rem;
}
.variacio__fila {
  display: grid;
  grid-template-columns: 7.5rem 1fr 5.5rem;
  align-items: center;
  gap: 0.5rem;
}
.variacio__sigles {
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.variacio__eix {
  display: grid;
  grid-template-columns: 1fr 1fr;
  height: 1.1rem;
}
.variacio__meitat {
  position: relative;
}
.variacio__meitat--neg {
  border-right: 2px solid var(--color-text-muted);
}
.variacio__barra {
  position: absolute;
  top: 0;
  bottom: 0;
  border-radius: 2px;
}
.variacio__barra--puja {
  left: 0;
  background: #1e7e34;
}
.variacio__barra--baixa {
  right: 0;
  background: #da291c;
}
.variacio__valor {
  text-align: right;
}
.xips-linia {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  align-items: center;
  margin: 0.75rem 0 0;
  font-size: 0.9rem;
}
.xip-partit {
  padding: 0.1rem 0.55rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
}
.taula-cap {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
}
.taula-eines {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
  align-items: center;
}
.cerca input {
  font: inherit;
  padding: 0.3rem 0.7rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  min-width: 14rem;
}
.interruptor {
  font-size: 0.9rem;
  display: inline-flex;
  gap: 0.35rem;
  align-items: center;
}
.interruptor input {
  accent-color: var(--color-red);
}
.taula-vots tr.absent th,
.taula-vots tr.absent td {
  color: var(--color-text-muted);
}
.taula-vots abbr {
  text-decoration: none;
  font-weight: 700;
}
.pct-amb-barra {
  position: relative;
  display: inline-block;
  min-width: 7rem;
  text-align: right;
  padding: 0 0.2rem;
}
.pct-amb-barra__barra {
  position: absolute;
  left: 0;
  bottom: -0.15rem;
  height: 0.2rem;
  border-radius: 2px;
  opacity: 0.85;
  max-width: 100%;
}
.abans {
  margin-left: 0.35rem;
  color: var(--color-text-muted);
  font-weight: 400;
}
.bloc {
  margin-bottom: 1rem;
}
.dif-cela {
  font-weight: 700;
}
.buit {
  text-align: center;
  color: var(--color-text-muted);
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
.taula tfoot th,
.taula tfoot td {
  font-weight: 700;
  border-top: 2px solid var(--color-text-muted);
}
@media (max-width: 760px) {
  .indicadors {
    grid-template-columns: 1fr;
  }
  .grup--participacio,
  .grup--vots {
    grid-column: auto;
  }
  .targetes {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 560px) {
  .variacio__fila {
    grid-template-columns: 5rem 1fr 6rem;
  }
}
</style>
