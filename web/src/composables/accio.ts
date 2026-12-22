// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Execució d'accions contra l'API amb missatges d'error i confirmacions demanades per l'API (409).
import { reactive, ref } from 'vue'
import { ApiError } from '../api/http'

/** What the modal asks for. Only `missatge` is mandatory. */
export interface OpcionsConfirmacio {
  titol?: string
  missatge: string
  detall?: string[]
  /** Text of the confirm button (default «Continua»). */
  boto?: string
  /** Destructive action: red button. */
  perill?: boolean
  /** The user must type this text (the convocatòria's code) to confirm. */
  codi?: string
  /** Asks for a reason, mandatory or optional (it is returned in `motiu`). */
  motiu?: 'obligatori' | 'opcional'
  motiuMinim?: number
  /** A box the user must tick (double confirmation). */
  marca?: string
  /** Kind of message (colour of the title): information after an action or an error to correct. */
  tipus?: 'ok' | 'error' | 'avis'
  /** Only one button: a notice, not a question. */
  nomesAcceptar?: boolean
}
export interface RespostaConfirmacio {
  motiu: string
}
interface PeticioConfirmacio extends OpcionsConfirmacio {
  detall: string[]
  resol: (r: RespostaConfirmacio | null) => void
}

/** Diàleg modal únic de confirmació de l'aplicació (el mostra DialegConfirmacio.vue). */
export const confirmacio = reactive<{ actual: PeticioConfirmacio | null }>({ actual: null })

/** Opens the confirmation modal. Resolves with the answer, or `null` if the user cancels. */
export function confirma(opcions: OpcionsConfirmacio): Promise<RespostaConfirmacio | null> {
  confirmacio.actual?.resol(null) // only one modal at a time
  return new Promise((resol) => {
    confirmacio.actual = {
      ...opcions,
      detall: opcions.detall ?? [],
      resol: (r) => {
        confirmacio.actual = null
        resol(r)
      },
    }
  })
}

/** Notice in the same modal (one button). Resolves when the user closes it. */
export async function avisa(opcions: Omit<OpcionsConfirmacio, 'nomesAcceptar' | 'codi' | 'motiu' | 'marca'>): Promise<void> {
  await confirma({ boto: 'D’acord', ...opcions, nomesAcceptar: true })
}

export function demanaConfirmacio(missatge: string, detall: string[] = []): Promise<boolean> {
  return confirma({ missatge, detall }).then((r) => r !== null)
}

function detallInfo(info: Record<string, unknown>): string[] {
  const out: string[] = []
  const semblants = info.semblants as { siglas: string; nombre: string }[] | undefined
  if (semblants?.length) out.push(...semblants.map((s) => `${s.siglas} · ${s.nombre}`))
  return out
}

/**
 * Executa `fn(flags)`. Si l'API respon que cal confirmar (409 amb `confirmacio`), pregunta a l'usuari
 * i, si accepta, la torna a executar amb aquella marca a `true`. Retorna el resultat o `null`.
 */
export function useAccio() {
  const enCurs = ref(false)
  const error = ref<string | null>(null)
  const errorsDetall = ref<string[]>([])

  async function executa<T>(fn: (flags: Record<string, boolean>) => Promise<T>): Promise<T | null> {
    enCurs.value = true
    error.value = null
    errorsDetall.value = []
    const flags: Record<string, boolean> = {}
    try {
      for (let intent = 0; intent < 3; intent++) {
        try {
          return await fn(flags)
        } catch (e) {
          if (e instanceof ApiError && e.confirmacio && !flags[e.confirmacio]) {
            const ok = await demanaConfirmacio(e.message, detallInfo(e.info))
            if (!ok) return null
            flags[e.confirmacio] = true
            continue
          }
          throw e
        }
      }
      return null
    } catch (e) {
      if (e instanceof ApiError) {
        error.value = e.message
        const errs = e.info.errors
        if (Array.isArray(errs)) errorsDetall.value = errs.map(String)
      } else {
        error.value = 'No s’ha pogut contactar amb el servei.'
      }
      return null
    } finally {
      enCurs.value = false
    }
  }

  return { enCurs, error, errorsDetall, executa }
}
