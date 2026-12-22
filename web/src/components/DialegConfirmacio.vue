<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { confirmacio } from '../composables/accio'

// Diàleg modal únic per confirmar accions: missatge, detall i, si cal, escriure el codi, un motiu
// o marcar una casella (doble confirmació). Esc o «Cancel·la» no fan res.
const dialeg = ref<HTMLDialogElement | null>(null)
const codi = ref('')
const motiu = ref('')
const marcat = ref(false)

const actual = computed(() => confirmacio.actual)
const minim = computed(() => (actual.value?.motiu === 'obligatori' ? Math.max(1, actual.value.motiuMinim ?? 1) : 0))
const pot = computed(() => {
  const a = actual.value
  if (!a) return false
  if (a.codi && codi.value.trim() !== a.codi) return false
  if (motiu.value.trim().length < minim.value) return false
  if (a.marca && !marcat.value) return false
  return true
})

watch(actual, async (a) => {
  codi.value = ''
  motiu.value = ''
  marcat.value = false
  await nextTick()
  if (a && !dialeg.value?.open) dialeg.value?.showModal?.()
  if (!a && dialeg.value?.open) dialeg.value?.close?.()
  if (a) dialeg.value?.querySelector<HTMLElement>('input, button.boto--principal, button.boto--perill')?.focus()
})

function accepta() {
  if (pot.value) actual.value?.resol({ motiu: motiu.value.trim() })
}
function cancela() {
  actual.value?.resol(null)
}
</script>

<template>
  <dialog ref="dialeg" class="dialeg" :class="actual?.tipus ? `dialeg--${actual.tipus}` : ''"
    :role="actual?.tipus === 'error' ? 'alertdialog' : undefined"
    aria-labelledby="dialeg-titol" aria-describedby="dialeg-missatge" @cancel.prevent="actual?.nomesAcceptar ? accepta() : cancela()">
    <form v-if="actual" method="dialog" @submit.prevent="accepta">
      <h2 id="dialeg-titol">{{ actual.titol ?? (actual.nomesAcceptar ? 'Avís' : 'Cal confirmar') }}</h2>
      <p id="dialeg-missatge">{{ actual.missatge }}</p>
      <ul v-if="actual.detall.length">
        <li v-for="d in actual.detall" :key="d">{{ d }}</li>
      </ul>
      <div v-if="actual.codi" class="camp">
        <label for="dialeg-codi">Per confirmar, escriu <code>{{ actual.codi }}</code></label>
        <input id="dialeg-codi" v-model="codi" autocomplete="off" spellcheck="false" />
      </div>
      <div v-if="actual.motiu" class="camp">
        <label for="dialeg-motiu">
          Motiu{{ actual.motiu === 'opcional' ? ' (opcional)' : '' }}<template v-if="minim > 1"> (mínim {{ minim }} caràcters)</template>
        </label>
        <input id="dialeg-motiu" v-model="motiu" maxlength="500" />
      </div>
      <div v-if="actual.marca" class="camp camp--check">
        <input id="dialeg-marca" v-model="marcat" type="checkbox" />
        <label for="dialeg-marca">{{ actual.marca }}</label>
      </div>
      <div class="barra">
        <span class="espai" />
        <button v-if="!actual.nomesAcceptar" type="button" class="boto" @click="cancela">Cancel·la</button>
        <button type="submit" class="boto" :class="actual.perill ? 'boto--perill' : 'boto--principal'" :disabled="!pot">
          {{ actual.boto ?? 'Continua' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.dialeg {
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  max-width: 540px;
  width: calc(100% - 32px);
}
.dialeg::backdrop {
  background: rgba(30, 0, 8, 0.35);
}
h2 {
  margin-top: 0;
  color: var(--color-red-dark);
  font-size: 1.15rem;
}
.dialeg--ok {
  border-top: 6px solid var(--color-ok-dark);
}
.dialeg--ok h2 {
  color: var(--color-ok-dark);
}
.dialeg--error {
  border-top: 6px solid var(--color-red);
}
.dialeg--avis {
  border-top: 6px solid var(--color-pending-dark);
}
.dialeg--avis h2 {
  color: var(--color-pending-dark);
}
.camp {
  margin: 0.6rem 0;
}
.camp input:not([type='checkbox']) {
  width: 100%;
}
.espai {
  flex: 1;
}
</style>
