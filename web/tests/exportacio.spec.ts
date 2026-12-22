// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
import { describe, expect, it } from 'vitest'
import { celaCsv, celaText, construeixCsv, nomFitxer, textAmbit, type DocumentExport } from '../src/utils/exportacio'
import { construeixPdf, textPdf } from '../src/utils/exportacioPdf'

const DOC: DocumentExport = {
  apartat: 'Vots a partits',
  fitxer: 'vots',
  convocatoria: { codigo: 'C2026', nombre: 'Eleccions Generals 2026', tipus: 'Congrés', fecha: '2026-11-29' },
  context: [['Àmbit', 'Tot el municipi'], ['Comparada amb', 'Eleccions Generals 2023 (2023)']],
  avisos: ['DADES DE PROVA: l’escrutini està en proves.'],
  actualitzat: '21:30:05',
  blocs: [
    {
      titol: 'Resultats per candidatura',
      nota: 'Vots i % sobre els vots vàlids.',
      columnes: [
        { nom: 'Sigles' },
        { nom: 'Candidatura', nomesCsv: true },
        { nom: 'Vots', tipus: 'num' },
        { nom: '% vàlids', tipus: 'pct' },
        { nom: 'Dif. vots', tipus: 'dif' },
        { nom: 'Dif. punts', tipus: 'pp' },
      ],
      files: [
        ['PSC', 'Partit dels Socialistes; PSC-PSOE', 14162, 31.55, -300, -8.38],
        ['ERC', 'Esquerra "Republicana"', 8900, 19.83, 5300, 9.74],
        ['SALF', 'Se acabó la fiesta', 1073, 2.39, null, null],
      ],
      colors: ['#ff0000', '#ffcc00', null],
      peu: [['Vots vàlids', '', 44887, 100, 8978, null]],
    },
  ],
}

describe('exportació: format de les cel·les', () => {
  it('CSV: sense separador de milers, coma decimal i signe a les diferències', () => {
    expect(celaCsv(14162, { nom: 'Vots', tipus: 'num' })).toBe('14162')
    expect(celaCsv(31.55, { nom: '%', tipus: 'pct' })).toBe('31,55')
    expect(celaCsv(-300, { nom: 'Dif', tipus: 'dif' })).toBe('-300')
    expect(celaCsv(9.74, { nom: 'pp', tipus: 'pp' })).toBe('+9,74')
    expect(celaCsv(null, { nom: 'Vots', tipus: 'num' })).toBe('')
    expect(celaCsv({ v: 12.5, t: 'pct' }, { nom: 'Valor', tipus: 'num' })).toBe('12,5')
    expect(celaCsv(2023, { nom: 'Any' })).toBe('2023')
  })
  it('PDF: com a la pantalla', () => {
    expect(celaText(14162, { nom: 'Vots', tipus: 'num' })).toBe('14.162')
    expect(celaText(31.55, { nom: '%', tipus: 'pct' })).toBe('31,55 %')
    expect(celaText(-8.38, { nom: 'pp', tipus: 'pp' })).toBe('−8,4 pp')
    expect(celaText(9, { nom: 'pp', tipus: 'pp' })).toBe('+9,0 pp')
    expect(celaText(5300, { nom: 'dif', tipus: 'dif' })).toBe('+5.300')
    expect(celaText(null, { nom: 'Vots', tipus: 'num' })).toBe('—')
    expect(celaText(2023, { nom: 'Any' })).toBe('2023')
    expect(textPdf('−8,4 pp ▲')).toBe('-8,4 pp ')
  })
  it('àmbit i nom del fitxer', () => {
    expect(textAmbit([null, null])).toBe('Tot el municipi')
    expect(textAmbit(['Districte 2', null, 'Mesa A'])).toBe('Districte 2 · Mesa A')
    expect(nomFitxer(DOC, 'csv', new Date(2026, 11, 16, 9, 5))).toBe('elecgestio-C2026-vots-20261216-0905.csv')
  })
})

describe('exportació: CSV', () => {
  it('capçalera, blocs amb títol i columnes, cometes quan cal i CRLF', () => {
    const csv = construeixCsv(DOC, '16/12/2026 12:50')
    const linies = csv.split('\r\n')
    expect(linies[0]).toBe('ElecGestió · Vots a partits')
    expect(linies).toContain('Convocatòria;Eleccions Generals 2026 (C2026)')
    expect(linies).toContain('Data;29/11/2026')
    expect(linies).toContain('Àmbit;Tot el municipi')
    expect(linies).toContain('Avís;DADES DE PROVA: l’escrutini està en proves.')
    expect(linies).toContain('Generat;16/12/2026 12:50')
    const i = linies.indexOf('Resultats per candidatura')
    expect(linies[i - 1]).toBe('')
    expect(linies[i + 1]).toBe('Vots i % sobre els vots vàlids.')
    expect(linies[i + 2]).toBe('Sigles;Candidatura;Vots;% vàlids;Dif. vots;Dif. punts')
    expect(linies[i + 3]).toBe('PSC;"Partit dels Socialistes; PSC-PSOE";14162;31,55;-300;-8,38')
    expect(linies[i + 4]).toBe('ERC;"Esquerra ""Republicana""";8900;19,83;+5300;+9,74')
    expect(linies[i + 5]).toBe('SALF;Se acabó la fiesta;1073;2,39;;')
    expect(linies[i + 6]).toBe('Vots vàlids;;44887;100;+8978;')
    expect(csv.endsWith('\r\n')).toBe(true)
  })
})

describe('exportació: PDF', () => {
  it('genera un PDF amb la capçalera, la taula (sense les columnes només CSV) i el peu de pàgina', async () => {
    const doc = await construeixPdf(DOC, '16/12/2026 12:50')
    const bytes = doc.output()
    expect(bytes.startsWith('%PDF-')).toBe(true)
    expect(doc.getNumberOfPages()).toBe(1)
    expect(bytes).toContain('Eleccions Generals 2026')
    expect(bytes).toContain('Resultats per candidatura')
    expect(bytes).toContain('31,55 %')
    expect(bytes).toContain('14.162')
    expect(bytes).toContain('-8,4 pp') // el signe menys tipogràfic no és WinAnsi
    expect(bytes).toContain('Pàgina 1 de 1')
    expect(bytes).not.toContain('Partit dels Socialistes')
  })

  it('les taules amples van en horitzontal', async () => {
    const ampla: DocumentExport = {
      ...DOC,
      blocs: [{ titol: 'Meses', columnes: Array.from({ length: 20 }, (_, i) => ({ nom: `C${i}`, tipus: 'num' as const })), files: [Array(20).fill(1)], fixes: 3 }],
    }
    const doc = await construeixPdf(ampla)
    expect(doc.internal.pageSize.getWidth()).toBeGreaterThan(doc.internal.pageSize.getHeight())
  })
})
