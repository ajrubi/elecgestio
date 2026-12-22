<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { useSessioStore } from '../../stores/sessio'

const store = useSessioStore()
</script>

<template>
  <section class="card" aria-labelledby="titol-denegat">
    <h1 id="titol-denegat">Accés denegat</h1>
    <p>El teu perfil no permet obrir aquesta pàgina.</p>
    <p v-if="store.autenticat">
      <RouterLink to="/gestio" class="boto boto--principal">Torna a la gestió</RouterLink>
    </p>
    <p v-else><RouterLink to="/entrar" class="boto boto--principal">Inicia la sessió</RouterLink></p>
  </section>
</template>

<style scoped>
h1 {
  margin-top: 0;
  color: var(--color-red-dark);
}
</style>
