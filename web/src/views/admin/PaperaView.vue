<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Paperera de convocatòries. Una convocatòria esborrada no surt a les llistes, a la informació
// pública ni a dades obertes, però en conserva totes les dades. Un administrador la recupera tal com era
// o l'esborra definitivament (escrivint-ne el codi); l'auditoria es conserva sempre.
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ETIQUETA_ESTAT, paperera, type ConvocatoriaPaperera } from '../../api/admin'
import Avis from '../../components/Avis.vue'
import BotoTornar from '../../components/BotoTornar.vue'
import { confirma, useAccio } from '../../composables/accio'

const llista = ref<ConvocatoriaPaperera[]>([])
const carregada = ref(false)
const ok = ref<string | null>(null)
const { enCurs, error, executa } = useAccio()

const data = (d: string) => new Date(d).toLocaleDateString('ca')
const moment = (d: string) =>
  new Date(`${d}Z`).toLocaleString('ca', { day: 'numeric', month: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' })

async function carrega() {
  const r = await executa(() => paperera.llista())
  if (r) llista.value = r
  carregada.value = true
}

async function recupera(c: ConvocatoriaPaperera) {
  ok.value = null
  const resposta = await confirma({
    titol: `Recuperar ${c.codigo}`,
    missatge: `${c.codigo} tornarà a la llista de convocatòries tal com era, amb els mateixos estats (participació ${ETIQUETA_ESTAT[c.estado_participacio]}, escrutini ${ETIQUETA_ESTAT[c.estado_escrutini]}). Si té dades públiques, tornarà a sortir a la informació pública i a dades obertes.`,
    boto: 'Recupera',
  })
  if (!resposta) return
  const r = await executa(() => paperera.recupera(c.id))
  if (r) {
    ok.value = `${r.codigo} s’ha recuperat.`
    await carrega()
  }
}

async function esborra(c: ConvocatoriaPaperera) {
  ok.value = null
  const resposta = await confirma({
    titol: `Esborrar ${c.codigo} definitivament`,
    missatge: `S’esborraran les ${c.meses} meses, els vots, la llista de partits, els col·legis, el cens${c.historic ? ' i els resultats històrics' : ''} de ${c.codigo}. Es conserva l’auditoria. No es pot desfer.`,
    codi: c.codigo,
    motiu: 'opcional',
    boto: 'Esborra definitivament',
    perill: true,
  })
  if (!resposta) return
  const r = await executa(() => paperera.esborra(c.id, c.codigo, resposta.motiu || null))
  if (r) {
    ok.value = `${r.codigo} s’ha esborrat definitivament.`
    await carrega()
  }
}

onMounted(carrega)
</script>

<template>
  <section aria-labelledby="titol-paperera">
    <BotoTornar to="/admin/convocatories" text="Convocatòries" />
    <h1 id="titol-paperera" class="titol-pagina">Paperera</h1>
    <p class="ajuda">
      Convocatòries esborrades. No surten a les llistes, a la informació pública ni a dades obertes, però no se n’ha
      esborrat cap dada. Es poden recuperar tal com eren o esborrar definitivament.
    </p>
    <Avis v-if="ok" tipus="ok">{{ ok }}</Avis>
    <Avis v-if="error">{{ error }}</Avis>

    <div v-if="llista.length" class="taula-contenidor">
      <table class="taula">
        <caption>{{ llista.length }} {{ llista.length === 1 ? 'convocatòria' : 'convocatòries' }} a la paperera</caption>
        <thead>
          <tr>
            <th scope="col">Codi</th>
            <th scope="col">Nom</th>
            <th scope="col">Tipus</th>
            <th scope="col">Data</th>
            <th scope="col">Dades</th>
            <th scope="col">Esborrada</th>
            <th scope="col"><span class="sr-only">Accions</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in llista" :key="c.id">
            <th scope="row">{{ c.codigo }}</th>
            <td>{{ c.nombre }}</td>
            <td>{{ c.tipus }}</td>
            <td>{{ data(c.fecha) }}</td>
            <td>
              {{ c.meses }} meses<template v-if="c.meses_amb_dades"> · {{ c.meses_amb_dades }} amb dades</template>
              <template v-if="c.historic"> · històric</template>
            </td>
            <td>
              {{ moment(c.esborrada_en) }}<template v-if="c.esborrada_per"> · {{ c.esborrada_per }}</template>
              <small v-if="c.esborrada_motiu" class="motiu">{{ c.esborrada_motiu }}</small>
            </td>
            <td class="accions">
              <button type="button" class="boto boto--petit" aria-haspopup="dialog" :disabled="enCurs" @click="recupera(c)">
                Recupera…
              </button>
              <button type="button" class="boto boto--petit boto--perill" aria-haspopup="dialog" :disabled="enCurs"
                @click="esborra(c)">
                Esborra definitivament…
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else-if="carregada && !error" class="buit card">
      La paperera és buida. <RouterLink to="/admin/convocatories">Torna a les convocatòries</RouterLink>.
    </p>
  </section>
</template>

<style scoped>
.motiu {
  display: block;
  color: var(--color-text-muted);
}
.accions {
  white-space: nowrap;
}
.accions .boto + .boto {
  margin-left: 0.4rem;
}
.buit {
  padding: 1rem;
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
