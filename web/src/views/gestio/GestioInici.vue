<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { ETIQUETA_ROL, useSessioStore } from '../../stores/sessio'

const store = useSessioStore()
</script>

<template>
  <section aria-labelledby="titol-gestio">
    <h1 id="titol-gestio" class="titol-pagina">Gestió de la convocatòria</h1>
    <p v-if="store.sessio">
      Has entrat com a <strong>{{ store.sessio.nom }}</strong> amb el perfil
      <strong>{{ ETIQUETA_ROL[store.sessio.rol] }}</strong>.
    </p>
    <ul class="moduls">
      <li>
        <RouterLink :to="'/gestio/participacio'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Participació</h2>
          <p>Obertura de les meses i avanços 1, 2 i 3 de la convocatòria vigent.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre participació →</span>
        </RouterLink>
      </li>
      <li>
        <RouterLink :to="'/gestio/escrutini'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Escrutini</h2>
          <p>Vots per partit, blancs, nuls i marca d’escrutada de cada mesa. Meses pendents i fetes.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre escrutini →</span>
        </RouterLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.moduls {
  list-style: none;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  gap: 0.75rem;
}
</style>
