<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import BotoTornar from '../../components/BotoTornar.vue'
import { computed, onMounted, ref } from 'vue'
import {
  migracio,
  type EstatMigracio,
  type FitxerMigracio,
  type PasMigracio,
  type ResumPas,
} from '../../api/admin'
import Avis from '../../components/Avis.vue'
import SelectorFitxer from '../../components/SelectorFitxer.vue'
import { confirma, useAccio } from '../../composables/accio'
import { llegeixText } from '../../utils/fitxer'

// Migració de les dades d'Oracle a partir d'exportacions CSV, pas a pas.
const MAX_BYTES = 8 * 1024 * 1024
const estat = ref<EstatMigracio | null>(null)
const contingut = ref<string | null>(null)
const nom = ref('')
const errorFitxer = ref<string | null>(null)
const resum = ref<ResumPas | null>(null)
const missatge = ref<string | null>(null)
const { enCurs, error, errorsDetall, executa } = useAccio()

interface Descripcio {
  ordre: number
  titol: string
  finalitat: string
  desti: string
  claus: string[]
}
const DESCRIPCIO: Record<FitxerMigracio, Descripcio> = {
  opcions: {
    ordre: 1,
    titol: 'Catàleg de partits',
    finalitat:
      'Totes les formacions que s’han presentat alguna vegada, amb les sigles i el color. Les altres taules hi fan referència per IDOPC.',
    desti: 'Catàleg de partits (Administració → Partits i opcions).',
    claus: [
      'IDOPC: identificador; es conserva.',
      'COLOR: es normalitza a #RRGGBB; si no és vàlid, gris #BDBDBD (avís).',
      'IMPORTANT: partit principal (−1/1 = sí).',
      'Sigles repetides: només queda activa la de l’IDOPC més alt.',
    ],
  },
  convocatories: {
    ordre: 2,
    titol: 'Convocatòries',
    finalitat: 'Una fila per convocatòria històrica: tipus, codi, nom, data, regidors i hores dels avanços.',
    desti: 'Convocatòries (amb els dos mòduls en TANCADA, o la vigent en OBERTA si CERRADA = 0).',
    claus: [
      'IDCONV: identificador de la convocatòria; es conserva.',
      'CERRADA: 1 = històrica (tancada); 0 = vigent (només n’hi pot haver una i no hi pot haver cap altra de vigent).',
      'HORAAVANCE3 buida → 2 avanços.',
      'Les columnes ESTADO, NUMOPC i ID_PROCESO s’ignoren.',
    ],
  },
  opcions_convocatoria: {
    ordre: 3,
    titol: 'Partits de cada convocatòria',
    finalitat:
      'Quins partits es van presentar a cada convocatòria, en quin ordre (ENTEL), amb quin color i amb quins resultats oficials.',
    desti: 'Llista de partits de la convocatòria i resultats històrics (regidors, vots i percentatges).',
    claus: [
      'IDCONV + IDOPC: han d’existir (passos 1 i 2 aplicats).',
      'ORDEN: ordre a l’acta, sense repetir dins la convocatòria.',
      'COLOR buit → el del catàleg.',
    ],
  },
  meses: {
    ordre: 4,
    titol: 'Meses',
    finalitat: 'Les meses de cada convocatòria amb el cens, l’obertura, els avanços, els blancs, els nuls i el total escrutat.',
    desti: 'Meses de la convocatòria (els col·legis històrics no es migren).',
    claus: [
      'IDTAULA: identificador de la mesa; es conserva (els vots hi fan referència).',
      'ABIERTA i COMUNICADA: −1/1 = sí.',
      'Els avanços han d’anar en ordre i cap avanç ni VOTSTAULA pot superar el CENSO.',
    ],
  },
  vots: {
    ordre: 5,
    titol: 'Vots per mesa',
    finalitat: 'Els vots de cada partit a cada mesa.',
    desti: 'Vots de la mesa (el que es veu als resultats i a dades obertes).',
    claus: [
      'IDTAULA ha de ser a les meses migrades (pas 4) i IDOPC a la llista de partits de la mateixa convocatòria (pas 3).',
      'Si VOTSTAULA no coincideix amb vots + blancs + nuls es manté VOTSTAULA i surt un avís.',
    ],
  },
}

const ESBORRA: Record<FitxerMigracio, string> = {
  opcions: 'els partits migrats',
  convocatories: 'les convocatòries migrades',
  opcions_convocatoria: 'la llista de partits i els resultats històrics de les convocatòries migrades',
  meses: 'les meses de les convocatòries migrades',
  vots: 'els vots de les meses de les convocatòries migrades',
}
const ETIQUETES: Record<string, string> = {
  opcions: 'Opcions',
  actives: 'Actives',
  principals: 'Principals',
  convocatories: 'Convocatòries',
  vigents: 'Vigents',
  resultats: 'Resultats històrics',
  meses: 'Meses',
  cens: 'Cens',
  avanc1: 'Avanç 1',
  avanc2: 'Avanç 2',
  avanc3: 'Avanç 3',
  blancs: 'Blancs',
  nuls: 'Nuls',
  total: 'Total vots',
  registres: 'Registres',
  vots: 'Vots partits',
  resultats_historics: 'Resultats històrics',
}
const CAMPS_FINAL = ['meses', 'cens', 'avanc1', 'avanc2', 'avanc3', 'nuls', 'blancs', 'total', 'vots', 'opcions'] as const

const seguent = computed(() => estat.value?.seguent ?? null)
const aplicats = computed(() => estat.value?.fitxers.filter((f) => f.aplicat).length ?? 0)
const potAplicar = computed(
  () => !!resum.value && !resum.value.aplicat && resum.value.total_errors === 0 && resum.value.files > 0 && !!contingut.value,
)
const columnesMostra = computed(() => (resum.value?.mostra.length ? Object.keys(resum.value.mostra[0]) : []))

function situacio(f: PasMigracio): 'aplicat' | 'seguent' | 'pendent' {
  if (f.aplicat) return 'aplicat'
  return f.clau === seguent.value ? 'seguent' : 'pendent'
}
const TEXT_SITUACIO = { aplicat: 'Aplicat', seguent: 'Següent', pendent: 'Pendent' } as const

function reinicia() {
  contingut.value = null
  nom.value = ''
  errorFitxer.value = null
}

async function carrega() {
  const e = await executa(() => migracio.estat())
  if (e) estat.value = e
}

onMounted(carrega)

async function tria(fitxer: File | null) {
  resum.value = null
  missatge.value = null
  reinicia()
  if (!fitxer) return
  if (fitxer.size > MAX_BYTES) {
    errorFitxer.value = 'El fitxer és massa gran (màxim 8 MB).'
    return
  }
  nom.value = fitxer.name
  contingut.value = await llegeixText(fitxer)
}

async function valida() {
  if (!seguent.value || !contingut.value) return
  const pas = seguent.value
  const text = contingut.value
  missatge.value = null
  resum.value = await executa(() => migracio.pas(pas, text, false))
}

async function aplica() {
  if (!seguent.value || !contingut.value || !resum.value) return
  const pas = seguent.value
  const text = contingut.value
  const d = DESCRIPCIO[pas]
  const ok = await confirma({
    titol: `Aplicar el pas ${d.ordre} · ${d.titol}`,
    missatge: `S’incorporaran ${fmt(resum.value.files)} registres de ${resum.value.taula} en una transacció. Es pot desfer mentre sigui l’últim pas aplicat.`,
    detall: resum.value.avisos.length ? [`${resum.value.avisos.length} avisos revisats`] : [],
    boto: `Aplica el pas ${d.ordre}`,
  })
  if (!ok) return
  const r = await executa(() => migracio.pas(pas, text, true))
  if (r?.aplicat) {
    resum.value = r
    reinicia()
    await carrega()
  }
}

async function desfes(pas: FitxerMigracio) {
  const ok = await confirma({
    titol: `Desfer el pas ${DESCRIPCIO[pas].ordre}`,
    missatge: `Es borraran ${ESBORRA[pas]}. Segur que vols desfer aquest pas?`,
    boto: 'Desfés el pas',
    perill: true,
  })
  if (!ok) return
  const r = await executa(() => migracio.desfer(pas))
  if (r) {
    estat.value = r
    resum.value = null
    reinicia()
    missatge.value = `S’ha desfet el pas de ${DESCRIPCIO[pas].titol.toLowerCase()} (${fmt(r.esborrats)} registres esborrats).`
  }
}

const fmt = (n: number) => n.toLocaleString('ca')
const valor = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : typeof v === 'boolean' ? (v ? 'sí' : 'no') : String(v))
const dataHora = (d: string) => d.slice(0, 16).replace('T', ' ')
</script>

<template>
  <section aria-labelledby="titol-migracio">
    <BotoTornar to="/admin" text="Administració" />
    <h1 id="titol-migracio" class="titol-pagina">Migració de dades</h1>
    <div class="card intro">
      <p>
        Càrrega del catàleg de partits i de l’<strong>històric de convocatòries</strong> (meses, vots i resultats) a
        partir de les exportacions de les taules d’Oracle <code>ELEC</code>, <strong>fitxer a fitxer</strong>. Les
        convocatòries noves no passen per aquí: es creen amb l’assistent i el cens es carrega en CSV a cada convocatòria.
      </p>
      <ol class="passos-mig">
        <li>Exporta les cinc taules a CSV <strong>amb capçalera</strong> i els noms de columna d’Oracle, separades per «;»
          (o «,»), en UTF-8 o ANSI.</li>
        <li>Els passos van <strong>en ordre</strong>: només es pot treballar amb el pas següent.</li>
        <li>Puja el fitxer del pas i prem <strong>Valida el fitxer</strong>. No s’escriu res: veuràs els errors (línia),
          els avisos, una <strong>mostra dels registres</strong> que s’incorporaran i el resum per convocatòria.</li>
        <li><strong>Aplica el pas</strong> i confirma-ho. Es fa en una transacció i només si la conciliació del
          pas (fitxer = BD) dona diferència 0. Es conserven els identificadors d’Oracle.</li>
        <li>Si un pas aplicat no és correcte, <strong>desfés l’últim pas</strong>, corregeix el fitxer i torna’l a aplicar.</li>
      </ol>
    </div>

    <Avis v-if="error" :detall="errorsDetall">{{ error }}</Avis>
    <Avis v-if="missatge" tipus="ok">{{ missatge }}</Avis>

    <template v-if="estat">
      <Avis v-if="estat.aplicada" tipus="ok">
        Migració completa: els cinc passos aplicats (darrer, {{ dataHora(estat.aplicada.data) }}, {{ estat.aplicada.usuari }}).
      </Avis>
      <p v-else class="progres" aria-live="polite">{{ aplicats }} de {{ estat.fitxers.length }} passos aplicats.</p>

      <ol class="fitxers">
        <li
          v-for="f in estat.fitxers"
          :key="f.clau"
          class="card pas"
          :class="`pas--${situacio(f)}`"
          :data-pas="f.clau"
        >
          <div class="pas-cap">
            <h2><span class="ordre">{{ f.ordre }}</span> {{ DESCRIPCIO[f.clau].titol }} <code>{{ f.taula }}</code></h2>
            <span class="etiqueta" :class="`etiqueta--${situacio(f)}`">{{ TEXT_SITUACIO[situacio(f)] }}</span>
          </div>
          <p class="finalitat">{{ DESCRIPCIO[f.clau].finalitat }}</p>
          <p class="desti"><strong>Es carrega a:</strong> {{ DESCRIPCIO[f.clau].desti }}</p>
          <details class="detalls">
            <summary>Regles i columnes</summary>
            <ul>
              <li v-for="c in DESCRIPCIO[f.clau].claus" :key="c">{{ c }}</li>
            </ul>
            <p class="columnes">
              Columnes: <code>{{ f.obligatories.map((c) => c.toUpperCase()).join(';') }}</code>
              <template v-if="f.opcionals.length">
                · opcionals <code>{{ f.opcionals.map((c) => c.toUpperCase()).join(';') }}</code>
              </template>
              <template v-if="f.ignorades.length">
                · s’ignoren <code>{{ f.ignorades.map((c) => c.toUpperCase()).join(';') }}</code>
              </template>
            </p>
          </details>

          <!-- pas aplicat -->
          <template v-if="f.aplicat">
            <p class="aplicat-info">
              Aplicat el {{ dataHora(f.aplicat.data) }} per {{ f.aplicat.usuari }}<template v-if="f.aplicat.files !== null">
                · {{ fmt(f.aplicat.files) }} registres</template>.
            </p>
            <div v-if="estat.pot_desfer === f.clau" class="desfer">
              <button type="button" class="boto" aria-haspopup="dialog" :disabled="enCurs" @click="desfes(f.clau)">
                Desfés aquest pas…
              </button>
            </div>
          </template>

          <!-- pas següent -->
          <template v-else-if="situacio(f) === 'seguent'">
            <SelectorFitxer :id="`mig-${f.clau}`" :etiqueta="`Fitxer de ${f.taula}`" ajuda="CSV, màxim 8 MB"
              :disabled="enCurs" @tria="tria" />
            <Avis v-if="errorFitxer">{{ errorFitxer }}</Avis>
            <div class="barra">
              <button type="button" class="boto boto--principal" :disabled="enCurs || !contingut" @click="valida">
                Valida el fitxer
              </button>
            </div>
          </template>
          <p v-else class="pendent-info">Primer cal aplicar el pas {{ f.ordre - 1 }}.</p>

          <!-- resultat de la validació o de l'aplicació d'aquest pas -->
          <div v-if="resum && resum.pas === f.clau" class="resultat">
            <Avis v-if="resum.aplicat" tipus="ok">
              Pas aplicat: {{ fmt(resum.files) }} registres. La conciliació del pas quadra.
            </Avis>
            <Avis v-else-if="resum.total_errors" :detall="resum.errors.map((e) => (e.linia ? `Línia ${e.linia}: ${e.error}` : e.error))">
              {{ nom }}: {{ resum.total_errors }} errors. Corregeix el fitxer i torna a validar.
            </Avis>
            <Avis v-else-if="resum.files === 0">El fitxer no té cap registre per incorporar.</Avis>
            <Avis v-else tipus="ok">Fitxer correcte. Revisa els registres i el resum abans d’aplicar.</Avis>
            <Avis v-if="resum.avisos.length" tipus="avis" :detall="resum.avisos">
              {{ resum.avisos.length }} avisos (no impedeixen aplicar el pas).
            </Avis>

            <dl class="resum">
              <div><dt>Registres</dt><dd>{{ fmt(resum.files) }}</dd></div>
              <div v-for="(n, k) in resum.files_extra" :key="k"><dt>{{ ETIQUETES[k] ?? k }}</dt><dd>{{ fmt(n) }}</dd></div>
            </dl>

            <div class="taula-contenidor">
              <table class="taula">
                <caption>
                  Resum{{ resum.aplicat ? ' (entre parèntesis, diferència BD − fitxer)' : ' del fitxer' }}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Convocatòria</th>
                    <th v-for="c in resum.camps" :key="c" scope="col" class="num">{{ ETIQUETES[c] ?? c }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="ctl in resum.controls" :key="String(ctl.id)">
                    <th scope="row">{{ ctl.codi }}</th>
                    <td v-for="c in resum.camps" :key="c" class="num">
                      {{ fmt(ctl[c] as number) }}
                      <span v-if="ctl.diferencies" :class="ctl.diferencies[c] ? 'dif dif--ko' : 'dif'">
                        ({{ ctl.diferencies[c] }})
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-if="resum.mostra.length" class="taula-contenidor mostra">
              <table class="taula">
                <caption>
                  Registres que s’incorporen
                  <template v-if="resum.mostra.length < resum.files">
                    (primers {{ fmt(resum.mostra.length) }} de {{ fmt(resum.files) }})
                  </template>
                </caption>
                <thead>
                  <tr>
                    <th v-for="c in columnesMostra" :key="c" scope="col">{{ c }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(fila, i) in resum.mostra" :key="i">
                    <td v-for="c in columnesMostra" :key="c">{{ valor(fila[c]) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <template v-if="potAplicar">
              <button type="button" class="boto boto--principal" aria-haspopup="dialog" :disabled="enCurs" @click="aplica">
                Aplica el pas {{ f.ordre }}…
              </button>
            </template>
          </div>
        </li>
      </ol>

      <div v-if="estat.conciliacio.length" class="card">
        <h2>Conciliació de les convocatòries migrades</h2>
        <p class="nota">Xifres llegides de la BD. Participació = total de vots / cens.</p>
        <div class="taula-contenidor">
          <table class="taula">
            <caption class="sr-only">Conciliació per convocatòria</caption>
            <thead>
              <tr>
                <th scope="col">Codi</th>
                <th v-for="c in CAMPS_FINAL" :key="c" scope="col" class="num">{{ ETIQUETES[c] ?? c }}</th>
                <th scope="col" class="num">Participació</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="ctl in estat.conciliacio" :key="ctl.id">
                <th scope="row">{{ ctl.codi }}</th>
                <td v-for="c in CAMPS_FINAL" :key="c" class="num">{{ fmt(ctl[c]) }}</td>
                <td class="num">{{ ctl.participacio === null ? '—' : `${ctl.participacio.toLocaleString('ca')} %` }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.intro p {
  margin-top: 0;
}
.passos-mig {
  margin: 0;
  padding-left: 1.3rem;
  line-height: 1.6;
}
.ordre {
  display: inline-grid;
  place-items: center;
  width: 1.6rem;
  height: 1.6rem;
  border-radius: 50%;
  background: var(--color-red-light);
  color: var(--color-red-dark);
  font-size: 0.9rem;
  margin-right: 0.2rem;
}
h2 code {
  font-size: 0.8rem;
  color: var(--color-text-muted);
  font-weight: 400;
}
.finalitat {
  margin: 0.3rem 0;
}
.desti {
  margin: 0.3rem 0;
  font-size: 0.9rem;
}
.detalls {
  font-size: 0.88rem;
  margin: 0.4rem 0;
}
.detalls summary {
  cursor: pointer;
  font-weight: 600;
}
.detalls ul {
  padding-left: 1.2rem;
  margin: 0.3rem 0;
}
h2 {
  margin: 0 0 0.3rem;
  font-size: 1.1rem;
}
.columnes {
  font-size: 0.85rem;
  word-break: break-word;
}
.num {
  text-align: right;
}
.dif {
  color: var(--color-text-muted);
  font-size: 0.8rem;
}
.dif--ko {
  color: var(--color-error, #b00020);
  font-weight: 600;
}
.fitxers {
  list-style: none;
  padding: 0;
  display: grid;
  gap: 1rem;
}
.pas--pendent {
  opacity: 0.75;
}
.pas--seguent {
  border-left: 4px solid var(--color-red);
}
.pas--aplicat {
  border-left: 4px solid var(--color-ok-dark);
}
.pas-cap {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
}
.etiqueta {
  font-size: 0.8rem;
  font-weight: 600;
  padding: 0.1rem 0.6rem;
  border-radius: 999px;
  background: var(--color-red-light);
  color: var(--color-red-dark);
}
.etiqueta--aplicat {
  background: var(--color-ok-light);
  color: var(--color-ok-dark);
}
.etiqueta--pendent {
  background: var(--color-bg);
  color: var(--color-text-muted);
}
.aplicat-info,
.pendent-info,
.progres,
.nota {
  font-size: 0.9rem;
  color: var(--color-text-muted);
}
.desfer-confirma {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}
.desfer-confirma p {
  flex-basis: 100%;
  margin: 0.2rem 0;
  font-weight: 600;
}
.mostra {
  max-height: 24rem;
  overflow: auto;
  margin-top: 0.8rem;
}
.mostra td {
  white-space: nowrap;
  font-size: 0.85rem;
}
.mostra thead th {
  position: sticky;
  top: 0;
  background: var(--color-white);
}
.resultat {
  margin-top: 0.6rem;
}
</style>
