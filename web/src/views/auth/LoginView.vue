<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../api/http'
import { rutaSegura } from '../../router'
import { useSessioStore } from '../../stores/sessio'

const store = useSessioStore()
const route = useRoute()
const router = useRouter()

const usuari = ref('')
const contrasenya = ref('')
const enviant = ref(false)
const error = ref<string | null>(null)
const denegat = ref(false)
const caducada = computed(() => route.query.caducada === '1')

async function enviar() {
  if (enviant.value) return
  error.value = null
  denegat.value = false
  if (!usuari.value.trim() || !contrasenya.value) {
    error.value = 'Escriu l’usuari i la contrasenya.'
    return
  }
  enviant.value = true
  try {
    const s = await store.entrar(usuari.value.trim(), contrasenya.value)
    const desti = rutaSegura(route.query.tornar) ?? (s.rol === 'admin' ? '/admin' : '/gestio')
    await router.replace(desti)
  } catch (e) {
    denegat.value = e instanceof ApiError && e.status === 403
    error.value = e instanceof ApiError ? e.message : 'No s’ha pogut contactar amb el servei.'
  } finally {
    contrasenya.value = ''
    enviant.value = false
  }
}
</script>

<template>
  <section class="card login" aria-labelledby="titol-login">
    <h1 id="titol-login">Inicia la sessió</h1>
    <p class="ajuda">Fes servir el teu usuari i contrasenya de l’Ajuntament (els mateixos de l’ordinador).</p>
    <p v-if="caducada && !error" class="avis" role="status">La sessió ha caducat. Torna a entrar.</p>

    <form novalidate @submit.prevent="enviar">
      <label for="usuari">Usuari</label>
      <input
        id="usuari"
        v-model="usuari"
        name="username"
        type="text"
        autocomplete="username"
        autocapitalize="none"
        spellcheck="false"
        maxlength="256"
        required
        :aria-invalid="error && !denegat ? 'true' : undefined"
      />

      <label for="contrasenya">Contrasenya</label>
      <input
        id="contrasenya"
        v-model="contrasenya"
        name="password"
        type="password"
        autocomplete="current-password"
        maxlength="256"
        required
      />

      <p v-if="error" class="error" :class="{ 'error--denegat': denegat }" role="alert">{{ error }}</p>

      <button type="submit" class="boto" :disabled="enviant">
        {{ enviant ? 'Comprovant…' : 'Entra' }}
      </button>
    </form>
  </section>
</template>

<style scoped>
.login {
  max-width: 420px;
  margin: 2rem auto;
}
h1 {
  margin-top: 0;
  color: var(--color-red-dark);
}
.ajuda {
  color: var(--color-text-muted);
  margin-top: 0;
}
form {
  display: grid;
  gap: 0.4rem;
}
label {
  font-weight: 600;
  margin-top: 0.5rem;
}
input {
  font: inherit;
  padding: 0.55rem 0.7rem;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--color-white);
}
.boto {
  margin-top: 1rem;
  font: inherit;
  font-weight: 600;
  padding: 0.6rem 1rem;
  border: 0;
  border-radius: 999px;
  background: var(--color-red);
  color: var(--color-white);
  cursor: pointer;
}
.boto:disabled {
  opacity: 0.7;
  cursor: progress;
}
.error {
  margin: 0.5rem 0 0;
  padding: 0.5rem 0.75rem;
  border-radius: 8px;
  background: var(--color-red-light);
  color: var(--color-red-dark);
  font-weight: 600;
}
.avis {
  padding: 0.5rem 0.75rem;
  border-radius: 8px;
  background: var(--color-pending-light);
  color: var(--color-pending-dark);
}
</style>
