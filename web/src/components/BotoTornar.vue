<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Back button shown above the page title: same look on every screen.
import { RouterLink } from 'vue-router'

defineProps<{ to: string; text: string }>()
</script>

<template>
  <p class="tornar">
    <RouterLink :to="to" class="boto boto--tornar">
      <span class="boto__icona" aria-hidden="true">←</span>
      <span>Torna a {{ text }}</span>
    </RouterLink>
  </p>
</template>
