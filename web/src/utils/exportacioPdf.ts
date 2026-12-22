// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// PDF de les pantalles públiques: fitxer generat al navegador amb jsPDF i jspdf-autotable,
// carregats només en demanar-lo (no engreixen la pàgina). Capçalera amb la convocatòria i l'àmbit, i un
// bloc de taula per cada part de la pantalla; les gràfiques hi van com a taules.
import type { jsPDF } from 'jspdf'
import { celaText, esNumerica, nomFitxer, type DocumentExport } from './exportacio'
import { desaFitxer } from './fitxer'

const VERMELL = '#901b13'
const VERMELL_CLAR = '#fbe4e1'
const TEXT = '#262223'
const SUAU = '#5a5254'
const MARGE = 14

/** The standard PDF fonts are WinAnsi: change the few characters of the screen that are not. */
export const textPdf = (s: string) =>
  s
    .replace(/[−‒–]/g, '-')
    .replace(/[   ]/g, ' ')
    .replace(/[▲▼↕]/g, '')

const data = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('ca', { dateStyle: 'long' })
const ara = () =>
  new Date().toLocaleString('ca', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })

export async function construeixPdf(d: DocumentExport, generat = ara()): Promise<jsPDF> {
  const [{ jsPDF }, { autoTable }] = await Promise.all([import('jspdf'), import('jspdf-autotable')])
  const columnesPdf = (b: DocumentExport['blocs'][number]) => b.columnes.filter((c) => !c.nomesCsv)
  const ample = d.blocs.some((b) => columnesPdf(b).length > 8)
  const doc = new jsPDF({ orientation: ample ? 'landscape' : 'portrait', unit: 'mm', format: 'a4' })
  const amplePagina = doc.internal.pageSize.getWidth()
  doc.setProperties({
    title: textPdf(`${d.apartat} · ${d.convocatoria.nombre}`),
    subject: 'Dades de la convocatòria',
    author: 'Ajuntament de Rubí',
    creator: 'ElecGestió',
  })

  // ---------------------------------------------------------------- capçalera
  let y = MARGE
  doc.setFont('helvetica', 'normal').setFontSize(8).setTextColor(SUAU)
  doc.text('Ajuntament de Rubí · ElecGestió · Dades de la convocatòria', MARGE, y)
  y += 7
  doc.setFont('helvetica', 'bold').setFontSize(16).setTextColor(VERMELL)
  doc.text(textPdf(d.convocatoria.nombre), MARGE, y)
  y += 6
  doc.setFont('helvetica', 'normal').setFontSize(10).setTextColor(TEXT)
  doc.text(textPdf(`${d.apartat} · ${d.convocatoria.tipus ?? ''} · ${data(d.convocatoria.fecha)}`), MARGE, y)
  y += 2
  doc.setDrawColor(VERMELL).setLineWidth(0.6).line(MARGE, y, amplePagina - MARGE, y)
  y += 5
  doc.setFontSize(8.5)
  for (const [k, v] of [...d.context, ['Dades actualitzades', d.actualitzat] as [string, string]]) {
    doc.setFont('helvetica', 'bold').setTextColor(SUAU).text(textPdf(`${k}:`), MARGE, y)
    doc.setFont('helvetica', 'normal').setTextColor(TEXT)
    const linies = doc.splitTextToSize(textPdf(v), amplePagina - 2 * MARGE - 38) as string[]
    doc.text(linies, MARGE + 38, y)
    y += 4.2 * linies.length
  }
  for (const a of d.avisos) {
    doc.setFont('helvetica', 'bold').setTextColor(VERMELL)
    const linies = doc.splitTextToSize(textPdf(a), amplePagina - 2 * MARGE) as string[]
    doc.text(linies, MARGE, y)
    y += 4.2 * linies.length
  }
  y += 2

  // ---------------------------------------------------------------- blocs
  for (const b of d.blocs) {
    const cols = columnesPdf(b)
    const index = b.columnes.map((c, i) => (c.nomesCsv ? -1 : i)).filter((i) => i >= 0)
    const fila = (f: DocumentExport['blocs'][number]['files'][number]) => index.map((i) => textPdf(celaText(f[i], b.columnes[i])))
    const ambColor = !!b.colors?.some(Boolean)
    // the title and at least a few rows on the same page
    if (y > doc.internal.pageSize.getHeight() - 40) {
      doc.addPage()
      y = MARGE
    }
    doc.setFont('helvetica', 'bold').setFontSize(11).setTextColor(VERMELL)
    doc.text(textPdf(b.titol), MARGE, y + 4)
    y += 6
    if (b.nota) {
      doc.setFont('helvetica', 'italic').setFontSize(8).setTextColor(SUAU)
      const linies = doc.splitTextToSize(textPdf(b.nota), amplePagina - 2 * MARGE) as string[]
      doc.text(linies, MARGE, y + 3)
      y += 3.6 * linies.length + 1
    }
    autoTable(doc, {
      startY: y + 1,
      margin: { left: MARGE, right: MARGE, bottom: 16 },
      theme: 'grid',
      // the short tables (a few columns) take only the room they need
      tableWidth: cols.length <= 4 ? Math.min(130, amplePagina - 2 * MARGE) : 'auto',
      head: [cols.map((c) => textPdf(c.nom))],
      body: b.files.map(fila),
      foot: b.peu?.map(fila),
      showFoot: 'lastPage',
      styles: {
        font: 'helvetica',
        fontSize: cols.length > 14 ? 6.5 : cols.length > 9 ? 7.5 : 8.5,
        cellPadding: 1.4,
        textColor: TEXT,
        lineColor: '#e6d3d7',
        lineWidth: 0.15,
        overflow: 'linebreak',
      },
      headStyles: { fillColor: VERMELL, textColor: '#ffffff', fontStyle: 'bold' },
      footStyles: { fillColor: VERMELL_CLAR, textColor: TEXT, fontStyle: 'bold' },
      alternateRowStyles: { fillColor: '#fdfafb' },
      columnStyles: Object.fromEntries(
        cols.map((c, i) => [
          i,
          {
            halign: esNumerica(c) ? 'right' : 'left',
            ...(i === 0 && ambColor ? { cellPadding: { left: 5, top: 1.4, right: 1.4, bottom: 1.4 } } : {}),
          },
        ]),
      ),
      didParseCell: (h) => {
        if (h.section !== 'body' && esNumerica(cols[h.column.index] ?? { nom: '' })) h.cell.styles.halign = 'right'
      },
      didDrawCell: (h) => {
        const color = b.colors?.[h.row.index]
        if (h.section === 'body' && h.column.index === 0 && color) {
          doc.setFillColor(color).setDrawColor('#bbbbbb').setLineWidth(0.1)
          doc.circle(h.cell.x + 2.4, h.cell.y + h.cell.height / 2, 1.2, 'FD')
        }
      },
      horizontalPageBreak: true,
      horizontalPageBreakRepeat: b.fixes ? Array.from({ length: b.fixes }, (_, i) => i) : undefined,
    })
    y = ((doc as unknown as { lastAutoTable?: { finalY?: number } }).lastAutoTable?.finalY ?? y) + 8
  }

  // ---------------------------------------------------------------- peu de pàgina
  const pagines = doc.getNumberOfPages()
  const alt = doc.internal.pageSize.getHeight()
  for (let p = 1; p <= pagines; p++) {
    doc.setPage(p)
    doc.setFont('helvetica', 'normal').setFontSize(7.5).setTextColor(SUAU)
    doc.text(textPdf(`ElecGestió · ${d.convocatoria.nombre} · ${d.apartat} · Generat el ${generat}`), MARGE, alt - 8)
    doc.text(`Pàgina ${p} de ${pagines}`, amplePagina - MARGE, alt - 8, { align: 'right' })
  }
  return doc
}

export async function descarregaPdf(d: DocumentExport): Promise<void> {
  const doc = await construeixPdf(d)
  desaFitxer(nomFitxer(d, 'pdf'), doc.output('blob'))
}
