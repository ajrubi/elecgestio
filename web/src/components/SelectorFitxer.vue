<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { ref } from 'vue'

// Selector de fitxer accessible: botó + zona per arrossegar, amb el nom i la mida del fitxer triat.
const props = withDefaults(
  defineProps<{ id: string; etiqueta: string; accept?: string; disabled?: boolean; ajuda?: string }>(),
  { accept: '.csv,text/csv', disabled: false, ajuda: 'CSV' },
)
const emit = defineEmits<{ tria: [fitxer: File | null] }>()

const input = ref<HTMLInputElement | null>(null)
const fitxer = ref<{ nom: string; mida: number } | null>(null)
const sobre = ref(false)

function mida(bytes: number) {
  return bytes < 1024 ? `${bytes} B` : bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1048576).toFixed(1)} MB`
}

function escull(f: File | null | undefined) {
  fitxer.value = f ? { nom: f.name, mida: f.size } : null
  emit('tria', f ?? null)
}

function canvi(e: Event) {
  escull((e.target as HTMLInputElement).files?.[0])
}

function deixa(e: DragEvent) {
  sobre.value = false
  if (props.disabled) return
  escull(e.dataTransfer?.files?.[0])
}

function obre() {
  if (!props.disabled) input.value?.click()
}

/** Clears the selection (after applying). */
function buida() {
  fitxer.value = null
  if (input.value) input.value.value = ''
}
defineExpose({ buida })
</script>

<template>
  <div class="selector">
    <span :id="`${id}-etiqueta`" class="etiqueta">{{ etiqueta }}</span>
    <div
      class="zona"
      :class="{ 'zona--sobre': sobre, 'zona--triat': fitxer, 'zona--inactiva': disabled }"
      @dragover.prevent="sobre = !disabled"
      @dragleave="sobre = false"
      @drop.prevent="deixa"
    >
      <input
        :id="id"
        ref="input"
        class="sr-only"
        type="file"
        :accept="accept"
        :disabled="disabled"
        :aria-labelledby="`${id}-etiqueta`"
        @change="canvi"
      />
      <svg class="icona" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M6 2h8l6 6v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm7 1.5V9h5.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
        <path d="M8 14h8M8 17.5h5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
      </svg>
      <div class="text">
        <template v-if="fitxer">
          <strong class="nom">{{ fitxer.nom }}</strong>
          <span class="detall">{{ mida(fitxer.mida) }}</span>
        </template>
        <template v-else>
          <strong>Arrossega el fitxer aquí</strong>
          <span class="detall">o tria’l des de l’ordinador ({{ ajuda }})</span>
        </template>
      </div>
      <button type="button" class="boto" :disabled="disabled" :aria-controls="id" @click="obre">
        {{ fitxer ? 'Canvia el fitxer' : 'Tria un fitxer' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.selector {
  display: grid;
  gap: 0.3rem;
  margin: 0.5rem 0;
}
.etiqueta {
  font-weight: 600;
  font-size: 0.9rem;
}
.zona {
  display: flex;
  align-items: center;
  gap: 0.9rem;
  padding: 0.8rem 1rem;
  border: 2px dashed var(--color-border);
  border-radius: 10px;
  background: var(--color-white);
  transition: border-color 0.15s, background 0.15s;
}
.zona--sobre {
  border-color: var(--color-red);
  background: var(--color-red-light);
}
.zona--triat {
  border-style: solid;
  border-color: var(--color-ok-dark);
  background: var(--color-ok-light);
}
.zona--inactiva {
  opacity: 0.6;
}
.zona:focus-within {
  outline: 3px solid var(--color-focus);
  outline-offset: 2px;
}
.icona {
  width: 2rem;
  height: 2rem;
  flex: none;
  color: var(--color-red-dark);
}
.text {
  display: grid;
  flex: 1;
  min-width: 0;
}
.nom {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detall {
  font-size: 0.85rem;
  color: var(--color-text-muted);
}
</style>
