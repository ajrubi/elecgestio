<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Botons «CSV» i «PDF» de les pantalles públiques. El document es construeix en el
// moment del clic amb el que mostra la pantalla (filtres, comparació i ordre inclosos).
import { ref } from 'vue'
import { descarregaCsv, type DocumentExport } from '../../utils/exportacio'

const props = defineProps<{ document: () => DocumentExport | null }>()

const fent = ref<'csv' | 'pdf' | null>(null)
const error = ref<string | null>(null)

async function descarrega(format: 'csv' | 'pdf') {
  const d = props.document()
  if (!d) return
  error.value = null
  fent.value = format
  try {
    if (format === 'csv') descarregaCsv(d)
    else await (await import('../../utils/exportacioPdf')).descarregaPdf(d)
  } catch {
    error.value = 'No s’ha pogut generar el fitxer. Torna-ho a provar.'
  } finally {
    fent.value = null
  }
}
</script>

<template>
  <div class="descarrega" role="group" aria-label="Descarrega les dades d’aquesta pantalla">
    <span class="descarrega__nom" aria-hidden="true">Descarrega</span>
    <button type="button" class="descarrega__boto" :disabled="fent !== null" @click="descarrega('csv')">
      <svg class="descarrega__icona" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5v8.2m0 0L4.6 6.3M8 9.7l3.4-3.4M2.5 11.5v2h11v-2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg> CSV<span class="sr-only"> amb les dades d’aquesta pantalla</span>
    </button>
    <button type="button" class="descarrega__boto" :disabled="fent !== null" :aria-busy="fent === 'pdf'" @click="descarrega('pdf')">
      <svg class="descarrega__icona" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5v8.2m0 0L4.6 6.3M8 9.7l3.4-3.4M2.5 11.5v2h11v-2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg> {{ fent === 'pdf' ? 'Generant…' : 'PDF' }}<span class="sr-only"> amb les dades d’aquesta pantalla</span>
    </button>
    <span v-if="error" class="descarrega__error" role="alert">{{ error }}</span>
  </div>
</template>

<style scoped>
.descarrega {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}
.descarrega__nom {
  font-size: 0.85rem;
  font-weight: 700;
  text-transform: uppercase;
  color: var(--color-text-muted);
}
.descarrega__boto {
  font: inherit;
  font-weight: 700;
  font-size: 0.9rem;
  padding: 0.3rem 0.85rem;
  border-radius: 999px;
  border: 1px solid var(--color-red-dark);
  background: var(--color-white);
  color: var(--color-red-dark);
  cursor: pointer;
}
.descarrega__boto:hover:not(:disabled),
.descarrega__boto:focus-visible {
  background: var(--color-red-dark);
  color: var(--color-white);
}
.descarrega__boto:focus-visible {
  outline: 3px solid var(--color-focus);
  outline-offset: 2px;
}
.descarrega__boto:disabled {
  opacity: 0.6;
  cursor: progress;
}
.descarrega__icona {
  width: 0.95em;
  height: 0.95em;
  vertical-align: -0.1em;
  margin-right: 0.15rem;
}
.descarrega__error {
  color: var(--color-red-dark);
  font-size: 0.85rem;
  font-weight: 600;
}
</style>
