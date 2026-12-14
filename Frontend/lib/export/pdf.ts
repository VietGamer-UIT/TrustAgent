// A4 PDF built in the browser: blocks of text that wrap and flow onto new pages, drawn with the page's own fonts
// on a canvas per page and embedded as JPEG. Light palette whatever the theme; fine print and page numbers on every
// page (DESIGN.md 11). Every line is also written as invisible text over the picture (as in a scanned PDF with OCR),
// so the text can be selected, searched and copied.

export type Tone = 'ink' | 'soft' | 'dim' | 'seal' | 'pass' | 'warn' | 'idle'

export interface Block {
  t?: string
  rule?: boolean
  w?: number
  s?: number
  lh?: number
  c?: Tone
  f?: 'doc'
  gap?: number
  bar?: Tone
}

const PW = 1240
const PH = 1754
const M = 110
const C: Record<Tone | 'rule', string> = {
  ink: '#1C2420',
  soft: '#4F5B55',
  dim: '#68726D',
  rule: '#D9DED9',
  seal: '#A1261D',
  pass: '#2E6A3B',
  warn: '#7A5100',
  idle: '#5A6470',
}

/** One line of text on a page, in canvas pixels: left edge, baseline, font size and drawn width. */
export interface TextRun {
  t: string
  x: number
  y: number
  size: number
  w: number
}

export interface PdfPage {
  jpg: Uint8Array
  runs: TextRun[]
}

const K = 595.28 / PW // canvas pixels to PDF points
const hex4 = (n: number) => n.toString(16).padStart(4, '0')
const pt = (n: number) => (Math.round(n * 100) / 100).toString()

// Glyph-less text font: every UTF-16 code unit is its own CID, and ToUnicode maps it back, so viewers copy and search
// the real text. The font is never drawn (render mode 3), so nothing is embedded.
function toUnicodeCMap(): string {
  const ranges: string[] = []
  for (let hi = 0; hi < 256; hi++) ranges.push(`<${hex4(hi << 8)}> <${hex4((hi << 8) | 0xff)}> <${hex4(hi << 8)}>`)
  const blocks: string[] = []
  for (let i = 0; i < ranges.length; i += 100) {
    const part = ranges.slice(i, i + 100)
    blocks.push(`${part.length} beginbfrange\n${part.join('\n')}\nendbfrange`)
  }
  return [
    '/CIDInit /ProcSet findresource begin',
    '12 dict begin',
    'begincmap',
    '/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def',
    '/CMapName /Adobe-Identity-UCS def',
    '/CMapType 2 def',
    '1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange',
    ...blocks,
    'endcmap',
    'CMapName currentdict /CMap defineresource pop',
    'end',
    'end',
  ].join('\n')
}

function textLayer(runs: TextRun[]): string {
  const out: string[] = []
  for (const r of runs) {
    const t = r.t.replace(/\s+$/, '')
    if (!t || r.w <= 0) continue
    let hex = ''
    for (let i = 0; i < t.length; i++) hex += hex4(t.charCodeAt(i))
    const size = r.size * K
    const natural = t.length * 0.5 * size // the font's every glyph is 500 units wide
    const tz = (100 * r.w * K) / natural
    out.push(`BT 3 Tr /F1 ${pt(size)} Tf ${pt(tz)} Tz 1 0 0 1 ${pt(r.x * K)} ${pt(841.89 - r.y * K)} Tm <${hex}> Tj ET`)
  }
  return out.join('\n')
}

const pdfString = (s: string) => {
  let hex = 'feff'
  for (let i = 0; i < s.length; i++) hex += hex4(s.charCodeAt(i))
  return `<${hex}>`
}

/** The PDF file itself, from finished pages. Pure, so scripts/check-pdf.mjs can test it outside a browser. */
export function pdfFromPages(pages: PdfPage[], title = ''): Blob {
  const enc = new TextEncoder()
  const chunks: Uint8Array[] = []
  const offs: number[] = []
  let len = 0
  const put = (x: string | Uint8Array) => {
    const b = typeof x === 'string' ? enc.encode(x) : x
    chunks.push(b)
    len += b.length
  }
  const obj = (i: number, body: () => void) => {
    offs[i] = len
    put(`${i} 0 obj\n`)
    body()
    put('\nendobj\n')
  }
  const stream = (i: number, text: string) =>
    obj(i, () => put(`<< /Length ${enc.encode(text).length} >>\nstream\n${text}\nendstream`))
  const FIRST = 8
  put('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n')
  const kids = pages.map((_, i) => `${FIRST + i * 3} 0 R`).join(' ')
  obj(1, () => put('<< /Type /Catalog /Pages 2 0 R /Lang (vi) >>'))
  obj(2, () => put(`<< /Type /Pages /Kids [${kids}] /Count ${pages.length} >>`))
  obj(3, () =>
    put('<< /Type /Font /Subtype /Type0 /BaseFont /TrustAgentText /Encoding /Identity-H /DescendantFonts [4 0 R] /ToUnicode 6 0 R >>'),
  )
  obj(4, () =>
    put(
      '<< /Type /Font /Subtype /CIDFontType2 /BaseFont /TrustAgentText /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor 5 0 R /DW 500 /CIDToGIDMap /Identity >>',
    ),
  )
  obj(5, () =>
    put(
      '<< /Type /FontDescriptor /FontName /TrustAgentText /Flags 4 /FontBBox [0 -200 500 800] /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 >>',
    ),
  )
  stream(6, toUnicodeCMap())
  obj(7, () => put(`<< /Title ${pdfString(title || 'TrustAgent')} /Producer (TrustAgent) >>`))
  pages.forEach((pg, i) => {
    const p = FIRST + i * 3
    const cs = `q 595.28 0 0 841.89 0 0 cm /Im${i} Do Q\n${textLayer(pg.runs)}`
    obj(p, () =>
      put(
        `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im${i} ${p + 2} 0 R >> /Font << /F1 3 0 R >> >> /Contents ${p + 1} 0 R >>`,
      ),
    )
    stream(p + 1, cs)
    obj(p + 2, () => {
      put(
        `<< /Type /XObject /Subtype /Image /Width ${PW} /Height ${PH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${pg.jpg.length} >>\nstream\n`,
      )
      put(pg.jpg)
      put('\nendstream')
    })
  })
  const total = FIRST + pages.length * 3
  const xref = len
  put(`xref\n0 ${total}\n0000000000 65535 f \n`)
  for (let i = 1; i < total; i++) put(String(offs[i]).padStart(10, '0') + ' 00000 n \n')
  put(`trailer\n<< /Size ${total} /Root 1 0 R /Info 7 0 R >>\nstartxref\n${xref}\n%%EOF`)
  return new Blob(chunks as BlobPart[], { type: 'application/pdf' })
}

function family(variable: string, fallback: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(variable).trim()
  return v ? `${v}, ${fallback}` : fallback
}

export async function pdfDoc(title: string, blocks: Block[]): Promise<Blob> {
  if (document.fonts?.ready) await document.fonts.ready
  const ui = family('--font-ui', 'system-ui, sans-serif')
  const doc = family('--font-doc', 'Georgia, serif')
  const F = (w: number, s: number, f?: 'doc') => `${w} ${s}px ${f === 'doc' ? doc : ui}`
  const pages: HTMLCanvasElement[] = []
  const runs: TextRun[][] = []
  let x!: CanvasRenderingContext2D
  // fillText that also records the line for the text layer
  const text = (c: CanvasRenderingContext2D, page: number, t: string, px: number, py: number, size: number) => {
    c.fillText(t, px, py)
    const w = c.measureText(t).width
    runs[page].push({ t, x: c.textAlign === 'right' ? px - w : px, y: py, size, w })
  }
  let y = M
  const page = () => {
    const cv = document.createElement('canvas')
    cv.width = PW
    cv.height = PH
    const ctx = cv.getContext('2d')
    if (!ctx) throw new Error('canvas')
    x = ctx
    x.fillStyle = '#FFFFFF'
    x.fillRect(0, 0, PW, PH)
    pages.push(cv)
    runs.push([])
    y = M
    x.fillStyle = C.ink
    x.font = F(700, 26)
    text(x, pages.length - 1, 'TrustAgent', M, 64, 26)
    x.fillStyle = C.dim
    x.font = F(400, 20)
    x.textAlign = 'right'
    text(x, pages.length - 1, title, PW - M, 64, 20)
    x.textAlign = 'left'
    x.fillStyle = C.rule
    x.fillRect(M, 80, PW - 2 * M, 2)
  }
  const lines = (t: string, font: string, w: number) => {
    x.font = font
    const out: string[] = []
    for (const para of String(t).split('\n')) {
      let cur = ''
      for (const word of para.split(' ')) {
        const tr = cur ? `${cur} ${word}` : word
        if (x.measureText(tr).width > w && cur) {
          out.push(cur)
          cur = word
        } else cur = tr
      }
      out.push(cur)
    }
    return out
  }
  page()
  for (const b of blocks) {
    if (b.rule) {
      if (y + 40 > PH - M) page()
      y += b.gap ?? 18
      x.fillStyle = C.rule
      x.fillRect(M, y, PW - 2 * M, 2)
      y += 22
      continue
    }
    const size = b.s ?? 24
    const font = F(b.w ?? 400, size, b.f)
    const lh = Math.round(size * (b.lh ?? 1.5))
    const ls = lines(b.t ?? '', font, PW - 2 * M - (b.bar ? 26 : 0))
    if (y + Math.min(ls.length * lh, lh * 2) > PH - M) page()
    y += b.gap ?? 0
    let start = y
    for (const l of ls) {
      if (y + lh > PH - M) {
        if (b.bar) {
          x.fillStyle = C[b.bar]
          x.fillRect(M, start + 4, 5, y - start - 8)
        }
        page()
        start = y
      }
      x.font = font
      x.fillStyle = C[b.c ?? 'ink']
      text(x, pages.length - 1, l, M + (b.bar ? 26 : 0), y + lh * 0.78, size)
      y += lh
    }
    if (b.bar) {
      x.fillStyle = C[b.bar]
      x.fillRect(M, start + 4, 5, y - start - 8)
    }
  }
  pages.forEach((p, i) => {
    const c = p.getContext('2d') as CanvasRenderingContext2D
    c.fillStyle = C.dim
    c.font = F(400, 18)
    text(c, i, 'Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.', M, PH - 60, 18)
    c.textAlign = 'right'
    text(c, i, `Trang ${i + 1}/${pages.length}`, PW - M, PH - 60, 18)
  })
  const done = pages.map((p, i) => {
    const b = atob(p.toDataURL('image/jpeg', 0.92).split(',')[1])
    const u = new Uint8Array(b.length)
    for (let j = 0; j < b.length; j++) u[j] = b.charCodeAt(j)
    return { jpg: u, runs: runs[i] }
  })
  return pdfFromPages(done, title)
}
