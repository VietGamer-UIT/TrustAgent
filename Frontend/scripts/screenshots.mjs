// Capture the main UI states at desktop and phone width into docs/screenshots/.
// Run through `python scripts/screenshots.py`, which starts a real API and the built UI first.
// Env: SHOT_BASE (UI address), SHOT_USER / SHOT_PASSWORD (basic auth), SHOT_CHANNEL (e.g. msedge; empty = Playwright's Chromium).
import { mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const BASE = process.env.SHOT_BASE ?? 'http://127.0.0.1:3000'
const OUT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'docs', 'screenshots')
const ERASED = 'Hệ thống chấm công lưu vân tay 2.000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập.'
const UNCLEAR = 'Công ty lưu dữ liệu khuôn mặt của khách hàng để mở cửa văn phòng.'
const COMPLIANT =
  'Công ty phát hành trái phiếu riêng lẻ, báo cáo tài chính năm trước đã kiểm toán, chỉ bán cho nhà đầu tư chứng khoán chuyên nghiệp, công bố kết quả chào bán sau 7 ngày.'
const SIZES = { desktop: { width: 1440, height: 900 }, mobile: { width: 375, height: 812 } }

mkdirSync(OUT, { recursive: true })
const browser = await chromium.launch({ channel: process.env.SHOT_CHANNEL || undefined })
const failures = []

for (const [size, viewport] of Object.entries(SIZES)) {
  const context = await browser.newContext({
    viewport,
    locale: 'vi-VN',
    reducedMotion: 'reduce',
    httpCredentials: process.env.SHOT_USER
      ? { username: process.env.SHOT_USER, password: process.env.SHOT_PASSWORD ?? '' }
      : undefined,
  })
  const page = await context.newPage()
  // Full page by growing the viewport to the page, so the sticky action bar sits at the bottom as a person sees it.
  const shot = async (name, { keepPointer = false } = {}) => {
    if (!keepPointer) await page.mouse.move(0, 0)
    const height = await page.evaluate(() => document.documentElement.scrollHeight)
    await page.setViewportSize({ width: viewport.width, height: Math.max(viewport.height, height) })
    await page.screenshot({ path: join(OUT, `${name}-${size}.png`) })
    await page.setViewportSize(viewport)
  }
  const step = async (name, fn) => {
    try {
      await fn()
    } catch (err) {
      failures.push(`${name} (${size}): ${err.message.split('\n')[0]}`)
    }
  }
  const describe = async (text) => {
    await page.goto(BASE + '/')
    await page.getByLabel('Mô tả hành vi hoặc giao dịch').fill(text)
  }
  const read = async (text) => {
    await describe(text)
    await page.getByRole('button', { name: 'Đọc dữ kiện' }).click()
    await page.getByRole('heading', { name: 'Rà dữ kiện máy đã đọc' }).waitFor()
  }
  const choice = (question) => page.getByRole('radiogroup', { name: question })
  // Keep each value the machine proposed (dashed choice) and nobody has confirmed yet, as a person would.
  const confirmAssumed = async () => {
    const guesses = page
      .locator('label:has(.sr-only:text("chưa xác nhận")), button:text-is("Đúng")')
      .locator('visible=true')
    for (let i = 0; i < 40 && (await guesses.count()); i++) await guesses.first().click()
  }

  await step('empty', async () => {
    await page.goto(BASE + '/')
    await page.getByRole('button', { name: 'Đọc dữ kiện' }).waitFor()
    await shot('01-empty')
  })

  await step('reading', async () => {
    let release
    const held = new Promise((r) => (release = r))
    await page.route('**/api/v1/facts/extract', async (route) => {
      await held
      await route.continue()
    })
    await describe(ERASED)
    await page.getByRole('button', { name: 'Đọc dữ kiện' }).click()
    await page.getByRole('button', { name: 'Đang đọc mô tả…' }).waitFor()
    await shot('02-reading')
    release()
    await page.getByRole('heading', { name: 'Rà dữ kiện máy đã đọc' }).waitFor()
    await page.unroute('**/api/v1/facts/extract')
  })

  await step('unclear rows', async () => {
    await read(UNCLEAR)
    await page.getByText(/Còn \d+ dòng cần trả lời/).waitFor()
    await shot('03-unclear-rows')
  })

  await step('misread row, before and after', async () => {
    await read(ERASED)
    const security = choice(/biện pháp bảo mật/)
    await security.hover()
    await shot('04-erased-before', { keepPointer: true })
    await security.locator('label', { hasText: /^Không$/ }).click()
    await page.getByText(/Đã sửa: Không/).waitFor()
    await confirmAssumed()
    await shot('05-erased-after')
    await page.getByRole('button', { name: 'Xem kết luận' }).click()
    await page.getByRole('heading', { name: 'Vi phạm', exact: true }).waitFor()
    await shot('06-violation')
  })

  await step('compliant', async () => {
    await read(COMPLIANT)
    await confirmAssumed()
    const verdict = page.getByRole('button', { name: 'Xem kết luận' })
    if (await verdict.isDisabled()) throw new Error('compliant example still has open questions')
    await verdict.click()
    await page.getByRole('heading', { name: 'Tuân thủ các quy tắc đã kiểm tra' }).waitFor()
    await shot('07-compliant')
  })

  await step('network error', async () => {
    await page.route('**/api/v1/facts/extract', (route) => route.abort('internetdisconnected'))
    await describe(ERASED)
    await page.getByRole('button', { name: 'Đọc dữ kiện' }).click()
    await page.getByRole('alert').filter({ hasText: 'Chưa thực hiện được' }).waitFor()
    await shot('08-network-error')
    await page.unroute('**/api/v1/facts/extract')
  })

  await step('history', async () => {
    await page.goto(BASE + '/audit-trail')
    await page.locator('ol li').first().waitFor()
    await shot('09-history')
  })

  await context.close()
}

await browser.close()
if (failures.length) {
  console.error('Screenshots that failed:\n' + failures.join('\n'))
  process.exit(1)
}
console.log(`Saved screenshots to ${OUT}`)
