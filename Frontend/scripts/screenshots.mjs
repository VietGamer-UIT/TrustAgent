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
    await page.getByLabel('Mô tả việc cần kiểm tra').fill(text)
  }
  const confirmHeading = () => page.getByRole('heading', { name: 'Kiểm lại những gì máy đọc được' })
  const read = async (text) => {
    await describe(text)
    await page.getByRole('button', { name: 'Kiểm tra', exact: true }).click()
    await confirmHeading().waitFor()
  }
  const choice = (question) => page.getByRole('radiogroup', { name: question })
  // Keep each value the machine proposed (dashed choice) and nobody has confirmed yet, as a person would.
  const confirmAssumed = async () => {
    const guesses = page.locator('.qs .seg button.guess, .qs .numf button:text-is("Đúng")').locator('visible=true')
    for (let i = 0; i < 40 && (await guesses.count()); i++) await guesses.first().click()
  }
  const result = async () => {
    await page.getByRole('button', { name: 'Xem kết quả' }).click()
    await page.getByRole('complementary', { name: 'Thao tác với kết quả' }).waitFor()
  }

  await step('empty', async () => {
    await page.goto(BASE + '/')
    await page.getByRole('heading', { name: 'Kiểm tra một nghiệp vụ' }).waitFor()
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
    await page.getByRole('button', { name: 'Kiểm tra', exact: true }).click()
    await page.getByRole('button', { name: 'Đang đọc mô tả…' }).waitFor()
    await shot('02-reading')
    release()
    await confirmHeading().waitFor()
    await page.unroute('**/api/v1/facts/extract')
  })

  await step('unclear rows', async () => {
    await read(UNCLEAR)
    await page.getByText(/Còn \d+ dòng cần xác nhận/).waitFor()
    await shot('03-unclear-rows')
  })

  await step('misread row, before and after', async () => {
    await read(ERASED)
    const security = choice(/biện pháp bảo mật/)
    await security.hover()
    await shot('04-erased-before', { keepPointer: true })
    await security.getByRole('radio', { name: /^Không/ }).click()
    await page.getByText('Bạn đã sửa').first().waitFor()
    await confirmAssumed()
    await shot('05-erased-after')
    await result()
    await shot('06-violation')
  })

  await step('compliant', async () => {
    await read(COMPLIANT)
    await confirmAssumed()
    if (await page.getByRole('button', { name: 'Xem kết quả' }).isDisabled())
      throw new Error('compliant example still has open questions')
    await result()
    await page.getByText(/Đáp ứng \d+ quy định đã đối chiếu/).waitFor()
    await shot('07-compliant')
  })

  await step('network error', async () => {
    await page.route('**/api/v1/facts/extract', (route) => route.abort('internetdisconnected'))
    await describe(ERASED)
    await page.getByRole('button', { name: 'Kiểm tra', exact: true }).click()
    await page.getByRole('alert').filter({ hasText: 'Không kết nối được máy chủ' }).waitFor()
    await shot('08-network-error')
    await page.unroute('**/api/v1/facts/extract')
  })

  await step('log', async () => {
    await page.goto(BASE + '/audit-trail')
    await page.locator('ol.rows > li').first().waitFor()
    await shot('09-history')
  })

  await step('rules', async () => {
    await page.goto(BASE + '/quy-dinh')
    await page.locator('article.rule').first().waitFor()
    await shot('10-rules')
  })

  await step('ask', async () => {
    await page.goto(BASE + '/')
    await page.getByRole('button', { name: 'Hỏi TrustAgent' }).click()
    const panel = page.getByRole('dialog', { name: 'Hỏi TrustAgent' })
    await panel.getByRole('button', { name: 'Phạt hợp đồng tối đa bao nhiêu?' }).click()
    await panel.getByText(/Điều 301/).first().waitFor()
    await shot('11-ask')
  })

  await step('dark theme', async () => {
    await page.goto(BASE + '/')
    await page.getByRole('radio', { name: 'Tối' }).click()
    await shot('12-dark')
    await page.getByRole('radio', { name: 'Theo hệ thống' }).or(page.getByRole('radio').first()).first().click()
  })

  await context.close()
}

await browser.close()
if (failures.length) {
  console.error('Screenshots that failed:\n' + failures.join('\n'))
  process.exit(1)
}
console.log(`Saved screenshots to ${OUT}`)
