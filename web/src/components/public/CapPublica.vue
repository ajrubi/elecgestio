<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Capçalera comuna de la part pública: convocatòria, pestanyes, actualització i avisos per mòdul.
import { RouterLink } from 'vue-router'
import type { ConvocatoriaPublica } from '../../api/public'
import Avis from '../Avis.vue'

defineProps<{ conv: ConvocatoriaPublica; carregant: boolean; error: string | null }>()
const emit = defineEmits<{ actualitza: [] }>()

// Informació pública amb tres apartats.
const PESTANYES = [
  { to: '/', nom: 'Participació' },
  { to: '/vots', nom: 'Vots a partits' },
  { to: '/meses', nom: 'Resum per mesa i partits' },
]
const data = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('ca', { dateStyle: 'long' })
</script>

<template>
  <div class="cap-publica">
    <h1 class="titol-pagina">{{ conv.nombre }}</h1>
    <p class="subtitol-conv">
      {{ conv.tipus }} · {{ data(conv.fecha) }}
      <template v-if="!conv.vigent"> · convocatòria més recent amb dades publicades</template>
    </p>
    <nav class="pestanyes" aria-label="Apartats de les dades de la convocatòria">
      <RouterLink v-for="p in PESTANYES" :key="p.to" :to="p.to" class="pestanya" active-class="" exact-active-class="pestanya--activa">
        {{ p.nom }}
      </RouterLink>
    </nav>
    <div class="actualitzacio">
      <span>Actualitzat a les {{ conv.actualitzat }} · s’actualitza sol cada 10 s</span>
      <button type="button" class="boto boto--petit" :disabled="carregant" @click="emit('actualitza')">Actualitza ara</button>
      <!-- Descàrrega CSV i PDF de la pantalla -->
      <div v-if="$slots.eines" class="actualitzacio__eines"><slot name="eines" /></div>
    </div>
    <Avis v-if="error" tipus="avis">{{ error }}</Avis>
    <Avis v-if="(conv.participacio.visible && conv.participacio.dades_de_prova) || (conv.escrutini.visible && conv.escrutini.dades_de_prova)" tipus="avis">
      DADES DE PROVA:
      <template v-if="conv.participacio.dades_de_prova && conv.escrutini.dades_de_prova">la participació i l’escrutini estan en proves.</template>
      <template v-else-if="conv.participacio.dades_de_prova">la participació està en proves.</template>
      <template v-else>l’escrutini està en proves.</template>
      No són resultats reals.
    </Avis>
  </div>
</template>

<style scoped>
.subtitol-conv {
  margin: -0.5rem 0 0.75rem;
  color: var(--color-text-muted);
}
.pestanyes {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}
.pestanya {
  padding: 0.4rem 1rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  text-decoration: none;
  font-weight: 600;
}
.pestanya--activa {
  background: var(--color-red);
  border-color: var(--color-red);
  color: var(--color-white);
}
.actualitzacio {
  display: flex;
  gap: 0.75rem;
  align-items: center;
  flex-wrap: wrap;
  margin: 0.75rem 0;
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.actualitzacio__eines {
  margin-left: auto;
}
</style>
