<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { RouterLink } from 'vue-router'
</script>

<template>
  <section aria-labelledby="titol-admin">
    <h1 id="titol-admin" class="titol-pagina">Administració</h1>
    <ul class="targetes">
      <li>
        <RouterLink :to="'/admin/convocatories'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Convocatòries</h2>
          <p>Crear una convocatòria amb l’assistent de 7 passos (cens, meses i col·legis), canviar-ne l’estat, marcar la vigent, inicialitzar-la o enviar-la a la paperera.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre →</span>
        </RouterLink>
      </li>
      <li>
        <RouterLink :to="'/admin/paperera'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Paperera</h2>
          <p>Convocatòries esborrades: recuperar-les o esborrar-les definitivament.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre →</span>
        </RouterLink>
      </li>
      <li>
        <RouterLink :to="'/admin/partits'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Partits i opcions</h2>
          <p>Catàleg de formacions amb sigles i color. No es poden esborrar: es desactiven.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre →</span>
        </RouterLink>
      </li>
      <li>
        <RouterLink :to="'/admin/partits-equivalents'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Partits equivalents</h2>
          <p>Relaciona les sigles d’un mateix partit en convocatòries diferents (JUNTS = JxCAT) per comparar-ne els vots.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre →</span>
        </RouterLink>
      </li>
      <li>
        <RouterLink :to="'/admin/migracio'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Migració de dades</h2>
          <p>Càrrega única del catàleg de partits i de l’històric de convocatòries des dels CSV d’Oracle.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre →</span>
        </RouterLink>
      </li>
      <li>
        <RouterLink :to="'/admin/auditoria'" class="card targeta-enllac">
          <h2 class="targeta-enllac__titol">Auditoria</h2>
          <p>Accessos, consultes i canvis de cada usuari, amb filtres i exportació en CSV.</p>
          <span class="boto boto--principal targeta-enllac__boto" aria-hidden="true">Obre →</span>
        </RouterLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.targetes {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 1rem;
}
</style>
