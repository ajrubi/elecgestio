<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { convocatories, type Convocatoria, type ConvocatoriaNova, type Tipus } from '../../api/admin'

const props = defineProps<{ inicial?: Convocatoria | null; enCurs?: boolean; bloquejat?: boolean }>()
const emit = defineEmits<{ desa: [dades: ConvocatoriaNova] }>()

const tipus = ref<Tipus[]>([])
const hora = (h: string | null | undefined) => (h ? h.slice(0, 5) : '')

const f = reactive({
  tipo_id: props.inicial?.tipo_id ?? 4,
  codigo: props.inicial?.codigo ?? '',
  nombre: props.inicial?.nombre ?? '',
  fecha: props.inicial?.fecha ?? '',
  num_avances: props.inicial?.num_avances ?? 3,
  hora_avance1: hora(props.inicial?.hora_avance1) || '11:00',
  hora_avance2: hora(props.inicial?.hora_avance2) || '14:00',
  hora_avance3: hora(props.inicial?.hora_avance3) || '18:00',
  num_regidores: props.inicial?.num_regidores ?? (null as number | null),
  notas: props.inicial?.notas ?? '',
})

const esEdicio = computed(() => !!props.inicial)
const tipusActual = computed(() => tipus.value.find((t) => t.id === f.tipo_id))
const tipusDisponibles = computed(() => tipus.value.filter((t) => t.permite_nuevas || t.id === props.inicial?.tipo_id))

onMounted(async () => {
  try {
    tipus.value = await convocatories.tipus()
  } catch {
    /* l'error es veurà en desar */
  }
})

function desa() {
  emit('desa', {
    tipo_id: f.tipo_id,
    codigo: f.codigo.trim(),
    nombre: f.nombre.trim(),
    fecha: f.fecha,
    num_avances: f.num_avances,
    hora_avance1: f.hora_avance1 || null,
    hora_avance2: f.hora_avance2 || null,
    hora_avance3: f.num_avances === 3 ? f.hora_avance3 || null : null,
    num_regidores: tipusActual.value?.con_regidores ? f.num_regidores : null,
    notas: f.notas.trim() || null,
  })
}
</script>

<template>
  <form class="formulari" @submit.prevent="desa">
    <div class="camp">
      <label for="cv-tipus">Tipus</label>
      <select id="cv-tipus" v-model.number="f.tipo_id" :disabled="esEdicio" required>
        <option v-for="t in tipusDisponibles" :key="t.id" :value="t.id">{{ t.nombre }}</option>
      </select>
    </div>
    <div class="camp">
      <label for="cv-codi">Codi</label>
      <input id="cv-codi" v-model="f.codigo" :disabled="esEdicio" maxlength="20" pattern="[A-Za-z0-9_\-]+" required
        placeholder="M2027" />
    </div>
    <div class="camp ample">
      <label for="cv-nom">Nom</label>
      <input id="cv-nom" v-model="f.nombre" maxlength="255" required :disabled="bloquejat" />
    </div>
    <div class="camp">
      <label for="cv-data">Data</label>
      <input id="cv-data" v-model="f.fecha" type="date" required :disabled="bloquejat" />
    </div>
    <div class="camp">
      <label for="cv-avancos">Nombre d’avanços</label>
      <select id="cv-avancos" v-model.number="f.num_avances" :disabled="bloquejat">
        <option :value="2">2</option>
        <option :value="3">3</option>
      </select>
    </div>
    <div class="camp">
      <label for="cv-h1">Hora 1r avanç</label>
      <input id="cv-h1" v-model="f.hora_avance1" type="time" required :disabled="bloquejat" />
    </div>
    <div class="camp">
      <label for="cv-h2">Hora 2n avanç</label>
      <input id="cv-h2" v-model="f.hora_avance2" type="time" required :disabled="bloquejat" />
    </div>
    <div v-if="f.num_avances === 3" class="camp">
      <label for="cv-h3">Hora 3r avanç</label>
      <input id="cv-h3" v-model="f.hora_avance3" type="time" required :disabled="bloquejat" />
    </div>
    <div v-if="tipusActual?.con_regidores" class="camp">
      <label for="cv-regidors">Nombre de regidors</label>
      <input id="cv-regidors" v-model.number="f.num_regidores" type="number" min="1" max="100" required
        :disabled="bloquejat" />
    </div>
    <div class="camp ample">
      <label for="cv-notes">Notes</label>
      <textarea id="cv-notes" v-model="f.notas" maxlength="1000" rows="2" :disabled="bloquejat" />
    </div>
    <div class="barra ample">
      <button type="submit" class="boto boto--principal" :disabled="enCurs || bloquejat">
        {{ esEdicio ? 'Desa els canvis' : 'Crea la convocatòria' }}
      </button>
    </div>
  </form>
</template>
