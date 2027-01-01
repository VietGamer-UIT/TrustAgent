// The look DESIGN.md fixes. Run: node scripts/check-style.mjs
// Colours come from the tokens in app/globals.css (hex only there, in tailwind.config.js and in the export files),
// nothing is set in capitals, and text tokens keep WCAG AA contrast (4.5:1) on paper and on their washes, both themes.
// A copyright line never ends on a fixed year; a start year before the current one is fine ("2026–{year}").
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const root = new URL('..', import.meta.url).pathname
const problems = []
const expect = (ok, message) => ok || problems.push(message)

const files = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? files(path) : /\.(tsx?|css|js|mjs)$/.test(name) ? [path] : []
  })
const HEX = /#[0-9a-f]{3}(?:[0-9a-f]{3})?\b/gi
const hexAllowed = (rel) => rel === 'app/globals.css' || rel.startsWith('lib/export/')
for (const path of ['app', 'components', 'lib'].flatMap((d) => files(join(root, d)))) {
  const rel = relative(root, path)
  const text = readFileSync(path, 'utf8')
  expect(!/uppercase|toUpperCase\(\)/.test(text), `${rel} sets text in capitals`)
  expect(!/(?:©|&copy;)[^\n{]*\b20\d\d\b(?!–\{)/.test(text), `${rel} has a fixed year in a copyright line; end it on the current year`)
  if (!hexAllowed(rel)) {
    const hex = text.replace(/['"`]#[a-z][\w-]*['"`]|href="#[\w-]+"|#(?:main|b-|i-)[\w-]*/gi, '').match(HEX)
    expect(!hex, `${rel} has hex colours (${hex?.slice(0, 3).join(', ')}); use a token from app/globals.css`)
  }
}

const css = readFileSync(join(root, 'app/globals.css'), 'utf8')
const tokens = (selector) => {
  const block = css.slice(css.indexOf(selector)).match(/\{([^}]*)\}/)[1]
  return Object.fromEntries([...block.matchAll(/--([\w-]+):([^;}]+)/g)].map(([, k, v]) => [k, v.trim()]))
}
const parse = (v) => {
  const hex = v.match(/^#([0-9a-f]{6})$/i)
  if (hex) return [0, 2, 4].map((i) => parseInt(hex[1].slice(i, i + 2), 16)).concat(1)
  const rgba = v.match(/^rgba\((\d+),(\d+),(\d+),([\d.]+)\)$/)
  if (rgba) return rgba.slice(1).map(Number)
  throw new Error(`cannot read colour ${v}`)
}
const over = (top, bottom) => top.slice(0, 3).map((c, i) => c * top[3] + bottom[i] * (1 - top[3])).concat(1)
const lum = (c) => {
  const [r, g, b] = c.slice(0, 3).map((x) => {
    x /= 255
    return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a, b) => {
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m)
  return (x + 0.05) / (y + 0.05)
}
for (const [theme, selector] of [['light', ':root,[data-theme=light]'], ['dark', '[data-theme=dark]']]) {
  const t = tokens(selector)
  const c = (name) => parse(t[name])
  const sheet = c('sheet')
  for (const bg of ['paper', 'sheet', 'sheet2'])
    for (const fg of ['ink', 'soft', 'dim', 'pen', 'seal', 'pass', 'warn', 'idle']) {
      const r = ratio(c(fg), over(c(bg), sheet))
      expect(r >= 4.5, `${theme}: --${fg} on --${bg} is ${r.toFixed(2)}:1, below 4.5:1`)
    }
  for (const [fg, wash] of [['seal', 'sealw'], ['pass', 'passw'], ['warn', 'warnw'], ['idle', 'idlew'], ['pen', 'penw'], ['ink', 'mark']]) {
    const r = ratio(c(fg), over(c(wash), sheet))
    expect(r >= 4.5, `${theme}: --${fg} on --${wash} is ${r.toFixed(2)}:1, below 4.5:1`)
  }
  const field = ratio(c('field'), over(c('sheet'), sheet))
  expect(field >= 3, `${theme}: field borders are ${field.toFixed(2)}:1, below 3:1`)
}

if (problems.length) {
  console.error(problems.map((p) => `FAIL ${p}`).join('\n'))
  process.exit(1)
}
console.log('style: ok')
