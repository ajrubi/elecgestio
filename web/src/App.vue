<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { RouterView } from 'vue-router'
import CapcaleraSessio from './components/CapcaleraSessio.vue'
import DialegConfirmacio from './components/DialegConfirmacio.vue'
</script>

<template>
  <a class="skip-link" href="#contingut">Salta al contingut</a>
  <header class="app-header">
    <div class="container app-header__inner">
      <div>
        <p class="app-header__title">ElecGestió</p>
        <p class="app-header__subtitle">Ajuntament de Rubí</p>
      </div>
      <CapcaleraSessio />
    </div>
  </header>
  <main id="contingut" class="container" tabindex="-1">
    <RouterView />
  </main>
  <DialegConfirmacio />
</template>

<style scoped>
.app-header {
  background: var(--color-white);
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 1.5rem;
}
.app-header__inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  min-height: 64px;
}
.app-header__title {
  margin: 0;
  font-weight: 700;
  font-size: 1.25rem;
  color: var(--color-red-dark);
}
.app-header__subtitle {
  margin: 0;
  font-size: 0.85rem;
  color: var(--color-text-muted);
}
</style>
