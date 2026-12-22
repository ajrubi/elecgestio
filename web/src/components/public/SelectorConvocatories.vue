<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Tria de les convocatòries que es comparen. L'actual (destacada) hi és sempre.
import { computed } from 'vue'

interface Opcio {
  id: number
  any: number
  nombre: string
  fecha: string
  destacada: boolean
}
const props = defineProps<{ convocatories: Opcio[]; modelValue: number[] }>()
const emit = defineEmits<{ 'update:modelValue': [ids: number[]] }>()

const recents = computed(() => [...props.convocatories].sort((a, b) => b.fecha.localeCompare(a.fecha)))
const actual = computed(() => props.convocatories.find((c) => c.destacada)?.id)
const triades = computed(() => new Set(props.modelValue))

function posa(ids: number[]) {
  const s = new Set(ids)
  if (actual.value !== undefined) s.add(actual.value)
  emit('update:modelValue', [...s])
}
function commuta(id: number, marcat: boolean) {
  const s = new Set(props.modelValue)
  if (marcat) s.add(id)
  else s.delete(id)
  posa([...s])
}
const totes = () => posa(props.convocatories.map((c) => c.id))
const ultimes = (n: number) => posa(recents.value.slice(0, n).map((c) => c.id))
const nomesActual = () => posa([])
</script>

<template>
  <fieldset class="selector card">
    <legend>Convocatòries a comparar <span class="compte">{{ triades.size }} de {{ convocatories.length }}</span></legend>
    <div class="accions">
      <button type="button" class="boto-petit" @click="totes">Totes</button>
      <button type="button" class="boto-petit" @click="ultimes(5)">Les 5 més recents</button>
      <button type="button" class="boto-petit" @click="ultimes(3)">Les 3 més recents</button>
      <button type="button" class="boto-petit" @click="nomesActual">Només l’actual</button>
    </div>
    <ul class="xips">
      <li v-for="c in recents" :key="c.id">
        <label class="xip" :class="{ 'xip--marcada': triades.has(c.id), 'xip--actual': c.destacada }" :title="c.nombre">
          <input type="checkbox" :checked="triades.has(c.id)" :disabled="c.destacada"
            @change="commuta(c.id, ($event.target as HTMLInputElement).checked)" />
          {{ c.any }}<span v-if="c.destacada" class="xip__actual"> · actual</span>
          <span class="sr-only"> {{ c.nombre }}</span>
        </label>
      </li>
    </ul>
  </fieldset>
</template>

<style scoped>
.selector {
  margin: 0 0 1rem;
}
legend {
  font-weight: 700;
  padding: 0 0.3rem;
}
.compte {
  font-weight: 400;
  color: var(--color-text-muted);
  margin-left: 0.4rem;
}
.accions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-bottom: 0.6rem;
}
.boto-petit {
  font: inherit;
  font-size: 0.85rem;
  padding: 0.2rem 0.7rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
}
.boto-petit:hover {
  border-color: var(--color-red-dark);
}
.xips {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
}
.xip {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.15rem 0.6rem 0.15rem 0.4rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
  font-size: 0.9rem;
}
.xip--marcada {
  border-color: var(--color-red-dark);
  background: var(--color-red-light);
}
.xip--actual {
  font-weight: 700;
  cursor: default;
}
.xip input {
  accent-color: var(--color-red);
  margin: 0;
}
.xip:focus-within {
  outline: 3px solid var(--color-focus);
  outline-offset: 1px;
}
.xip__actual {
  color: var(--color-red-dark);
}
</style>
