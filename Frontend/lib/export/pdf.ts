// A4 PDF built in the browser: blocks of text that wrap and flow onto new pages, drawn with the page's own fonts
// on a canvas per page and embedded as JPEG. Light palette whatever the theme; fine print and page numbers on every
// page (DESIGN.md 11).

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

function pdfFromJpegs(pages: Uint8Array[]): Blob {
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
  put('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n')
  const kids = pages.map((_, i) => `${3 + i * 3} 0 R`).join(' ')
  obj(1, () => put('<< /Type /Catalog /Pages 2 0 R >>'))
  obj(2, () => put(`<< /Type /Pages /Kids [${kids}] /Count ${pages.length} >>`))
  pages.forEach((jpg, i) => {
    const p = 3 + i * 3
    const cs = `q 595.28 0 0 841.89 0 0 cm /Im${i} Do Q`
    obj(p, () =>
      put(
        `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im${i} ${p + 2} 0 R >> >> /Contents ${p + 1} 0 R >>`,
      ),
    )
    obj(p + 1, () => put(`<< /Length ${cs.length} >>\nstream\n${cs}\nendstream`))
    obj(p + 2, () => {
      put(
        `<< /Type /XObject /Subtype /Image /Width ${PW} /Height ${PH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpg.length} >>\nstream\n`,
      )
      put(jpg)
      put('\nendstream')
    })
  })
  const total = 3 + pages.length * 3
  const xref = len
  put(`xref\n0 ${total}\n0000000000 65535 f \n`)
  for (let i = 1; i < total; i++) put(String(offs[i]).padStart(10, '0') + ' 00000 n \n')
  put(`trailer\n<< /Size ${total} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`)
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
  let x!: CanvasRenderingContext2D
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
    y = M
    x.fillStyle = C.ink
    x.font = F(700, 26)
    x.fillText('TrustAgent', M, 64)
    x.fillStyle = C.dim
    x.font = F(400, 20)
    x.textAlign = 'right'
    x.fillText(title, PW - M, 64)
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
      x.fillText(l, M + (b.bar ? 26 : 0), y + lh * 0.78)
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
    c.fillText('Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.', M, PH - 60)
    c.textAlign = 'right'
    c.fillText(`Trang ${i + 1}/${pages.length}`, PW - M, PH - 60)
  })
  const jpgs = pages.map((p) => {
    const b = atob(p.toDataURL('image/jpeg', 0.92).split(',')[1])
    const u = new Uint8Array(b.length)
    for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i)
    return u
  })
  return pdfFromJpegs(jpgs)
}
