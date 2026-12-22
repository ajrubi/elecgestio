<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
withDefaults(defineProps<{ tipus?: 'error' | 'ok' | 'avis'; detall?: string[] }>(), {
  tipus: 'error',
  detall: () => [],
})
</script>

<template>
  <div class="avis" :class="`avis--${tipus}`" :role="tipus === 'error' ? 'alert' : 'status'">
    <slot />
    <ul v-if="detall.length">
      <li v-for="d in detall" :key="d">{{ d }}</li>
    </ul>
  </div>
</template>

<style scoped>
.avis {
  padding: 0.6rem 0.85rem;
  border-radius: 8px;
  margin: 0.6rem 0;
  font-weight: 600;
}
.avis ul {
  margin: 0.4rem 0 0;
  font-weight: 400;
}
.avis--error {
  background: var(--color-red-light);
  color: var(--color-red-dark);
}
.avis--ok {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.avis--avis {
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
</style>
