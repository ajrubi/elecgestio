<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import BotoTornar from '../../components/BotoTornar.vue'
import { computed, onMounted, reactive, ref } from 'vue'
import { opcions, type Opcio } from '../../api/admin'
import Avis from '../../components/Avis.vue'
import { useAccio } from '../../composables/accio'
import { contrastBaix, normalitzaColor } from '../../utils/colors'

const llista = ref<Opcio[]>([])
const filtre = ref('')
const mostraInactives = ref(false)
const ok = ref<string | null>(null)
const { enCurs, error, executa } = useAccio()

const buit = () => ({ id: 0, nombre: '', siglas: '', color: '#DA291C', principal: false, clase: 'P' as 'P' | 'N' })
const form = reactive(buit())

const colorValid = computed(() => normalitzaColor(form.color))
const avisContrast = computed(() => colorValid.value !== null && contrastBaix(colorValid.value))

const visibles = computed(() => {
  const q = filtre.value.trim().toLowerCase()
  return llista.value.filter(
    (o) =>
      (mostraInactives.value || o.activa) &&
      (!q || o.siglas.toLowerCase().includes(q) || o.nombre.toLowerCase().includes(q)),
  )
})

async function carrega() {
  const r = await executa(() => opcions.llista())
  if (r) llista.value = r
}

function edita(o: Opcio) {
  Object.assign(form, { id: o.id, nombre: o.nombre, siglas: o.siglas, color: o.color, principal: o.principal, clase: o.clase })
  ok.value = null
}

function nova() {
  Object.assign(form, buit())
  ok.value = null
}

async function desa() {
  ok.value = null
  if (!colorValid.value) {
    error.value = 'El color ha de ser un valor hexadecimal com #DA291C.'
    return
  }
  const dades = { nombre: form.nombre, siglas: form.siglas, color: colorValid.value, principal: form.principal, clase: form.clase }
  const r = await executa((flags) =>
    form.id ? opcions.modifica(form.id, dades) : opcions.crea({ ...dades, confirmar_duplicat: !!flags.confirmar_duplicat }),
  )
  if (r) {
    ok.value = `Desada la formació ${r.siglas}.`
    nova()
    await carrega()
  }
}

async function canviaActiva(o: Opcio) {
  const r = await executa(() => opcions.modifica(o.id, { activa: !o.activa }))
  if (r) await carrega()
}

onMounted(carrega)
</script>

<template>
  <section aria-labelledby="titol-partits">
    <BotoTornar to="/admin" text="Administració" />
    <h1 id="titol-partits" class="titol-pagina">Partits i opcions de vot</h1>
    <p class="ajuda">
      Cada formació s’identifica per les sigles i el color (no hi ha logos). Abans de crear-ne una, l’aplicació avisa si
      n’hi ha alguna de semblant.
    </p>

    <form class="card formulari" aria-labelledby="titol-form-partit" @submit.prevent="desa">
      <h2 id="titol-form-partit" class="ample subtitol">{{ form.id ? 'Modificar formació' : 'Nova formació' }}</h2>
      <div class="camp">
        <label for="p-sigles">Sigles</label>
        <input id="p-sigles" v-model="form.siglas" maxlength="60" required />
      </div>
      <div class="camp ample">
        <label for="p-nom">Nom</label>
        <input id="p-nom" v-model="form.nombre" maxlength="255" required />
      </div>
      <div class="camp">
        <label for="p-color">Color</label>
        <div class="color">
          <input id="p-color-picker" type="color" :value="colorValid ?? '#000000'" aria-label="Selector de color"
            @input="form.color = ($event.target as HTMLInputElement).value.toUpperCase()" />
          <input id="p-color" v-model="form.color" maxlength="7" required :aria-invalid="colorValid ? undefined : 'true'" />
        </div>
      </div>
      <div class="camp">
        <label for="p-classe">Classe</label>
        <select id="p-classe" v-model="form.clase">
          <option value="P">Partit</option>
          <option value="N">Candidatura / resposta</option>
        </select>
      </div>
      <div class="camp camp--check">
        <input id="p-principal" v-model="form.principal" type="checkbox" />
        <label for="p-principal">Partit principal (estadístiques)</label>
      </div>
      <p v-if="avisContrast" class="ample avis-contrast" role="status">
        <span class="mostra-color" :style="{ background: colorValid ?? undefined }" /> Aquest color té poc contrast amb el
        fons blanc: a les gràfiques es veurà poc.
      </p>
      <div class="barra ample">
        <button type="submit" class="boto boto--principal" :disabled="enCurs">Desa</button>
        <button v-if="form.id" type="button" class="boto" @click="nova">Cancel·la</button>
      </div>
    </form>

    <Avis v-if="error">{{ error }}</Avis>
    <Avis v-if="ok" tipus="ok">{{ ok }}</Avis>

    <div class="filtres" role="search" aria-label="Cerca de formacions">
      <div class="camp">
        <label for="p-filtre">Cerca</label>
        <input id="p-filtre" v-model="filtre" type="search" placeholder="Sigles o nom" />
      </div>
      <div class="camp camp--check">
        <input id="p-inactives" v-model="mostraInactives" type="checkbox" />
        <label for="p-inactives">Mostra les desactivades</label>
      </div>
    </div>

    <div class="taula-contenidor">
      <table class="taula">
        <caption>{{ visibles.length }} formacions</caption>
        <thead>
          <tr>
            <th scope="col">Sigles</th>
            <th scope="col">Nom</th>
            <th scope="col">Color</th>
            <th scope="col">Principal</th>
            <th scope="col" class="num">ENTEL</th>
            <th scope="col">Estat</th>
            <th scope="col"><span class="visualment-amagat">Accions</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="o in visibles" :key="o.id" :class="{ inactiva: !o.activa }">
            <th scope="row">{{ o.siglas }}</th>
            <td>{{ o.nombre }}</td>
            <td><span class="mostra-color" :style="{ background: o.color }" />{{ o.color }}</td>
            <td>{{ o.principal ? 'Sí' : 'No' }}</td>
            <td class="num">{{ o.entel || '—' }}</td>
            <td>{{ o.activa ? 'Activa' : 'Desactivada' }}</td>
            <td>
              <button type="button" class="boto boto--petit" @click="edita(o)">Modifica</button>
              <button type="button" class="boto boto--petit" :disabled="enCurs" @click="canviaActiva(o)">
                {{ o.activa ? 'Desactiva' : 'Activa' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.color {
  display: flex;
  gap: 0.4rem;
}
.color input[type='color'] {
  width: 3rem;
  padding: 0.1rem;
}
.avis-contrast {
  margin: 0;
  color: var(--color-pending-dark);
}
.visualment-amagat {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
</style>
