<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  codiMesa,
  convocatories,
  estatDe,
  ETIQUETA_ESTAT,
  ETIQUETA_MODUL,
  MODUL_PROCES,
  MODULS,
  type AmbitIni,
  type ConvocatoriaDetall,
  type Modul,
  type Mesa,
  type Proces,
  type ResultatInicialitzacio,
  type ResumInicialitzacio,
} from '../../api/admin'
import { confirma, useAccio } from '../../composables/accio'
import Avis from '../Avis.vue'

const props = defineProps<{ convocatoria: ConvocatoriaDetall; meses: Mesa[] }>()
const emit = defineEmits<{ fet: [] }>()

// each process only touches the fields of its module and follows its state.
const PROCESSOS: { id: Proces; nom: string; descripcio: string }[] = [
  {
    id: 'INI-1',
    nom: 'Escrutini',
    descripcio: 'Total de l’escrutini: vots, blancs, nuls i total a 0; meses sense escrutar. No toca la participació.',
  },
  { id: 'INI-2', nom: 'Avanços', descripcio: 'Participació: avanços 1, 2 i 3 a 0. Conserva l’obertura i l’escrutini.' },
  { id: 'INI-3', nom: 'Obertura de meses', descripcio: 'Participació: totes les meses tancades. Conserva avanços i escrutini.' },
  {
    id: 'INI-4',
    nom: 'Total',
    descripcio: 'Tot el mòdul triat a 0 (o els dos). Conserva meses, cens i partits. Cal per obrir un mòdul.',
  },
  { id: 'INI-5', nom: 'Una mesa', descripcio: 'Com la total del mòdul triat, però només en una mesa.' },
]
const AMBITS: { id: AmbitIni; nom: string }[] = [
  { id: 'tots', nom: 'Els dos mòduls' },
  { id: 'participacio', nom: 'Només participació' },
  { id: 'escrutini', nom: 'Només escrutini' },
]
const ETIQUETES: Record<string, string> = {
  votos: 'Vots',
  blancos: 'Blancs',
  nulos: 'Nuls',
  total_votos: 'Total de vots',
  comunicadas: 'Meses escrutades',
  avance1: 'Avanç 1',
  avance2: 'Avanç 2',
  avance3: 'Avanç 3',
  abiertas: 'Meses obertes',
}

const proces = ref<Proces>('INI-4')
const ambit = ref<AmbitIni>('tots')
const mesaId = ref<number | null>(null)
const resum = ref<ResumInicialitzacio | null>(null)
const resultat = ref<ResultatInicialitzacio | null>(null)
const { enCurs, error, executa } = useAccio()

const triaAmbit = (p: Proces) => MODUL_PROCES[p] === null
const modulsDe = (p: Proces): Modul[] => {
  const a = MODUL_PROCES[p] ?? ambit.value
  return a === 'tots' ? MODULS : [a]
}
const esTotal = (p: Proces) => p === 'INI-1' || p === 'INI-4'
const estat = (m: Modul) => estatDe(props.convocatoria, m)
const permes = (p: Proces) =>
  modulsDe(p).every((m) => estat(m) !== 'TANCADA' && (estat(m) !== 'OBERTA' || p === 'INI-5' || esTotal(p)))
const oberts = computed(() => modulsDe(proces.value).filter((m) => estat(m) === 'OBERTA'))
const calMotiu = computed(() => oberts.value.length > 0 && proces.value === 'INI-5')
const calDoble = computed(() => oberts.value.length > 0 && esTotal(proces.value))
const noms = (ms: Modul[]) => ms.map((m) => ETIQUETA_MODUL[m].toLowerCase()).join(' i ')
const nomsOberts = computed(() => noms(oberts.value))
const totsTancats = computed(() => MODULS.every((m) => estat(m) === 'TANCADA'))
const pot = computed(() => !!resum.value && (proces.value !== 'INI-5' || mesaId.value !== null))

async function carregaResum() {
  resum.value = null
  resultat.value = null
  if (!permes(proces.value) || (proces.value === 'INI-5' && !mesaId.value)) return
  resum.value = await executa(() =>
    convocatories.resumInicialitzacio(
      props.convocatoria.id,
      proces.value,
      proces.value === 'INI-5' ? mesaId.value : null,
      triaAmbit(proces.value) ? ambit.value : null,
    ),
  )
}

watch([proces, ambit, mesaId], carregaResum, { immediate: true })

async function executaProces() {
  const rs = resum.value
  if (!rs) return
  const p = PROCESSOS.find((x) => x.id === proces.value)!
  const mesa = proces.value === 'INI-5' ? props.meses.find((m) => m.id === mesaId.value) : null
  const resposta = await confirma({
    titol: `Inicialitzar ${p.id} · ${p.nom}`,
    missatge: `Es posaran a zero les dades de ${noms(modulsDe(proces.value))}${mesa ? ` de la mesa ${codiMesa(mesa)}` : ''} (${rs.meses} meses, ${rs.meses_amb_dades} amb dades). No es pot desfer.`,
    detall: Object.entries(rs.a_zero).map(([k, v]) => `${ETIQUETES[k] ?? k}: ${v}`),
    codi: props.convocatoria.codigo,
    motiu: calMotiu.value ? 'obligatori' : undefined,
    marca: calDoble.value
      ? `Entenc que s’esborraran les dades reals i el mòdul de ${nomsOberts.value} tornarà a PROVES.`
      : undefined,
    boto: `Inicialitza (${p.id})`,
    perill: true,
  })
  if (!resposta) return
  const r = await executa(() =>
    convocatories.inicialitza(props.convocatoria.id, proces.value, {
      codi_confirmacio: props.convocatoria.codigo,
      motivo: resposta.motiu || null,
      doble_confirmacio: calDoble.value,
      mesa_id: proces.value === 'INI-5' ? mesaId.value : null,
      modul: triaAmbit(proces.value) ? ambit.value : null,
    }),
  )
  if (r) {
    resultat.value = r
    emit('fet')
  }
}
</script>

<template>
  <div>
    <p class="estats">
      <span v-for="m in MODULS" :key="m">
        {{ ETIQUETA_MODUL[m] }}:
        <span class="insignia" :class="`insignia--${estat(m)}`">{{ ETIQUETA_ESTAT[estat(m)] }}</span>
      </span>
    </p>
    <Avis v-if="totsTancats" tipus="avis">Els dos mòduls estan tancats: no es poden inicialitzar.</Avis>
    <Avis v-else-if="oberts.length" tipus="avis">
      El mòdul de {{ nomsOberts }} està obert: només es pot
      inicialitzar una mesa (amb motiu) o tot el mòdul (amb doble confirmació; tornarà a PROVES).
    </Avis>

    <fieldset class="processos" :disabled="totsTancats">
      <legend>Procés</legend>
      <label v-for="p in PROCESSOS" :key="p.id" class="proces" :class="{ desactivat: !permes(p.id) }">
        <input v-model="proces" type="radio" name="proces" :value="p.id" :disabled="!permes(p.id)" />
        <span><strong>{{ p.id }} · {{ p.nom }}</strong><br /><small>{{ p.descripcio }}</small></span>
      </label>
    </fieldset>

    <fieldset v-if="triaAmbit(proces)" class="processos ambit">
      <legend>Mòdul</legend>
      <label v-for="a in AMBITS" :key="a.id" class="proces">
        <input v-model="ambit" type="radio" name="ambit" :value="a.id" />
        <span>{{ a.nom }}</span>
      </label>
    </fieldset>

    <div v-if="proces === 'INI-5'" class="camp mesa">
      <label for="ini-mesa">Mesa</label>
      <select id="ini-mesa" v-model="mesaId">
        <option :value="null">—</option>
        <option v-for="m in meses" :key="m.id" :value="m.id">{{ codiMesa(m) }}</option>
      </select>
    </div>

    <Avis v-if="error">{{ error }}</Avis>

    <template v-if="resum">
      <h3 class="subtitol">Què es posarà a zero</h3>
      <dl class="resum">
        <div><dt>Meses afectades</dt><dd>{{ resum.meses }}</dd></div>
        <div><dt>Meses amb dades</dt><dd>{{ resum.meses_amb_dades }}</dd></div>
        <div v-for="(v, k) in resum.a_zero" :key="k"><dt>{{ ETIQUETES[k] ?? k }}</dt><dd>{{ v }}</dd></div>
      </dl>

      <div class="barra">
        <button type="button" class="boto boto--perill" :disabled="!pot || enCurs" aria-haspopup="dialog" @click="executaProces">
          Inicialitza ({{ proces }})…
        </button>
      </div>
    </template>

    <Avis v-if="resultat" tipus="ok">
      {{ resultat.proces }} ({{ noms(resultat.moduls) }}) fet en
      {{ resultat.meses_afectades }} meses. Tots els comptadors afectats són a 0. Estats: participació
      {{ ETIQUETA_ESTAT[resultat.estats.participacio] }}, escrutini {{ ETIQUETA_ESTAT[resultat.estats.escrutini] }}.
    </Avis>
  </div>
</template>

<style scoped>
.processos {
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 0.75rem;
  display: grid;
  gap: 0.5rem;
}
.proces {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
  cursor: pointer;
}
.proces.desactivat {
  opacity: 0.55;
  cursor: not-allowed;
}
.ambit {
  margin-top: 0.75rem;
}
.estats {
  display: flex;
  gap: 1.25rem;
  flex-wrap: wrap;
  margin: 0 0 0.75rem;
}
.mesa {
  max-width: 220px;
  margin-top: 0.75rem;
}
</style>
