<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ETIQUETA_ROL, useSessioStore } from '../stores/sessio'

const store = useSessioStore()
const router = useRouter()
const route = useRoute()
/** The section button stays highlighted on every screen of that section. */
const a = (prefix: string) => route.path === prefix || route.path.startsWith(`${prefix}/`)
/** The public data of the convocatòria (Dades convocatòria) is every page without a role, except
 * the login ones. From those, the button goes back to the data; from the data, to the login. */
const esAcces = () => ['/entrar', '/acces-denegat'].some((p) => route.path.startsWith(p))
const esPublica = () => !route.meta.rol && !esAcces()
const sortint = ref(false)

async function sortir() {
  sortint.value = true
  try {
    await store.sortir()
  } catch {
    /* encara que l'API falli, la sessió local es descarta */
  } finally {
    sortint.value = false
    await router.push('/')
  }
}
</script>

<template>
  <div v-if="store.sessio" class="sessio">
    <nav aria-label="Seccions" class="nav">
      <RouterLink to="/" :class="{ 'router-link-active': esPublica() }" :aria-current="esPublica() ? 'page' : undefined">Dades convocatòria</RouterLink>
      <RouterLink to="/gestio" :class="{ 'router-link-active': a('/gestio') }" :aria-current="a('/gestio') ? 'page' : undefined">Gestió</RouterLink>
      <RouterLink v-if="store.esAdmin" to="/admin" :class="{ 'router-link-active': a('/admin') }" :aria-current="a('/admin') ? 'page' : undefined">Administració</RouterLink>
    </nav>
    <span class="usuari">
      <span class="nom">{{ store.sessio.nom }}</span>
      <span class="rol" :class="`rol--${store.sessio.rol}`">{{ ETIQUETA_ROL[store.sessio.rol] }}</span>
    </span>
    <button type="button" class="sortir" :disabled="sortint" @click="sortir">Tanca la sessió</button>
  </div>
  <nav v-else aria-label="Accés" class="nav">
    <RouterLink v-if="esAcces()" to="/" class="dades">Dades convocatòria</RouterLink>
    <RouterLink v-else to="/entrar" class="entrar">Accés gestió</RouterLink>
  </nav>
</template>

<style scoped>
.sessio {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}
.nav {
  display: flex;
  gap: 0.5rem;
}
.nav a {
  padding: 0.3rem 0.9rem;
  color: var(--color-text);
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  text-decoration: none;
  font-weight: 600;
}
.nav a:hover {
  border-color: var(--color-red-dark);
}
.nav a.router-link-active {
  background: var(--color-red);
  border-color: var(--color-red);
  color: var(--color-white);
}
.usuari {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}
.nom {
  font-weight: 600;
}
.rol {
  font-size: 0.8rem;
  padding: 0.1rem 0.55rem;
  border-radius: 999px;
  background: var(--color-red-light);
  color: var(--color-red-dark);
}
.rol--gestio {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.sortir {
  font: inherit;
  padding: 0.3rem 0.8rem;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: var(--color-white);
  cursor: pointer;
}
/* «Accés gestió» és un botó com els del menú de gestió. */
.nav a.entrar {
  display: inline-block;
}
</style>
