<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, reactive, ref, toRef } from 'vue'
import { convocatories, type Colegi } from '../../api/admin'
import { useAccio } from '../../composables/accio'
import { useOrdenacio } from '../../composables/ordenacio'
import Avis from '../Avis.vue'

// Col·legis de la convocatòria: surten del cens al pas 3 i es poden corregir.
const props = defineProps<{ convId: number; colegis: Colegi[]; bloquejat?: boolean }>()
const emit = defineEmits<{ desat: [] }>()

const { enCurs, error, executa } = useAccio()
const editant = ref<number | null>(null)
const f = reactive({ nombre: '', direccion: '', url_mapa: '' })
const fmt = (n: number) => n.toLocaleString('ca')

type Col = 'nom' | 'adreca' | 'meses' | 'cens'
const { ordenades, ordena, ariaSort, columna, sentit } = useOrdenacio<Colegi, Col>(
  toRef(props, 'colegis'),
  { nom: (c) => c.nombre, adreca: (c) => c.direccion, meses: (c) => c.meses, cens: (c) => c.cens },
  'nom',
)
const COLUMNES: { id: Col; nom: string; num?: boolean }[] = [
  { id: 'nom', nom: 'Col·legi' },
  { id: 'adreca', nom: 'Adreça' },
  { id: 'meses', nom: 'Meses', num: true },
  { id: 'cens', nom: 'Cens', num: true },
]
const totals = computed(() => ({
  meses: props.colegis.reduce((s, c) => s + c.meses, 0),
  cens: props.colegis.reduce((s, c) => s + c.cens, 0),
}))

function edita(c: Colegi) {
  editant.value = c.id
  Object.assign(f, { nombre: c.nombre, direccion: c.direccion ?? '', url_mapa: c.url_mapa ?? '' })
}

async function desa(c: Colegi) {
  const r = await executa(() =>
    convocatories.modificaColegi(props.convId, c.id, {
      nombre: f.nombre.trim(),
      direccion: f.direccion.trim() || null,
      url_mapa: f.url_mapa.trim() || null,
    }),
  )
  if (r) {
    editant.value = null
    emit('desat')
  }
}
</script>

<template>
  <section class="colegis" aria-labelledby="cg-titol">
    <h3 id="cg-titol">Col·legis de la convocatòria</h3>
    <p class="ajuda">
      Es creen en generar les meses: un per cada local (NLOCAL) i adreça (DIRMESA1-4) del cens. L’enllaç obre
      l’adreça a Google Maps. Si es tornen a generar les meses, es tornen a crear i es perden les correccions.
    </p>
    <Avis v-if="error">{{ error }}</Avis>
    <p v-if="!colegis.length" class="ajuda">Encara no hi ha col·legis: el cens no porta el local de cap mesa.</p>
    <div v-else class="taula-contenidor">
      <table class="taula taula--compacta">
        <caption>{{ colegis.length }} col·legis</caption>
        <thead>
          <tr>
            <th v-for="c in COLUMNES" :key="c.id" scope="col" :class="{ num: c.num }" :aria-sort="ariaSort(c.id)">
              <button type="button" class="ordena" @click="ordena(c.id)">
                {{ c.nom }}
                <span class="fletxa" aria-hidden="true">{{ columna === c.id ? (sentit === 'asc' ? '▲' : '▼') : '↕' }}</span>
              </button>
            </th>
            <th scope="col">Mapa</th>
            <th scope="col"><span class="sr-only">Accions</span></th>
          </tr>
        </thead>
        <tbody>
          <template v-for="c in ordenades" :key="c.id">
            <tr v-if="editant === c.id" class="edicio">
              <td colspan="6">
                <form class="formulari" @submit.prevent="desa(c)">
                  <div class="camp">
                    <label :for="`cg-nom-${c.id}`">Nom</label>
                    <input :id="`cg-nom-${c.id}`" v-model="f.nombre" maxlength="255" required />
                  </div>
                  <div class="camp">
                    <label :for="`cg-adreca-${c.id}`">Adreça</label>
                    <input :id="`cg-adreca-${c.id}`" v-model="f.direccion" maxlength="255" />
                  </div>
                  <div class="camp ample">
                    <label :for="`cg-url-${c.id}`">Enllaç del mapa (https://)</label>
                    <input :id="`cg-url-${c.id}`" v-model="f.url_mapa" type="url" maxlength="2000" pattern="https://.*" />
                  </div>
                  <div class="barra ample">
                    <button type="submit" class="boto boto--principal" :disabled="enCurs">Desa</button>
                    <button type="button" class="boto" @click="editant = null">Cancel·la</button>
                  </div>
                </form>
              </td>
            </tr>
            <tr v-else>
              <th scope="row">{{ c.nombre }}</th>
              <td>{{ c.direccion ?? '—' }}</td>
              <td class="num">{{ fmt(c.meses) }}</td>
              <td class="num">{{ fmt(c.cens) }}</td>
              <td>
                <a v-if="c.url_mapa" :href="c.url_mapa" target="_blank" rel="noopener noreferrer">
                  Google Maps<span class="sr-only"> (s’obre en una finestra nova)</span>
                </a>
                <span v-else>—</span>
              </td>
              <td>
                <button type="button" class="boto boto--petit" :disabled="bloquejat || enCurs"
                  :aria-label="`Edita ${c.nombre}`" @click="edita(c)">
                  Edita
                </button>
              </td>
            </tr>
          </template>
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" colspan="2">Total</th>
            <td class="num">{{ fmt(totals.meses) }}</td>
            <td class="num">{{ fmt(totals.cens) }}</td>
            <td colspan="2"></td>
          </tr>
        </tfoot>
      </table>
    </div>
  </section>
</template>

<style scoped>
.colegis {
  margin-top: 1.25rem;
}
h3 {
  margin: 0 0 0.25rem;
  font-size: 1.05rem;
}
.taula tbody th,
.taula tfoot th {
  background: transparent;
}
.taula--compacta th,
.taula--compacta td {
  padding: 0.3rem 0.5rem;
}
.taula tfoot th,
.taula tfoot td {
  font-weight: 700;
  border-top: 2px solid var(--color-border);
}
.edicio td {
  background: var(--color-bg);
}
.ordena {
  all: unset;
  cursor: pointer;
  display: inline-flex;
  gap: 0.3rem;
  align-items: center;
  font-weight: 600;
}
.ordena:focus-visible {
  outline: 3px solid var(--color-focus);
  outline-offset: 2px;
}
th.num .ordena {
  justify-content: flex-end;
  width: 100%;
}
.fletxa {
  font-size: 0.75rem;
  color: var(--color-text-muted);
}
th[aria-sort='ascending'] .fletxa,
th[aria-sort='descending'] .fletxa {
  color: var(--color-red-dark);
}
</style>
