// The PDF export's text layer: Vietnamese lines written into the file come back out as the same text, so a reader can
// select, search and copy them. Uses pdftotext (poppler) when it is installed; otherwise checks the file's structure.
// Run: node --experimental-strip-types scripts/check-pdf.mjs
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { pdfFromPages } from '../lib/export/pdf.ts'

// A 1x1 white JPEG stands in for the page picture; text extraction does not read it.
const JPEG = Uint8Array.from(
  atob(
    '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q==',
  ),
  (c) => c.charCodeAt(0),
)
const lines = [
  'Có vi phạm: chuyển dữ liệu cá nhân ra nước ngoài',
  'Điều 301 Luật Thương mại 2005: mức phạt không quá 8% giá trị phần nghĩa vụ bị vi phạm.',
  'Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý.',
]
const runs = lines.map((t, i) => ({ t, x: 110, y: 200 + i * 40, size: 24, w: t.length * 11 }))
const blob = pdfFromPages([{ jpg: JPEG, runs }, { jpg: JPEG, runs: [{ t: 'Trang 2/2', x: 1000, y: 1694, size: 18, w: 80 }] }], 'Kết quả kiểm tra')
const bytes = new Uint8Array(await blob.arrayBuffer())
const raw = new TextDecoder('latin1').decode(bytes)

const fail = (m) => {
  console.error('pdf: ' + m)
  process.exit(1)
}
if (!raw.startsWith('%PDF-1.4')) fail('no PDF header')
if (!raw.includes('/ToUnicode 6 0 R')) fail('the text font has no ToUnicode map')
if (!raw.includes('3 Tr')) fail('the text layer is not invisible')
const xref = Number(raw.match(/startxref\n(\d+)/)?.[1])
if (!raw.slice(xref).startsWith('xref')) fail('startxref does not point at the xref table')

let tool = 'structure only (pdftotext not installed)'
try {
  execFileSync('pdftotext', ['-v'], { stdio: 'ignore' })
  const dir = mkdtempSync(join(tmpdir(), 'ta-pdf-'))
  try {
    const file = join(dir, 'x.pdf')
    writeFileSync(file, bytes)
    const text = execFileSync('pdftotext', ['-enc', 'UTF-8', file, '-'], { encoding: 'utf-8' })
    const flat = text.replace(/\s+/g, ' ')
    for (const l of [...lines, 'Trang 2/2']) if (!flat.includes(l)) fail(`text not found in the PDF: ${l}\n--- got ---\n${text}`)
    tool = 'pdftotext'
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
} catch (e) {
  if (e?.code !== 'ENOENT' && !String(e?.message).includes('ENOENT')) throw e
}
console.log(`pdf: ok (${tool})`)
