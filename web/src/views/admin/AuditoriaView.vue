<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
// Pantalla «Auditoria»: accessos, consultes i canvis, amb filtres, paginació al
// servidor i exportació CSV. Vista per usuari: els tres orígens junts per ordre de temps.
import BotoTornar from '../../components/BotoTornar.vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  auditoria,
  COLUMNES,
  esError,
  ETIQUETA_PESTANYA,
  textCela,
  type FiltresAuditoria,
  type LiniaTemps,
  type PaginaAuditoria,
  type Pestanya,
} from '../../api/auditoria'
import Avis from '../../components/Avis.vue'
import { useAccio } from '../../composables/accio'

const PESTANYES: Pestanya[] = ['accessos', 'consultes', 'canvis']
const MIDA = 50
// Suggestions for the «type» filter (a datalist: any other value can be typed too).
const SUGGERIMENTS_TIPUS: Record<Pestanya, string[]> = {
  accessos: ['LOGIN', 'LOGIN_FALLIT', 'ACCES_DENEGAT', 'BLOQUEIG', 'LOGOUT', 'SESSIO_REVOCADA'],
  consultes: ['mesa', 'llista_meses', 'convocatoria', 'llista_convocatories', 'cataleg', 'verificacio', 'exportacio', 'auditoria', 'partits_equivalents', 'partits_sense_parella', 'regidors', 'paperera'],
  canvis: ['AVANCOS', 'VOTS', 'ESCRUTAR', 'DESESCRUTAR', 'CANVI_ESTAT', 'INICIALITZAR', 'GENERAR_MESES', 'RELACIONA_PARTITS', 'TREU_PARTIT_EQUIVALENT', 'DESFES_PARTITS_EQUIVALENTS', 'MARCAR_VIGENT', 'PAPERERA', 'RECUPERA_PAPERERA', 'ESBORRAR', 'REGIDORS_DESATS'],
}

const pestanya = ref<Pestanya>('accessos')
const filtres = reactive<FiltresAuditoria>({ usuari: '', des_de: '', fins_a: '', tipus: '', recurs: '', resultat: '' })
const aplicats = ref<FiltresAuditoria>({ ...filtres })
const pagina = ref(1)
const dades = ref<PaginaAuditoria | null>(null)
const linia = ref<LiniaTemps | null>(null)
const { enCurs, error, executa } = useAccio()

const pagines = computed(() => (dades.value ? Math.max(1, Math.ceil(dades.value.total / MIDA)) : 1))
const columnes = computed(() => COLUMNES[pestanya.value])

async function carrega() {
  linia.value = null
  const r = await executa(() => auditoria.pagina(pestanya.value, aplicats.value, pagina.value, MIDA))
  dades.value = r
}

function cerca() {
  aplicats.value = { ...filtres }
  pagina.value = 1
  void carrega()
}

function neteja() {
  Object.assign(filtres, { usuari: '', des_de: '', fins_a: '', tipus: '', recurs: '', resultat: '' })
  cerca()
}

function canviaPestanya(p: Pestanya) {
  pestanya.value = p
  filtres.tipus = ''
  filtres.recurs = ''
  cerca()
}

function anaA(n: number) {
  pagina.value = Math.min(Math.max(1, n), pagines.value)
  void carrega()
}

async function exporta() {
  await executa(async () => {
    await auditoria.exporta(pestanya.value, aplicats.value)
    return true
  })
}

async function veureUsuari(usuari: string) {
  const u = usuari.trim()
  if (!u) return
  filtres.usuari = u
  const r = await executa(() => auditoria.liniaTemps(u, { des_de: filtres.des_de, fins_a: filtres.fins_a }))
  if (r) linia.value = r
}

watch(pagina, () => window.scrollTo?.({ top: 0 }))
onMounted(carrega)
</script>

<template>
  <section aria-labelledby="titol-auditoria">
    <BotoTornar to="/admin" text="Administració" />
    <h1 id="titol-auditoria" class="titol-pagina">Auditoria</h1>
    <p class="ajuda">
      Qui ha entrat a ElecGestió, què ha consultat i què ha canviat. Les consultes es conserven 2 anys; els canvis no
      s’esborren mai.
    </p>

    <div class="pestanyes" role="tablist" aria-label="Origen del registre">
      <button v-for="p in PESTANYES" :id="`tab-${p}`" :key="p" type="button" role="tab"
        :aria-selected="pestanya === p && !linia" aria-controls="panell-auditoria" @click="canviaPestanya(p)">
        {{ ETIQUETA_PESTANYA[p] }}
      </button>
    </div>

    <form class="filtres" aria-label="Filtres de l’auditoria" @submit.prevent="cerca">
      <div class="camp">
        <label for="a-usuari">Usuari</label>
        <input id="a-usuari" v-model="filtres.usuari" type="text" autocomplete="off" maxlength="100" placeholder="p. ex. gestor1" />
      </div>
      <div class="camp">
        <label for="a-des">Des del</label>
        <input id="a-des" v-model="filtres.des_de" type="date" />
      </div>
      <div class="camp">
        <label for="a-fins">Fins al</label>
        <input id="a-fins" v-model="filtres.fins_a" type="date" />
      </div>
      <div class="camp">
        <label for="a-tipus">{{ pestanya === 'consultes' ? 'Tipus' : pestanya === 'canvis' ? 'Acció' : 'Operació' }}</label>
        <input id="a-tipus" v-model="filtres.tipus" type="text" maxlength="60" list="a-tipus-llista" autocomplete="off" />
        <datalist id="a-tipus-llista">
          <option v-for="t in SUGGERIMENTS_TIPUS[pestanya]" :key="t" :value="t" />
        </datalist>
      </div>
      <div class="camp">
        <label for="a-recurs">{{ pestanya === 'accessos' ? 'IP' : 'Recurs o mesa' }}</label>
        <input id="a-recurs" v-model="filtres.recurs" type="text" maxlength="255" />
      </div>
      <div v-if="pestanya !== 'canvis'" class="camp">
        <label for="a-resultat">Resultat</label>
        <select id="a-resultat" v-model="filtres.resultat">
          <option value="">Tots</option>
          <option value="ok">Correcte</option>
          <option value="error">Error o denegat</option>
        </select>
      </div>
      <div class="barra accions">
        <button type="submit" class="boto boto--principal" :disabled="enCurs">Cerca</button>
        <button type="button" class="boto" :disabled="enCurs" @click="neteja">Neteja</button>
        <button type="button" class="boto" :disabled="enCurs || !filtres.usuari.trim()" @click="veureUsuari(filtres.usuari)">
          Vista per usuari
        </button>
        <button type="button" class="boto" :disabled="enCurs || !dades?.total" @click="exporta">Exporta CSV</button>
      </div>
    </form>

    <Avis v-if="error">{{ error }}</Avis>

    <!-- ================================================= vista per usuari -->
    <div v-if="linia" id="panell-auditoria" class="card" aria-labelledby="titol-linia">
      <div class="barra">
        <h2 id="titol-linia" class="subtitol">Activitat de {{ linia.usuari }}</h2>
        <span class="espai" />
        <button type="button" class="boto boto--petit" @click="carrega">Torna a la taula</button>
      </div>
      <p v-if="!linia.items.length">Cap activitat en aquest període.</p>
      <div v-else class="taula-contenidor">
        <table class="taula">
          <caption>{{ linia.items.length }} esdeveniments, del més recent al més antic</caption>
          <thead>
            <tr>
              <th scope="col">Hora</th>
              <th scope="col">Origen</th>
              <th scope="col">Què</th>
              <th scope="col">Recurs</th>
              <th scope="col">Resultat</th>
              <th scope="col">Detall</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(e, i) in linia.items" :key="i">
              <td>{{ textCela('ts', e.ts) }}</td>
              <td>{{ ETIQUETA_PESTANYA[e.font] }}</td>
              <td>{{ e.tipus ?? '—' }}</td>
              <td>{{ e.recurs ?? '—' }}<template v-if="e.id_recurs"> · {{ e.id_recurs }}</template></td>
              <td>{{ e.resultat ?? '—' }}</td>
              <td>{{ e.detall ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ================================================= taula d'una pestanya -->
    <div v-else id="panell-auditoria" role="tabpanel" :aria-labelledby="`tab-${pestanya}`">
      <p v-if="enCurs && !dades">Carregant…</p>
      <template v-else-if="dades">
        <div class="taula-contenidor card">
          <table class="taula taula-auditoria">
            <caption>
              {{ dades.total.toLocaleString('ca-ES') }} registres · pàgina {{ dades.pagina }} de {{ pagines }}
            </caption>
            <thead>
              <tr>
                <th v-for="c in columnes" :key="c.clau" scope="col">{{ c.nom }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!dades.items.length">
                <td :colspan="columnes.length">Cap registre amb aquests filtres.</td>
              </tr>
              <tr v-for="f in dades.items" :key="f.id" :class="{ 'fila-error': esError(pestanya, f) }">
                <td v-for="c in columnes" :key="c.clau"
                  :class="{ llarg: c.clau.startsWith('valor') || c.clau === 'filtros', ua: c.clau === 'user_agent' }"
                  :title="c.clau === 'user_agent' ? textCela(c.clau, f[c.clau]) : undefined">
                  <button v-if="c.clau === 'usuario' && f.usuario" type="button" class="enllac"
                    :aria-label="`Vista per usuari de ${f.usuario}`" @click="veureUsuari(String(f.usuario))">
                    {{ f.usuario }}
                  </button>
                  <template v-else>{{ textCela(c.clau, f[c.clau]) }}</template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <nav class="barra paginacio" aria-label="Paginació">
          <button type="button" class="boto boto--petit" :disabled="enCurs || pagina <= 1" @click="anaA(pagina - 1)">Anterior</button>
          <span>Pàgina {{ pagina }} de {{ pagines }}</span>
          <button type="button" class="boto boto--petit" :disabled="enCurs || pagina >= pagines" @click="anaA(pagina + 1)">Següent</button>
        </nav>
      </template>
    </div>
  </section>
</template>

<style scoped>
.filtres .camp {
  min-width: 9rem;
  flex: 1 1 9rem;
}
.accions {
  flex-basis: 100%;
  flex-wrap: wrap;
  gap: 0.5rem;
}
/* On a phone the table scrolls sideways inside its container instead of squeezing the columns. */
.taula-auditoria {
  min-width: 56rem;
}
.taula-auditoria td {
  vertical-align: top;
  font-size: 0.9rem;
  white-space: nowrap;
}
.taula-auditoria td.llarg {
  white-space: normal;
  min-width: 14rem;
  max-width: 22rem;
  overflow-wrap: anywhere;
}
.taula-auditoria td.ua {
  max-width: 16rem;
  overflow: hidden;
  text-overflow: ellipsis;
}
.fila-error td {
  background: var(--color-pending-light);
}
.enllac {
  background: none;
  border: 0;
  padding: 0;
  font: inherit;
  color: var(--color-red-dark);
  text-decoration: underline;
  cursor: pointer;
}
.paginacio {
  margin-top: 0.75rem;
  gap: 0.75rem;
  align-items: center;
}
</style>
