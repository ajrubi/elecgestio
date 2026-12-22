<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { ref } from 'vue'

// Especificació del CSV del cens agregat. S'obre des del pas 3.
const props = defineProps<{ codi: string }>()
const dialeg = ref<HTMLDialogElement | null>(null)
const titol = ref<HTMLHeadingElement | null>(null)

interface Columna {
  nom: string
  obligatoria: boolean
  contingut: string
  exemple: string
}
const COLUMNES: Columna[] = [
  { nom: 'dist', obligatoria: true, contingut: 'Districte (0-99). El districte 0 es carrega però no genera meses.', exemple: '01' },
  { nom: 'secc', obligatoria: true, contingut: 'Secció (1-999).', exemple: '003' },
  { nom: 'mesa', obligatoria: true, contingut: 'Lletra de la mesa (A, B, U…) o codi acabat en lletra (0001A).', exemple: 'A' },
  { nom: 'electores', obligatoria: true, contingut: 'Nombre d’electors de la mesa (0-100.000).', exemple: '712' },
  { nom: 'cpro', obligatoria: false, contingut: 'Codi de província.', exemple: '08' },
  { nom: 'lmun', obligatoria: false, contingut: 'Municipi.', exemple: 'Rubí' },
  { nom: 'nlocal', obligatoria: false, contingut: 'Nom del local electoral: és el nom del col·legi.', exemple: 'Escola Exemple' },
  { nom: 'nlocalb', obligatoria: false, contingut: 'Continuació del nom del local (s’afegeix al nom).', exemple: '' },
  { nom: 'infadicional', obligatoria: false, contingut: 'Informació addicional del local.', exemple: '' },
  { nom: 'dirmesa1 … dirmesa4', obligatoria: false, contingut: 'Adreça del local (fins a 4 parts, s’uneixen amb comes). Fa l’enllaç de Google Maps.', exemple: 'C. Exemple, 1' },
]
const PERSONALS =
  'NIE, NOMBRE, APE1, APE2, DOMI1-3, ENTI1-3, CPOSTAL, CPRON, CNMUN, FNAC, SEXO, IDENT, CPOSTAM, NIA, GESCO, NORDEN, NACIONALIDAD, INTENCIONVOTO, EXC'

const PLANTILLA = [
  'dist;secc;mesa;electores;nlocal;dirmesa1',
  '01;001;A;712;Escola Exemple;C. Exemple 1',
  '01;001;B;698;Escola Exemple;C. Exemple 1',
].join('\r\n')

function obre() {
  dialeg.value?.showModal?.()
  // obrir sempre pel principi, amb el focus al títol (lectors de pantalla)
  if (dialeg.value) dialeg.value.scrollTop = 0
  titol.value?.focus?.()
}
function tanca() {
  dialeg.value?.close?.()
}
function descarregaPlantilla() {
  const url = URL.createObjectURL(new Blob([`﻿${PLANTILLA}\r\n`], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `cens-${props.codi}-plantilla.csv`
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <button type="button" class="boto" aria-haspopup="dialog" @click="obre">Format del fitxer</button>
  <dialog ref="dialeg" class="dialeg" aria-labelledby="format-cens-titol" @cancel="tanca">
    <h2 id="format-cens-titol" ref="titol" tabindex="-1">Format del fitxer del cens</h2>
    <ul class="regles">
      <li>Fitxer <strong>CSV</strong> en <strong>UTF-8</strong> o ANSI (Windows-1252), separat per <strong>«;»</strong> (també s’accepta «,»). Màxim 256 KB i 2.000 files.</li>
      <li>La <strong>primera fila</strong> són els noms de les columnes (majúscules o minúscules, en qualsevol ordre).</li>
      <li><strong>Una fila per mesa</strong>, amb el cens ja agregat. No hi pot haver dues files de la mateixa mesa (01-001-A i 1-1-a són la mateixa).</li>
      <li>Es carrega a la convocatòria <strong>{{ codi }}</strong>. La càrrega és <strong>definitiva</strong>: per corregir-la cal esborrar la convocatòria i tornar-la a crear.</li>
      <li><strong>Col·legis:</strong> en generar les meses es crea un col·legi per cada local (<code>nlocal</code>) i adreça (<code>dirmesa1..4</code>) diferents, amb l’enllaç a Google Maps. Les meses sense local queden sense col·legi.</li>
      <li>Primer es valida i es mostra el resum per districte. No es carrega res fins que el fitxer no té cap error i ho confirmes.</li>
    </ul>

    <div class="taula-contenidor">
      <table class="taula">
        <caption>Columnes</caption>
        <thead>
          <tr>
            <th scope="col">Columna</th>
            <th scope="col">Obligatòria</th>
            <th scope="col">Contingut</th>
            <th scope="col">Exemple</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in COLUMNES" :key="c.nom">
            <th scope="row"><code>{{ c.nom }}</code></th>
            <td>{{ c.obligatoria ? 'Sí' : 'No' }}</td>
            <td>{{ c.contingut }}</td>
            <td><code v-if="c.exemple">{{ c.exemple }}</code></td>
          </tr>
        </tbody>
      </table>
    </div>

    <p class="avis-personals">
      <strong>No s’accepten dades personals.</strong> Si el fitxer té alguna d’aquestes columnes, es rebutja sencer:
      <code>{{ PERSONALS }}</code>. Qualsevol altra columna desconeguda també és un error.
    </p>

    <h3>Exemple</h3>
    <pre class="exemple">{{ PLANTILLA }}</pre>

    <div class="barra">
      <button type="button" class="boto" @click="descarregaPlantilla">Descarrega una plantilla</button>
      <span class="espai" />
      <button type="button" class="boto boto--principal" @click="tanca">Tanca</button>
    </div>
  </dialog>
</template>

<style scoped>
.dialeg {
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  max-width: 820px;
  width: calc(100% - 32px);
  max-height: calc(100vh - 48px);
  overflow-y: auto;
}
.dialeg::backdrop {
  background: rgba(30, 0, 8, 0.35);
}
h2 {
  margin-top: 0;
  color: var(--color-red-dark);
  font-size: 1.2rem;
}
h3 {
  font-size: 1rem;
  margin: 1rem 0 0.4rem;
}
.regles {
  padding-left: 1.2rem;
  line-height: 1.5;
}
.avis-personals {
  font-size: 0.9rem;
}
.avis-personals code {
  word-break: break-word;
}
.exemple {
  background: var(--color-surface-alt, #f6f1f2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  padding: 0.6rem 0.8rem;
  overflow-x: auto;
  font-size: 0.85rem;
}
</style>
