// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
/**
 * Text of a CSV file chosen by the user. Exports from Kettle, Excel or Oracle are often in
 * Windows-1252 (ANSI) instead of UTF-8: if the bytes are not valid UTF-8, they are read as
 * Windows-1252 so that accents (Rubí, Sant Cugat…) are not lost.
 */
export async function llegeixText(fitxer: Blob): Promise<string> {
  const bytes = await fitxer.arrayBuffer()
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    return new TextDecoder('windows-1252').decode(bytes)
  }
}

/** Bytes of a file in base64 (to send an Excel file inside a JSON body). */
export async function llegeixBase64(fitxer: Blob): Promise<string> {
  const bytes = new Uint8Array(await fitxer.arrayBuffer())
  let binari = ''
  for (let i = 0; i < bytes.length; i += 0x8000) binari += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(binari)
}

/** Save a text built in the browser (for example, a CSV template) as a file. UTF-8 with BOM for Excel. */
export function desaText(nom: string, text: string, tipus = 'text/csv;charset=utf-8'): void {
  desaFitxer(nom, new Blob(['\uFEFF', text], { type: tipus }))
}

/** Save a file built in the browser (a CSV or a PDF) with its name. */
export function desaFitxer(nom: string, fitxer: Blob): void {
  const url = URL.createObjectURL(fitxer)
  const a = document.createElement('a')
  a.href = url
  a.download = nom
  a.click()
  // a while later, so that the browser has started the download (large PDF)
  setTimeout(() => URL.revokeObjectURL(url), 30_000)
}
