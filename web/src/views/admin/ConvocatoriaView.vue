<!-- SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
     SPDX-License-Identifier: EUPL-1.2 -->
<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import BotoTornar from '../../components/BotoTornar.vue'
import {
  codiMesa,
  convocatories,
  editable as estatEditable,
  estatDe,
  ETIQUETA_ESTAT,
  ETIQUETA_MODUL,
  MODULS,
  type Colegi,
  type ConvocatoriaDetall,
  type Modul,
  type ConvocatoriaNova,
  type Estat,
  type Mesa,
  type ResultatMeses,
  type ResultatVots,
  type Verificacio,
} from '../../api/admin'
import Avis from '../../components/Avis.vue'
import CensCsv from '../../components/admin/CensCsv.vue'
import CarregaParticipacio from '../../components/admin/CarregaParticipacio.vue'
import ColegisConvocatoria from '../../components/admin/ColegisConvocatoria.vue'
import ConvocatoriaForm from '../../components/admin/ConvocatoriaForm.vue'
import Inicialitzar from '../../components/admin/Inicialitzar.vue'
import PasPartits from '../../components/admin/PasPartits.vue'
import TaulaMesesGenerades from '../../components/admin/TaulaMesesGenerades.vue'
import { confirma, useAccio } from '../../composables/accio'

const props = defineProps<{ id: string }>()
const convId = computed(() => Number(props.id))

type Pestanya = 'assistent' | 'meses' | 'estat' | 'inicialitzar'
const PESTANYES: { id: Pestanya; nom: string }[] = [
  { id: 'assistent', nom: 'Assistent' },
  { id: 'meses', nom: 'Meses' },
  { id: 'estat', nom: 'Estat' },
  { id: 'inicialitzar', nom: 'Inicialitzar' },
]
const pestanya = ref<Pestanya>('assistent')
const pasObert = ref<number>(1)

const conv = ref<ConvocatoriaDetall | null>(null)
const verif = ref<Verificacio | null>(null)
const meses = ref<Mesa[]>([])
const resMeses = ref<ResultatMeses | null>(null)
const resVots = ref<ResultatVots | null>(null)
const ok = ref<string | null>(null)
const correccio = ref<{ mesa: Mesa; censo: number; motivo: string } | null>(null)
const { enCurs, error, errorsDetall, executa } = useAccio()

// Each module has its own state. The API applies the exact rule of each change;
// here we only disable what clearly cannot be done.
const estat = (m: Modul): Estat => (conv.value ? estatDe(conv.value, m) : 'PREPARACIO')
const algunEditable = computed(() => MODULS.some((m) => estatEditable(estat(m))))
const totsEditables = computed(() => MODULS.every((m) => estatEditable(estat(m))))
const algunTancat = computed(() => MODULS.some((m) => estat(m) === 'TANCADA'))
const primerPendent = computed(() => conv.value?.assistent.find((p) => p.estat === 'pendent')?.pas ?? 7)

const TRANSICIONS: Record<Estat, { desti: Estat; text: string; motiu?: boolean }[]> = {
  PREPARACIO: [{ desti: 'PROVES', text: 'Passa a PROVES (passos fets)' }],
  PROVES: [{ desti: 'OBERTA', text: 'Obre el mòdul (dia de les eleccions)' }],
  OBERTA: [{ desti: 'TANCADA', text: 'Tanca el mòdul' }],
  TANCADA: [{ desti: 'OBERTA', text: 'Reobre el mòdul', motiu: true }],
}
const AJUDA_MODUL: Record<Modul, string> = {
  participacio:
    'Obertura de meses i avanços. Necessita els passos 1-3. Per obrir-lo cal la inicialització total de la participació (INI-4).',
  escrutini:
    'Vots, blancs, nuls i escrutada. Necessita els passos 1-3, 5 i 6. Per obrir-lo cal la inicialització total de l’escrutini (INI-1 o INI-4). No depèn dels avanços.',
}

async function carrega() {
  const [c, v, m] = await Promise.all([
    executa(() => convocatories.detall(convId.value)),
    executa(() => convocatories.verificacio(convId.value)),
    executa(() => convocatories.meses(convId.value)),
  ])
  if (c) conv.value = c
  if (v) verif.value = v
  if (m) meses.value = m
}

async function despres(missatge: string) {
  ok.value = missatge
  await Promise.all([carrega(), carregaColegis()])
  pasObert.value = primerPendent.value
}

async function desaDades(dades: ConvocatoriaNova) {
  ok.value = null
  const { tipo_id: _t, codigo: _c, ...canvis } = dades
  const r = await executa((f) =>
    convocatories.modifica(convId.value, { ...canvis, confirmar_data_passada: !!f.confirmar_data_passada }),
  )
  if (r) await despres('Dades desades.')
}

async function marcaVigent() {
  const r = await executa((f) => convocatories.marcaVigent(convId.value, !!f.confirmar))
  if (r) await despres(`${r.codigo} és ara la convocatòria vigent.`)
}

// The table is inside the v-for of the wizard steps: a function ref keeps a single instance.
let taulaMeses: InstanceType<typeof TaulaMesesGenerades> | null = null
const refTaulaMeses = (el: unknown) => {
  taulaMeses = el as InstanceType<typeof TaulaMesesGenerades> | null
}
const colegis = ref<Colegi[]>([])
const nomsColegis = computed<Record<number, string>>(() => Object.fromEntries(colegis.value.map((c) => [c.id, c.nombre])))

async function carregaColegis() {
  const llista = await executa(() => convocatories.colegis(convId.value))
  if (llista) colegis.value = llista
}

// ---- canvi d'estat manual i paperera; totes les confirmacions en el diàleg modal
const AVIS_ESTAT: Record<Estat, string> = {
  PREPARACIO: '',
  PROVES: 'Es podran introduir dades de prova (no es publiquen).',
  OBERTA: 'Les dades seran reals i es publicaran.',
  TANCADA: 'Ja no es podran introduir més dades.',
}
const router = useRouter()
const ESTATS: Estat[] = ['PREPARACIO', 'PROVES', 'OBERTA', 'TANCADA']
const manual = ref<{ modul: Modul; desti: Estat }>({ modul: 'participacio', desti: 'PROVES' })

async function canviManual() {
  ok.value = null
  const { modul, desti } = manual.value
  const resposta = await confirma({
    titol: 'Canvi d’estat manual',
    missatge: `El mòdul de ${ETIQUETA_MODUL[modul].toLowerCase()} passarà de ${ETIQUETA_ESTAT[estat(modul)]} a ${ETIQUETA_ESTAT[desti]} sense les comprovacions habituals. Queda a l’auditoria.`,
    motiu: 'obligatori',
    motiuMinim: 5,
    boto: 'Canvia l’estat',
    perill: true,
  })
  if (!resposta) return
  const r = await executa((f) =>
    convocatories.canviaEstat(convId.value, modul, desti, resposta.motiu, !!f.confirmar, true),
  )
  if (r) {
    await despres(`Canvi manual: el mòdul de ${ETIQUETA_MODUL[modul].toLowerCase()} és ara ${ETIQUETA_ESTAT[estatDe(r, modul)]}.`)
  }
}

// Esborrar envia a la paperera (no es toca cap dada); l'esborrat definitiu es fa des de la paperera
async function enviaPaperera() {
  if (!conv.value) return
  const codi = conv.value.codigo
  const resposta = await confirma({
    titol: `Enviar ${codi} a la paperera`,
    missatge: `${codi} deixarà de sortir a la llista de convocatòries, a la informació pública i a dades obertes. No s’esborra cap dada: un administrador la pot recuperar o esborrar definitivament des de la paperera.`,
    motiu: 'opcional',
    boto: 'Envia a la paperera',
    perill: true,
  })
  if (!resposta) return
  const r = await executa(() => convocatories.aPaperera(convId.value, resposta.motiu || null))
  if (r) await router.push({ name: 'admin-convocatories', query: { paperera: r.codigo } })
}

async function generaMeses() {
  const r = await executa((f) => convocatories.generaMeses(convId.value, !!f.confirmar))
  if (r) {
    resMeses.value = r
    await despres(`${r.meses} meses generades.`)
    // el pas 3 queda obert i el focus va a la taula de meses generades
    pasObert.value = 3
    await nextTick()
    taulaMeses?.enfoca()
  }
}

async function generaVots() {
  const r = await executa(() => convocatories.generaVots(convId.value))
  if (r) {
    resVots.value = r
    await despres(`Opcions de vot: ${r.registres} / ${r.esperats}.`)
  }
}

async function canviaEstat(modul: Modul, desti: Estat, ambMotiu = false) {
  ok.value = null
  const nom = ETIQUETA_MODUL[modul].toLowerCase()
  const resposta = await confirma({
    titol: `${ETIQUETA_MODUL[modul]} → ${ETIQUETA_ESTAT[desti]}`,
    missatge: `El mòdul de ${nom} passarà de ${ETIQUETA_ESTAT[estat(modul)]} a ${ETIQUETA_ESTAT[desti]}. ${AVIS_ESTAT[desti]}`,
    motiu: ambMotiu ? 'obligatori' : undefined,
    boto: `Passa a ${ETIQUETA_ESTAT[desti]}`,
    perill: desti === 'TANCADA' || ambMotiu,
  })
  if (!resposta) return
  const r = await executa((f) =>
    convocatories.canviaEstat(convId.value, modul, desti, resposta.motiu || null, !!f.confirmar),
  )
  if (r) {
    await despres(`El mòdul de ${ETIQUETA_MODUL[modul].toLowerCase()} és ara ${ETIQUETA_ESTAT[estatDe(r, modul)]}.`)
  }
}

async function desaCorreccio() {
  if (!correccio.value) return
  const { mesa, censo, motivo } = correccio.value
  const r = await executa(() => convocatories.corregeixCens(convId.value, mesa.id, censo, motivo))
  if (r) {
    correccio.value = null
    await despres(`Cens de la mesa ${codiMesa(r)} corregit.`)
  }
}

onMounted(async () => {
  void carregaColegis()
  await carrega()
  pasObert.value = primerPendent.value
})
</script>

<template>
  <section v-if="conv" aria-labelledby="titol-conv">
    <BotoTornar to="/admin/convocatories" text="Convocatòries" />
    <h1 id="titol-conv" class="titol-pagina">
      {{ conv.codigo }} · {{ conv.nombre }}
      <span v-for="m in MODULS" :key="m" class="insignia" :class="`insignia--${estat(m)}`">
        {{ ETIQUETA_MODUL[m] }}: {{ ETIQUETA_ESTAT[estat(m)] }}
      </span>
      <span v-if="conv.vigente" class="insignia insignia--vigent">Vigent</span>
    </h1>

    <div class="pestanyes" role="tablist" aria-label="Seccions de la convocatòria">
      <button v-for="p in PESTANYES" :id="`tab-${p.id}`" :key="p.id" type="button" role="tab"
        :aria-selected="pestanya === p.id" :aria-controls="`panell-${p.id}`" @click="pestanya = p.id">
        {{ p.nom }}
      </button>
    </div>

    <Avis v-if="error" :detall="errorsDetall">{{ error }}</Avis>
    <Avis v-if="ok && !error" tipus="ok">{{ ok }}</Avis>

    <!-- ================================================= assistent -->
    <div v-if="pestanya === 'assistent'" id="panell-assistent" role="tabpanel" aria-labelledby="tab-assistent">
      <ol class="passos">
        <li v-for="p in conv.assistent" :key="p.pas" class="pas card" :class="`pas--${p.estat}`">
          <button type="button" class="pas__cap" :aria-expanded="pasObert === p.pas" @click="pasObert = p.pas">
            <span class="pas__num">{{ p.pas }}</span>
            <span class="pas__nom">{{ p.nom }}</span>
            <span class="pas__estat">{{ p.estat === 'fet' ? 'Fet' : p.estat === 'pendent' ? 'Pendent' : 'Amb avisos' }}</span>
            <small v-if="p.missatge" class="pas__msg">{{ p.missatge }}</small>
          </button>

          <div v-if="pasObert === p.pas" class="pas__cos">
            <template v-if="p.pas === 1">
              <ConvocatoriaForm :key="`${conv.id}-${conv.estado_participacio}-${conv.estado_escrutini}`" :inicial="conv"
                :en-curs="enCurs" :bloquejat="!algunEditable" @desa="desaDades" />
            </template>

            <template v-else-if="p.pas === 2">
              <p class="ajuda">Només hi pot haver una convocatòria vigent. L’anterior deixarà de ser-ho (els mòduls que estiguin oberts es tancaran).</p>
              <button type="button" class="boto boto--principal" :disabled="enCurs || conv.vigente" @click="marcaVigent">
                {{ conv.vigente ? 'Ja és la vigent' : 'Marca com a vigent' }}
              </button>
            </template>

            <template v-else-if="p.pas === 3">
              <p class="ajuda">
                Es crea una mesa per cada districte, secció i mesa del cens de la convocatòria, sense el districte 0, i
                un col·legi per cada local i adreça del cens. Les fan servir els dos mòduls: per tornar-les a generar,
                cap mòdul pot estar obert ni tancat, i si hi ha dades de prova cal inicialitzar abans (INI-4 dels dos
                mòduls).
              </p>
              <Avis v-if="verif && verif.cens_carregat" tipus="ok">
                Cens carregat: {{ verif.cens_carregat.toLocaleString('ca') }} files.
              </Avis>
              <template v-else-if="verif">
                <Avis tipus="avis">El cens de la convocatòria encara no s’ha carregat.</Avis>
                <CensCsv :conv-id="conv.id" :codi="conv.codigo" @aplicat="carrega" />
              </template>
              <div class="barra barra--separada">
                <button type="button" class="boto boto--principal"
                  :disabled="enCurs || !totsEditables || !verif?.cens_carregat" @click="generaMeses">
                  {{ verif?.meses ? 'Torna a generar les meses' : 'Genera les meses' }}
                </button>
              </div>
              <template v-if="resMeses">
                <Avis v-if="resMeses.quadra" tipus="ok">
                  El cens de les meses ({{ resMeses.cens_meses.toLocaleString('ca') }}) quadra amb el del procés
                  ({{ resMeses.cens_proces.toLocaleString('ca') }}, sense el districte 0).
                </Avis>
                <Avis v-else>
                  El cens de les meses ({{ resMeses.cens_meses.toLocaleString('ca') }}) no quadra amb el del procés
                  ({{ resMeses.cens_proces.toLocaleString('ca') }}).
                </Avis>
              </template>
              <Avis v-if="verif?.meses_sense_colegi.length" tipus="avis">
                {{ verif.meses_sense_colegi.length }} meses sense col·legi: el cens no en porta el local. A la taula es
                poden filtrar.
              </Avis>
              <TaulaMesesGenerades v-if="meses.length" :ref="refTaulaMeses" :meses="meses" :colegis="nomsColegis" />
              <ColegisConvocatoria v-if="meses.length" :conv-id="conv.id" :colegis="colegis"
                :bloquejat="!algunEditable" @desat="despres('Col·legi desat.')" />
            </template>

            <template v-else-if="p.pas === 4">
              <p class="ajuda">Només cal si es presenta una formació que no és al catàleg.</p>
              <RouterLink class="boto" to="/admin/partits">Obre el catàleg de partits</RouterLink>
            </template>

            <template v-else-if="p.pas === 5">
              <PasPartits :convocatoria-id="conv.id" :bloquejat="!estatEditable(estat('escrutini'))"
                @desat="despres('Llista de partits desada.')" />
            </template>

            <template v-else-if="p.pas === 6">
              <p class="ajuda">Crea un registre de vots a 0 per a cada mesa i cada partit. Es pot repetir: no duplica res.</p>
              <button type="button" class="boto boto--principal" :disabled="enCurs || estat('escrutini') === 'TANCADA'"
                @click="generaVots">
                Genera les opcions de vot
              </button>
              <Avis v-if="resVots" :tipus="resVots.quadra ? 'ok' : 'error'">
                {{ resVots.nous }} registres nous · {{ resVots.registres }} de {{ resVots.esperats }}.
              </Avis>
            </template>

            <template v-else-if="p.pas === 7 && verif">
              <dl class="resum">
                <div><dt>Meses</dt><dd>{{ verif.meses }}</dd></div>
                <div><dt>Cens total</dt><dd>{{ verif.cens_total.toLocaleString('ca') }}</dd></div>
                <div><dt>Partits</dt><dd>{{ verif.partits }}</dd></div>
                <div><dt>Registres de vots</dt><dd>{{ verif.registres_vots }} / {{ verif.registres_esperats }}</dd></div>
                <div><dt>Hores dels avanços</dt><dd>{{ verif.hores_avancos.join(' · ') }}</dd></div>
              </dl>
              <Avis v-if="verif.avisos.length" tipus="avis" :detall="verif.avisos">Avisos</Avis>
              <div class="moduls">
                <div v-for="m in MODULS" :key="m" class="modul card">
                  <h3 class="subtitol">{{ ETIQUETA_MODUL[m] }}</h3>
                  <p class="ajuda">{{ m === 'participacio' ? 'Passos 1-3.' : 'Passos 1-3, 5 i 6.' }}</p>
                  <template v-if="verif.moduls[m].estat === 'PREPARACIO'">
                    <Avis v-if="verif.moduls[m].errors.length" :detall="verif.moduls[m].errors">
                      Encara no es pot passar a proves.
                    </Avis>
                    <button type="button" class="boto boto--principal" :disabled="enCurs || !verif.moduls[m].ok"
                      @click="canviaEstat(m, 'PROVES')">
                      Passa {{ ETIQUETA_MODUL[m].toLowerCase() }} a PROVES
                    </button>
                  </template>
                  <Avis v-else tipus="ok">Ja és en {{ ETIQUETA_ESTAT[verif.moduls[m].estat] }}.</Avis>
                </div>
              </div>
              <CarregaParticipacio
                v-if="['PROVES', 'OBERTA'].includes(verif.moduls.participacio.estat)"
                :conv-id="conv.id" :codi="conv.codigo" :num-avancos="conv.num_avances" @aplicat="carrega"
              />
              <p v-else class="ajuda">
                Quan la participació sigui en PROVES o OBERTA, aquí es podrà carregar des d’un fitxer (CSV o Excel).
              </p>
            </template>
          </div>
        </li>
      </ol>
    </div>

    <!-- ================================================= meses -->
    <div v-if="pestanya === 'meses'" id="panell-meses" role="tabpanel" aria-labelledby="tab-meses">
      <form v-if="correccio" class="card formulari" @submit.prevent="desaCorreccio">
        <h2 class="ample subtitol">Corregir el cens de la mesa {{ codiMesa(correccio.mesa) }}</h2>
        <div class="camp">
          <label for="cc-cens">Cens</label>
          <input id="cc-cens" v-model.number="correccio.censo" type="number" min="0" required />
        </div>
        <div class="camp ample">
          <label for="cc-motiu">Motiu</label>
          <input id="cc-motiu" v-model="correccio.motivo" maxlength="500" required />
        </div>
        <div class="barra ample">
          <button type="submit" class="boto boto--principal" :disabled="enCurs">Desa</button>
          <button type="button" class="boto" @click="correccio = null">Cancel·la</button>
        </div>
      </form>
      <div class="taula-contenidor">
        <table class="taula">
          <caption>{{ meses.length }} meses</caption>
          <thead>
            <tr>
              <th scope="col">Mesa</th>
              <th scope="col" class="num">Cens</th>
              <th scope="col">Oberta</th>
              <th scope="col" class="num">Avanç 1</th>
              <th scope="col" class="num">Avanç 2</th>
              <th v-if="conv.num_avances === 3" scope="col" class="num">Avanç 3</th>
              <th scope="col">Escrutada</th>
              <th scope="col"><span class="sr-only">Accions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in meses" :key="m.id">
              <th scope="row">{{ codiMesa(m) }}</th>
              <td class="num">{{ m.censo }}</td>
              <td>{{ m.abierta ? 'Sí' : 'No' }}</td>
              <td class="num">{{ m.avance1 }}</td>
              <td class="num">{{ m.avance2 }}</td>
              <td v-if="conv.num_avances === 3" class="num">{{ m.avance3 }}</td>
              <td>{{ m.comunicada ? 'Sí' : 'No' }}</td>
              <td>
                <button type="button" class="boto boto--petit" :disabled="algunTancat"
                  @click="correccio = { mesa: m, censo: m.censo, motivo: '' }">Corregeix cens</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ================================================= estat -->
    <div v-if="pestanya === 'estat'" id="panell-estat" role="tabpanel" aria-labelledby="tab-estat">
      <p class="ajuda">
        Cada mòdul té el seu estat i canvia per separat: PREPARACIÓ → PROVES → OBERTA → TANCADA. Obrir, tancar o
        inicialitzar un mòdul no toca l’altre. Les dades d’un mòdul en PROVES no es publiquen mai a dades obertes.
      </p>
      <section class="card vigent" aria-labelledby="estat-vigent">
        <h2 id="estat-vigent" class="subtitol">
          Convocatòria vigent
          <span v-if="conv.vigente" class="insignia insignia--vigent">Vigent</span>
        </h2>
        <p class="ajuda">
          La vigent és la que fan servir Gestió (participació i escrutini) i, si té dades públiques, Dades convocatòria.
          Només n’hi pot haver una: l’anterior deixarà de ser-ho (els mòduls que estiguin oberts es tancaran).
        </p>
        <div class="barra">
          <button type="button" class="boto boto--principal" :disabled="enCurs || conv.vigente" @click="marcaVigent">
            {{ conv.vigente ? 'Ja és la vigent' : 'Marca com a vigent' }}
          </button>
        </div>
      </section>

      <div class="moduls">
        <section v-for="m in MODULS" :key="m" class="modul card" :aria-labelledby="`estat-${m}`">
          <h2 :id="`estat-${m}`" class="subtitol">
            {{ ETIQUETA_MODUL[m] }}
            <span class="insignia" :class="`insignia--${estat(m)}`">{{ ETIQUETA_ESTAT[estat(m)] }}</span>
          </h2>
          <p class="ajuda">{{ AJUDA_MODUL[m] }}</p>
          <p v-if="verif" class="ajuda">
            Inicialització total feta: {{ verif.moduls[m].inicialitzat ? 'sí' : 'no' }}.
          </p>
          <div class="barra">
            <button v-for="t in TRANSICIONS[estat(m)]" :key="t.desti" type="button" class="boto boto--principal"
              aria-haspopup="dialog" :disabled="enCurs" @click="canviaEstat(m, t.desti, !!t.motiu)">
              {{ t.text }}…
            </button>
          </div>
        </section>
      </div>

      <section class="card zona-perill" aria-labelledby="estat-manual">
        <h2 id="estat-manual" class="subtitol">Canvi d’estat manual</h2>
        <p class="ajuda">
          Posa un mòdul en qualsevol estat sense les comprovacions habituals (per exemple, per tornar a PROVES una
          convocatòria tancada per repetir-ne una prova). Cal un motiu i queda a l’auditoria.
        </p>
        <form class="formulari" @submit.prevent="canviManual">
          <div class="camp">
            <label for="em-modul">Mòdul</label>
            <select id="em-modul" v-model="manual.modul">
              <option v-for="m in MODULS" :key="m" :value="m">{{ ETIQUETA_MODUL[m] }} ({{ ETIQUETA_ESTAT[estat(m)] }})</option>
            </select>
          </div>
          <div class="camp">
            <label for="em-desti">Nou estat</label>
            <select id="em-desti" v-model="manual.desti">
              <option v-for="e in ESTATS" :key="e" :value="e" :disabled="e === estat(manual.modul)">{{ ETIQUETA_ESTAT[e] }}</option>
            </select>
          </div>
          <div class="barra ample">
            <button type="submit" class="boto" aria-haspopup="dialog"
              :disabled="enCurs || manual.desti === estat(manual.modul)">
              Canvia l’estat…
            </button>
          </div>
        </form>
      </section>

    </div>

    <!-- ================================================= inicialitzar -->
    <div v-if="pestanya === 'inicialitzar'" id="panell-inicialitzar" role="tabpanel" aria-labelledby="tab-inicialitzar">
      <Inicialitzar :convocatoria="conv" :meses="meses" @fet="carrega" />

      <section class="card zona-perill" aria-labelledby="ini-paperera">
        <h2 id="ini-paperera" class="subtitol">Esborrar la convocatòria</h2>
        <p class="ajuda">
          {{ conv.codigo }} va a la <RouterLink to="/admin/paperera">paperera</RouterLink>: deixa de sortir a les llistes, a
          la informació pública i a dades obertes, però no se n’esborra cap dada. Un administrador la pot recuperar o
          esborrar-la definitivament des de la paperera.
        </p>
        <Avis v-if="conv.vigente" tipus="avis">
          És la convocatòria vigent: per esborrar-la, marca’n abans una altra com a vigent.
        </Avis>
        <div v-else class="barra">
          <button type="button" class="boto boto--perill" aria-haspopup="dialog" :disabled="enCurs" @click="enviaPaperera">
            Envia a la paperera…
          </button>
        </div>
      </section>
    </div>
  </section>
  <Avis v-else-if="error">{{ error }}</Avis>
  <p v-else>Carregant…</p>
</template>

<style scoped>
.barra--separada {
  margin-top: 1rem;
}
.zona-perill {
  margin-top: 1rem;
  border-left: 4px solid var(--color-red);
}
.moduls {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr));
  gap: 0.75rem;
  margin-top: 0.75rem;
}
.modul .subtitol {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  flex-wrap: wrap;
}
.passos {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  gap: 0.6rem;
}
.pas {
  padding: 0;
  border-left: 5px solid var(--color-border);
}
.pas--fet {
  border-left-color: var(--color-ok-dark);
}
.pas--pendent {
  border-left-color: var(--color-pending-dark);
}
.pas--incidencies {
  border-left-color: var(--color-red);
}
.pas__cap {
  width: 100%;
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  align-items: center;
  font: inherit;
  text-align: left;
  background: none;
  border: 0;
  padding: 0.75rem 1rem;
  cursor: pointer;
}
.pas__num {
  display: inline-grid;
  place-items: center;
  width: 1.8rem;
  height: 1.8rem;
  border-radius: 50%;
  background: var(--color-red-light);
  color: var(--color-red-dark);
  font-weight: 700;
}
.pas__nom {
  font-weight: 600;
}
.pas__estat {
  margin-left: auto;
  font-size: 0.85rem;
  font-weight: 600;
}
.pas__msg {
  flex-basis: 100%;
  color: var(--color-text-muted);
  padding-left: 2.4rem;
}
.pas__cos {
  padding: 0 1rem 1rem;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
</style>
