<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import { convocatories, type ResumCens } from '../../api/admin'
import { confirma, useAccio } from '../../composables/accio'
import { llegeixText } from '../../utils/fitxer'
import Avis from '../Avis.vue'
import SelectorFitxer from '../SelectorFitxer.vue'
import FormatCensDialeg from './FormatCensDialeg.vue'

// Cens agregat per mesa en CSV. Sense dades personals: una fila per mesa.
const props = defineProps<{ convId: number; codi: string }>()
const emit = defineEmits<{ aplicat: [] }>()

const MAX_BYTES = 256 * 1024
const contingut = ref<string | null>(null)
const nomFitxer = ref('')
const resum = ref<ResumCens | null>(null)
const errorFitxer = ref<string | null>(null)
const { enCurs, error, errorsDetall, executa } = useAccio()

const selector = ref<InstanceType<typeof SelectorFitxer> | null>(null)
const fmt = (n: number) => n.toLocaleString('ca')
const pct = (n: number) =>
  resum.value?.electors ? `${((n / resum.value.electors) * 100).toLocaleString('ca', { maximumFractionDigits: 1 })} %` : '—'
const districte0 = computed(() => resum.value?.districtes.find((d) => d.districte === 0))

async function tria(fitxer: File | null) {
  resum.value = null
  errorFitxer.value = null
  if (!fitxer) return
  if (fitxer.size > MAX_BYTES) {
    errorFitxer.value = 'El fitxer és massa gran (màxim 256 KB).'
    contingut.value = null
    return
  }
  nomFitxer.value = fitxer.name
  contingut.value = await llegeixText(fitxer)
  resum.value = await executa(() => convocatories.importaCens(props.convId, contingut.value!, false))
}

async function aplica() {
  if (!contingut.value || !resum.value) return
  const ok = await confirma({
    titol: `Carregar el cens de ${props.codi}`,
    missatge: `Es carregaran ${fmt(resum.value.meses)} meses i ${fmt(resum.value.electors)} electors. La càrrega és definitiva: per corregir-la caldrà esborrar la convocatòria i tornar-la a crear.`,
    boto: 'Carrega el cens',
  })
  if (!ok) return
  const r = await executa(() => convocatories.importaCens(props.convId, contingut.value!, true))
  if (r?.aplicat) {
    resum.value = r
    contingut.value = null
    selector.value?.buida()
    emit('aplicat')
  }
}
</script>

<template>
  <div class="cens-csv">
    <div class="capcalera-ajuda">
      <p class="ajuda">
        Fitxer CSV amb <strong>una fila per mesa</strong> i les columnes obligatòries <code>dist;secc;mesa;electores</code>,
        sense dades personals. Amb el local (<code>nlocal</code>) i l’adreça (<code>dirmesa1..4</code>) es creen els
        col·legis de <strong>{{ codi }}</strong>. La càrrega és definitiva.
      </p>
      <FormatCensDialeg :codi="codi" />
    </div>
    <SelectorFitxer id="cens-fitxer" ref="selector" etiqueta="Fitxer del cens agregat" ajuda="CSV, màxim 256 KB"
      :disabled="enCurs" @tria="tria" />
    <Avis v-if="errorFitxer">{{ errorFitxer }}</Avis>
    <Avis v-if="error" :detall="errorsDetall">{{ error }}</Avis>
    <template v-if="resum">
      <Avis v-if="resum.aplicat" tipus="ok">Cens carregat: {{ fmt(resum.meses) }} meses.</Avis>
      <Avis v-else-if="resum.errors.length" :detall="resum.errors.map((e) => `Línia ${e.linia}: ${e.error}`)">
        {{ nomFitxer }}: hi ha {{ resum.errors.length }} errors. No es carregarà res fins que el fitxer sigui correcte.
      </Avis>
      <dl class="resum">
        <div><dt>Meses</dt><dd>{{ fmt(resum.meses) }}</dd></div>
        <div><dt>Electors</dt><dd>{{ fmt(resum.electors) }}</dd></div>
        <div><dt>Districtes</dt><dd>{{ resum.districtes.length }}</dd></div>
        <div><dt>Mitjana per mesa</dt><dd>{{ resum.meses ? fmt(Math.round(resum.electors / resum.meses)) : '—' }}</dd></div>
        <div><dt>Meses amb local</dt><dd>{{ fmt(resum.amb_local) }}</dd></div>
      </dl>
      <div v-if="resum.districtes.length" class="taula-contenidor">
        <table class="taula taula--districtes">
          <caption>Resum per districte</caption>
          <thead>
            <tr>
              <th scope="col">Districte</th>
              <th scope="col" class="num">Meses</th>
              <th scope="col" class="num">Electors</th>
              <th scope="col" class="num">% electors</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="d in resum.districtes" :key="d.districte">
              <th scope="row">{{ d.districte }}<span v-if="d.districte === 0" class="nota"> (no genera meses)</span></th>
              <td class="num">{{ fmt(d.meses) }}</td>
              <td class="num">{{ fmt(d.electors) }}</td>
              <td class="num">{{ pct(d.electors) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total</th>
              <td class="num">{{ fmt(resum.meses) }}</td>
              <td class="num">{{ fmt(resum.electors) }}</td>
              <td class="num">100 %</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p v-if="!resum.aplicat && districte0" class="ajuda">El districte 0 es carrega, però no genera meses.</p>
      <Avis v-if="!resum.aplicat && !resum.errors.length && resum.amb_local < resum.meses" tipus="avis">
        {{ fmt(resum.meses - resum.amb_local) }} meses no porten el local (<code>nlocal</code>): quedaran sense col·legi.
      </Avis>
      <div v-if="!resum.aplicat && !resum.errors.length" class="barra">
        <button type="button" class="boto boto--principal" :disabled="enCurs" aria-haspopup="dialog" @click="aplica">Carrega el cens…</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.capcalera-ajuda {
  display: flex;
  gap: 1rem;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
}
.capcalera-ajuda .ajuda {
  flex: 1 1 420px;
  margin-top: 0;
}
.taula tbody th,
.taula tfoot th {
  background: transparent;
}
.taula--districtes {
  max-width: 560px;
}
.taula--districtes tfoot th,
.taula--districtes tfoot td {
  font-weight: 700;
  border-top: 2px solid var(--color-border);
}
.nota {
  font-weight: 400;
  color: var(--color-text-muted);
  font-size: 0.85rem;
}
</style>
