<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, nextTick, reactive, ref } from 'vue'
import { opcions, type Opcio } from '../../api/admin'
import { useAccio } from '../../composables/accio'
import { contrastBaix, normalitzaColor } from '../../utils/colors'
import Avis from '../Avis.vue'

// Alta d'una formació al catàleg sense sortir del pas 5 (mateixes regles que «Partits i opcions»).
const emit = defineEmits<{ creat: [opcio: Opcio] }>()
const dialeg = ref<HTMLDialogElement | null>(null)
const primer = ref<HTMLInputElement | null>(null)
const { enCurs, error, executa } = useAccio()

const buit = () => ({ siglas: '', nombre: '', color: '#BDBDBD', clase: 'P' as 'P' | 'N', principal: false })
const form = reactive(buit())
const colorValid = computed(() => normalitzaColor(form.color))
const avisContrast = computed(() => colorValid.value !== null && contrastBaix(colorValid.value))

/** Opens the dialog; the text typed in the search becomes the sigles. */
async function obre(text = '') {
  Object.assign(form, buit(), { siglas: text.trim().toUpperCase().slice(0, 60) })
  error.value = null
  dialeg.value?.showModal?.()
  await nextTick()
  primer.value?.focus?.()
}

function tanca() {
  dialeg.value?.close?.()
}

async function desa() {
  if (!form.siglas.trim() || !form.nombre.trim()) {
    error.value = 'Les sigles i el nom són obligatoris.'
    return
  }
  if (!colorValid.value) {
    error.value = 'El color ha de ser un valor hexadecimal com #DA291C.'
    return
  }
  const dades = {
    siglas: form.siglas.trim(),
    nombre: form.nombre.trim(),
    color: colorValid.value,
    clase: form.clase,
    principal: form.principal,
  }
  const r = await executa((flags) => opcions.crea({ ...dades, confirmar_duplicat: !!flags.confirmar_duplicat }))
  if (r) {
    emit('creat', r)
    tanca()
  }
}

defineExpose({ obre })
</script>

<template>
  <dialog ref="dialeg" class="dialeg" aria-labelledby="alta-partit-titol" @cancel="tanca">
    <form @submit.prevent="desa">
      <h2 id="alta-partit-titol">Nova formació al catàleg</h2>
      <p class="ajuda">Es dona d’alta al catàleg i s’afegeix al final de la llista d’aquesta convocatòria.</p>
      <Avis v-if="error">{{ error }}</Avis>
      <div class="graella">
        <div class="camp">
          <label for="ap-sigles">Sigles</label>
          <input id="ap-sigles" ref="primer" v-model="form.siglas" maxlength="60" required />
        </div>
        <div class="camp ample">
          <label for="ap-nom">Nom</label>
          <input id="ap-nom" v-model="form.nombre" maxlength="255" required />
        </div>
        <div class="camp">
          <label for="ap-color">Color</label>
          <div class="color">
            <input type="color" :value="colorValid ?? '#000000'" aria-label="Selector de color"
              @input="form.color = ($event.target as HTMLInputElement).value.toUpperCase()" />
            <input id="ap-color" v-model="form.color" maxlength="7" required
              :aria-invalid="colorValid ? undefined : 'true'" />
          </div>
        </div>
        <div class="camp">
          <label for="ap-classe">Classe</label>
          <select id="ap-classe" v-model="form.clase">
            <option value="P">Partit</option>
            <option value="N">Candidatura / resposta</option>
          </select>
        </div>
        <div class="camp camp--check">
          <input id="ap-principal" v-model="form.principal" type="checkbox" />
          <label for="ap-principal">Partit principal (estadístiques)</label>
        </div>
      </div>
      <p v-if="avisContrast" class="avis-contrast" role="status">
        Aquest color té poc contrast amb el fons blanc: a les gràfiques es veurà poc.
      </p>
      <div class="barra">
        <span class="espai" />
        <button type="button" class="boto" @click="tanca">Cancel·la</button>
        <button type="submit" class="boto boto--principal" :disabled="enCurs">Dona d’alta i afegeix</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.dialeg {
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  max-width: 640px;
  width: calc(100% - 32px);
}
.dialeg::backdrop {
  background: rgba(30, 0, 8, 0.35);
}
h2 {
  margin-top: 0;
  color: var(--color-red-dark);
  font-size: 1.2rem;
}
.graella {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr));
  gap: 0.75rem;
  align-items: end;
}
.ample {
  grid-column: 1 / -1;
}
.color {
  display: flex;
  gap: 0.4rem;
  align-items: center;
}
.color input[type='color'] {
  width: 2.6rem;
  height: 2.2rem;
  padding: 0;
}
.avis-contrast {
  font-size: 0.9rem;
  color: var(--color-pending-dark);
}
.espai {
  flex: 1;
}
</style>
