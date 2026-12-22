<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import { convocatories, type ParticipacioFitxerIn, type ResumParticipacioFitxer } from '../../api/admin'
import { confirma, useAccio } from '../../composables/accio'
import { desaText, llegeixBase64, llegeixText } from '../../utils/fitxer'
import Avis from '../Avis.vue'
import SelectorFitxer from '../SelectorFitxer.vue'

// Pas 7 · Participació de totes les meses des d'un CSV o Excel.
// Mateixa estructura que la pantalla de participació. Tot o res: primer es valida i després s'aplica.
const props = defineProps<{ convId: number; codi: string; numAvancos: number }>()
const emit = defineEmits<{ aplicat: [] }>()

const MAX_BYTES = 1024 * 1024
const cos = ref<ParticipacioFitxerIn | null>(null)
const hora = ref('09:00')
const resum = ref<ResumParticipacioFitxer | null>(null)
const errorFitxer = ref<string | null>(null)
const { enCurs, error, errorsDetall, executa } = useAccio()
const selector = ref<InstanceType<typeof SelectorFitxer> | null>(null)

const fmt = (n: number) => n.toLocaleString('ca')
const avancos = computed(() => (props.numAvancos === 3 ? [1, 2, 3] : [1, 2]) as (1 | 2 | 3)[])
const potAplicar = computed(() => !!resum.value && !resum.value.aplicat && !resum.value.total_errors && resum.value.meses > 0)

async function tria(fitxer: File | null) {
  resum.value = null
  errorFitxer.value = null
  cos.value = null
  if (!fitxer) return
  if (fitxer.size > MAX_BYTES) {
    errorFitxer.value = 'El fitxer és massa gran (màxim 1 MB).'
    return
  }
  const excel = /\.xlsx$/i.test(fitxer.name)
  if (/\.xls$/i.test(fitxer.name)) {
    errorFitxer.value = 'Els fitxers .xls antics no es poden llegir: desa’l com a .xlsx o .csv.'
    return
  }
  cos.value = excel
    ? { nom: fitxer.name, xlsx: await llegeixBase64(fitxer) }
    : { nom: fitxer.name, contingut: await llegeixText(fitxer) }
  await valida()
}

async function valida() {
  if (!cos.value) return
  const body = { ...cos.value, hora_constitucio: hora.value || undefined }
  resum.value = await executa(() => convocatories.importaParticipacio(props.convId, body, false))
}

async function aplica() {
  if (!cos.value || !resum.value) return
  const ok = await confirma({
    titol: 'Carregar la participació',
    missatge: `Se substituirà la participació de les ${fmt(resum.value.meses)} meses del fitxer (${fmt(resum.value.canviades)} amb canvis). Les meses que no hi surten no es toquen.`,
    detall: resum.value.avisos,
    boto: 'Aplica la participació',
  })
  if (!ok) return
  const body = { ...cos.value, hora_constitucio: hora.value || undefined }
  const r = await executa(() => convocatories.importaParticipacio(props.convId, body, true))
  if (r?.aplicat) {
    resum.value = r
    cos.value = null
    selector.value?.buida()
    emit('aplicat')
  }
}

function plantilla() {
  const cap = ['Districte', 'Secció', 'Mesa', 'Cens', 'Acta de constitució', 'Hora de constitució']
  for (const n of avancos.value) cap.push(`${['Primer', 'Segon', 'Tercer'][n - 1]} avanç`, `Hora ${['primer', 'segon', 'tercer'][n - 1]} avanç`)
  const fila = ['1', '1', 'A', '582', 'Sí', '', '327', '', '434', ''].slice(0, cap.length)
  desaText(`participacio-${props.codi}-plantilla.csv`, [cap.join(';'), fila.join(';')].join('\r\n') + '\r\n')
}
</script>

<template>
  <section class="card carrega" aria-labelledby="cp-titol">
    <h3 id="cp-titol" class="subtitol">Carregar la participació des d’un fitxer</h3>
    <p class="ajuda">
      CSV (separat per «;» o «,») o Excel <strong>.xlsx</strong> amb una fila per mesa, com la pantalla de participació:
      <strong>Districte, Secció, Mesa</strong> (obligatòries), <strong>Acta de constitució</strong> (Sí/No),
      <strong>Primer, Segon{{ numAvancos === 3 ? ', Tercer' : '' }} avanç</strong> i, si en té, l’<strong>hora</strong> de
      cadascun. Les altres columnes (Lletres, Col·legi…) s’ignoren; el Cens només es compara.
    </p>
    <details class="detalls">
      <summary>Com es carrega</summary>
      <ul>
        <li>Primer es <strong>valida</strong> tot el fitxer i no s’escriu res. Si hi ha cap error, no es carrega cap mesa.</li>
        <li>Les meses que no surten al fitxer no es toquen; una columna que no hi és no canvia aquell camp.</li>
        <li>Sense hora: la constitució pren l’<strong>hora per defecte</strong> i cada avanç, l’hora de la convocatòria.</li>
        <li>Si el cens del fitxer no coincideix amb el d’ElecGestió, surt un avís i el cens no canvia.</li>
      </ul>
      <button type="button" class="boto boto--petit" @click="plantilla">Descarrega una plantilla CSV</button>
    </details>

    <Avis v-if="error" :detall="errorsDetall">{{ error }}</Avis>
    <div class="fila">
      <SelectorFitxer id="cp-fitxer" ref="selector" etiqueta="Fitxer de participació"
        accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ajuda="CSV o Excel (.xlsx), màxim 1 MB" :disabled="enCurs" @tria="tria" />
      <div class="camp">
        <label for="cp-hora">Hora de constitució per defecte</label>
        <input id="cp-hora" v-model="hora" type="time" :disabled="enCurs" @change="valida" />
      </div>
    </div>
    <Avis v-if="errorFitxer">{{ errorFitxer }}</Avis>

    <template v-if="resum">
      <Avis v-if="resum.aplicat" tipus="ok">
        Participació carregada: {{ fmt(resum.meses) }} meses del fitxer, {{ fmt(resum.canviades) }} amb canvis.
      </Avis>
      <Avis v-else-if="resum.total_errors" :detall="resum.errors.map((e) => `Línia ${e.linia}: ${e.error}`)">
        {{ fmt(resum.total_errors) }} files amb errors: no es carregarà res fins que el fitxer sigui correcte.
      </Avis>
      <Avis v-else tipus="ok">Fitxer correcte. Revisa el resum abans d’aplicar.</Avis>
      <Avis v-if="resum.avisos.length" tipus="avis" :detall="resum.avisos">{{ resum.avisos.length }} avisos.</Avis>

      <dl class="resum">
        <div><dt>Meses al fitxer</dt><dd>{{ fmt(resum.meses) }} / {{ fmt(resum.meses_convocatoria) }}</dd></div>
        <div><dt>Constituïdes</dt><dd>{{ fmt(resum.constituides) }}</dd></div>
        <div v-for="n in avancos" :key="n"><dt>Avanç {{ n }}</dt><dd>{{ fmt(resum.suma[`avanc${n}`]) }}</dd></div>
        <div><dt>Amb canvis</dt><dd>{{ fmt(resum.canviades) }}</dd></div>
      </dl>
      <p v-if="resum.columnes_ignorades.length" class="ajuda">
        Columnes ignorades: {{ resum.columnes_ignorades.join(', ') }}.
      </p>

      <div v-if="resum.mostra.length" class="taula-contenidor mostra">
        <table class="taula">
          <caption>
            Com quedaran les meses<template v-if="resum.mostra.length < resum.meses">
              (primeres {{ resum.mostra.length }} de {{ fmt(resum.meses) }})</template>
          </caption>
          <thead>
            <tr>
              <th scope="col">Mesa</th>
              <th scope="col" class="num">Cens</th>
              <th scope="col">Constituïda</th>
              <template v-for="n in avancos" :key="n">
                <th scope="col" class="num">Avanç {{ n }}</th>
                <th scope="col">Hora</th>
              </template>
            </tr>
          </thead>
          <tbody>
            <tr v-for="f in resum.mostra" :key="f.mesa">
              <th scope="row">{{ f.mesa }}</th>
              <td class="num">{{ fmt(f.cens) }}</td>
              <td>{{ f.oberta ? `Sí · ${f.hora_constitucio ?? '—'}` : 'No' }}</td>
              <template v-for="n in avancos" :key="n">
                <td class="num">{{ fmt(f[`avanc${n}`]) }}</td>
                <td>{{ f[`hora_avanc${n}`] ?? '—' }}</td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>

      <template v-if="potAplicar">
        <button type="button" class="boto boto--principal" aria-haspopup="dialog" :disabled="enCurs" @click="aplica">
          Aplica la participació…
        </button>
      </template>
    </template>
  </section>
</template>

<style scoped>
.carrega {
  margin-top: 1rem;
}
.fila {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  align-items: flex-end;
}
.fila > :first-child {
  flex: 1 1 22rem;
}
.detalls {
  font-size: 0.9rem;
  margin: 0.4rem 0 0.8rem;
}
.detalls summary {
  cursor: pointer;
  font-weight: 600;
}
.detalls ul {
  padding-left: 1.2rem;
}
.mostra {
  max-height: 22rem;
  overflow: auto;
  margin: 0.6rem 0;
}
.mostra thead th {
  position: sticky;
  top: 0;
  background: var(--color-white);
}
</style>
