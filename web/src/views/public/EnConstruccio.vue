<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getHealth } from '../../api/health'

const version = ref<string | null>(null)
const error = ref(false)

onMounted(async () => {
  try {
    version.value = (await getHealth()).version
  } catch {
    error.value = true
  }
})
</script>

<template>
  <section class="card" aria-labelledby="titol">
    <h1 id="titol">Resultats electorals</h1>
    <p>Encara no hi ha cap convocatòria publicada. Quan comenci la jornada electoral, aquí es veuran els avanços, l'escrutini i els resultats.</p>
    <p v-if="version" class="estat estat--ok">Servei actiu · versió {{ version }}</p>
    <p v-else-if="error" class="estat estat--pendent" role="status">No s'ha pogut contactar amb el servei.</p>
  </section>
</template>

<style scoped>
h1 {
  margin-top: 0;
  color: var(--color-red-dark);
}
.estat {
  display: inline-block;
  padding: 0.25rem 0.75rem;
  border-radius: 999px;
  font-weight: 600;
}
.estat--ok {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.estat--pendent {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
</style>
