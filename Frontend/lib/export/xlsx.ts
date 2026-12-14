// A styled one-sheet .xlsx built in the browser: title, subtitle, a frozen header with filters, coloured result
// cells, zebra rows, set widths, landscape A4. A stored (uncompressed) zip is a valid .xlsx and needs no library.

const CRC = (() => {
  const t = new Uint32Array(256)
  for (let n = 0; n < 256; n++) {
    let c = n
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    t[n] = c >>> 0
  }
  return t
})()

function crc32(b: Uint8Array): number {
  let c = 0xffffffff
  for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8)
  return (c ^ 0xffffffff) >>> 0
}

function zip(files: [string, string][]): Blob {
  const enc = new TextEncoder()
  const parts: Uint8Array[] = []
  const dir: Uint8Array[] = []
  let off = 0
  for (const [name, text] of files) {
    const nb = enc.encode(name)
    const db = enc.encode(text)
    const c = crc32(db)
    const h = new DataView(new ArrayBuffer(30))
    h.setUint32(0, 0x04034b50, true)
    h.setUint16(4, 20, true)
    h.setUint16(6, 0x0800, true)
    h.setUint16(12, 0x21, true)
    h.setUint32(14, c, true)
    h.setUint32(18, db.length, true)
    h.setUint32(22, db.length, true)
    h.setUint16(26, nb.length, true)
    parts.push(new Uint8Array(h.buffer), nb, db)
    const e = new DataView(new ArrayBuffer(46))
    e.setUint32(0, 0x02014b50, true)
    e.setUint16(4, 20, true)
    e.setUint16(6, 20, true)
    e.setUint16(8, 0x0800, true)
    e.setUint16(14, 0x21, true)
    e.setUint32(16, c, true)
    e.setUint32(20, db.length, true)
    e.setUint32(24, db.length, true)
    e.setUint16(28, nb.length, true)
    e.setUint32(42, off, true)
    dir.push(new Uint8Array(e.buffer), nb)
    off += 30 + nb.length + db.length
  }
  const size = dir.reduce((s, x) => s + x.length, 0)
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true)
  end.setUint16(8, files.length, true)
  end.setUint16(10, files.length, true)
  end.setUint32(12, size, true)
  end.setUint32(16, off, true)
  return new Blob([...parts, ...dir, new Uint8Array(end.buffer)] as BlobPart[], {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  })
}

// Text that Excel would read as a formula is kept as text by inlineStr cells, so no "=" injection runs.
const xe = (s: string) =>
  String(s)
    .replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string)
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '')
const col = (i: number) => String.fromCharCode(65 + i)

export interface SheetRow {
  cells: string[]
  toneCol: number
  tone: 'violation' | 'compliant' | 'open' | 'idle'
}

// Cell styles: 5 seal, 6 pass, 7 caution, 8 idle (export colours, DESIGN.md 11).
const TONE_STYLE = { violation: 5, compliant: 6, open: 7, idle: 8 }

export function xlsx(sheetName: string, title: string, sub: string, head: string[], widths: number[], rows: SheetRow[]): Blob {
  const n = head.length
  const last = col(n - 1)
  const hr = 4
  const lr = hr + rows.length
  const cell = (r: number, c: number, v: string, s: number) =>
    `<c r="${col(c)}${r}" t="inlineStr" s="${s}"><is><t xml:space="preserve">${xe(v)}</t></is></c>`
  let xml =
    `<row r="1" ht="28" customHeight="1">${cell(1, 0, title, 1)}</row>` +
    `<row r="2" ht="18" customHeight="1">${cell(2, 0, sub, 2)}</row>` +
    `<row r="${hr}" ht="26" customHeight="1">${head.map((h, i) => cell(hr, i, h, 3)).join('')}</row>`
  rows.forEach((r, j) => {
    const R = hr + 1 + j
    xml += `<row r="${R}">${r.cells.map((v, i) => cell(R, i, v, i === r.toneCol ? TONE_STYLE[r.tone] : j % 2 ? 9 : 4)).join('')}</row>`
  })
  const sheet = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension ref="A1:${last}${lr}"/><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="${hr}" topLeftCell="A${hr + 1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/><cols>${widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join('')}</cols><sheetData>${xml}</sheetData>${rows.length ? `<autoFilter ref="A${hr}:${last}${lr}"/>` : ''}<mergeCells count="2"><mergeCell ref="A1:${last}1"/><mergeCell ref="A2:${last}2"/></mergeCells><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>`
  const font = (sz: number, b: boolean, c: string, it = false) =>
    `<font>${b ? '<b/>' : ''}${it ? '<i/>' : ''}<sz val="${sz}"/><color rgb="FF${c}"/><name val="Calibri"/><family val="2"/></font>`
  const fill = (c: string) => `<fill><patternFill patternType="solid"><fgColor rgb="FF${c}"/><bgColor indexed="64"/></patternFill></fill>`
  const xf = (f: number, fi: number, b: number, al: string) =>
    `<xf numFmtId="0" fontId="${f}" fillId="${fi}" borderId="${b}" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment ${al}/></xf>`
  const top = 'vertical="top" wrapText="1"'
  const styles = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="8">${font(11, false, '1C2420')}${font(16, true, '1C2420')}${font(10, false, '68726D', true)}${font(11, true, 'FFFFFF')}${font(11, true, 'A1261D')}${font(11, true, '2E6A3B')}${font(11, true, '7A5100')}${font(11, true, '5A6470')}</fonts><fills count="8"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>${fill('1C2420')}${fill('FBECEA')}${fill('E9F3EB')}${fill('FBF1DD')}${fill('EEF0F2')}${fill('F6F7F4')}</fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left/><right/><top/><bottom style="thin"><color rgb="FFD9DED9"/></bottom><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="10"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>${xf(1, 0, 0, 'vertical="center"')}${xf(2, 0, 0, 'vertical="center"')}${xf(3, 2, 0, 'vertical="center" wrapText="1"')}${xf(0, 0, 1, top)}${xf(4, 3, 1, top)}${xf(5, 4, 1, top)}${xf(6, 5, 1, top)}${xf(7, 6, 1, top)}${xf(0, 7, 1, top)}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`
  const ns = 'http://schemas.openxmlformats.org/package/2006/relationships'
  const decl = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
  return zip([
    [
      '[Content_Types].xml',
      `${decl}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`,
    ],
    [
      '_rels/.rels',
      `${decl}<Relationships xmlns="${ns}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    ],
    [
      'xl/workbook.xml',
      `${decl}<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="${xe(sheetName)}" sheetId="1" r:id="rId1"/></sheets>${rows.length ? `<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'${xe(sheetName)}'!$A$${hr}:$${last}$${lr}</definedName></definedNames>` : ''}</workbook>`,
    ],
    [
      'xl/_rels/workbook.xml.rels',
      `${decl}<Relationships xmlns="${ns}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`,
    ],
    ['xl/styles.xml', styles],
    ['xl/worksheets/sheet1.xml', sheet],
  ])
}
