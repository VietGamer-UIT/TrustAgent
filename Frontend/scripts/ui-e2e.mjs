// End-to-end check of the real UI in a browser, run by scripts/verify.py against a built UI and a real API.
// Env: UI_BASE (UI address), UI_USER / UI_PASSWORD (basic auth). Uses Playwright's Chromium, else Edge or Chrome.
import { chromium } from 'playwright'

const BASE = process.env.UI_BASE ?? 'http://127.0.0.1:3000'
const ERASED = 'Hệ thống chấm công lưu vân tay 2.000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập.'
const ABROAD =
  'Tổ chức chuyển dữ liệu cá nhân cơ bản của 20.000 khách hàng sang máy chủ ở Nhật Bản và nộp hồ sơ đánh giá tác động sau 30 ngày.'
// The machine reads "đúng hạn" and every fact as stated: no row is open or assumed, yet the payment was late.
const REFUSED = 'Doanh nghiệp nộp thuế GTGT quý 2 đúng hạn nhưng giao dịch bị ngân hàng từ chối, sau hạn mới nộp lại được.'
const LICENSED = 'Tổ chức được cấp giấy phép hoạt động và đăng ký thuế lần đầu sau 7 ngày.'

async function launch() {
  for (const channel of [undefined, 'msedge', 'chrome']) {
    try {
      return await chromium.launch({ channel })
    } catch {}
  }
  throw new Error('no browser: run `npx playwright install chromium` in Frontend/')
}

const browser = await launch()
const context = await browser.newContext({
  locale: 'vi-VN',
  httpCredentials: { username: process.env.UI_USER ?? '', password: process.env.UI_PASSWORD ?? '' },
})
const page = await context.newPage()
page.setDefaultTimeout(20000)
const failures = []
const check = async (name, fn) => {
  try {
    await fn()
    console.log(`PASS ${name}`)
  } catch (err) {
    failures.push(name)
    // UI_E2E_SHOTS=<folder> keeps a full-page picture of each failure.
    if (process.env.UI_E2E_SHOTS)
      await page.screenshot({ path: `${process.env.UI_E2E_SHOTS}/fail-${failures.length}.png`, fullPage: true })
    console.log(`FAIL ${name}: ${err.message.split('\n').slice(0, 3).join(' | ')}`)
  }
}
const expect = (ok, what) => {
  if (!ok) throw new Error(what)
}

const verdictButton = () => page.getByRole('button', { name: 'Xem kết luận' })
const read = async (text) => {
  await page.goto(BASE + '/')
  await page.getByLabel('Mô tả hành vi hoặc giao dịch').fill(text)
  await page.getByRole('button', { name: 'Đọc dữ kiện' }).click()
  await page.getByRole('heading', { name: 'Rà dữ kiện máy đã đọc' }).waitFor()
}
const choose = (question, answer) =>
  page.getByRole('radiogroup', { name: question }).locator('label', { hasText: new RegExp(`^${answer}`) }).click()
// Keep every value the machine proposed and nobody has confirmed yet, one click each; answer any open question
// with "Chưa rõ".
const confirmTheRest = async () => {
  const proposals = page.locator('label:has(.sr-only:text("chưa xác nhận")), button:text-is("Đúng")').locator('visible=true')
  for (let i = 0; i < 40 && (await proposals.count()); i++) await proposals.first().click()
  const open = page.locator('li:has(span:text-is("Cần trả lời"))')
  for (let i = 0; i < 40 && (await open.count()); i++)
    await open.first().locator('label:text-is("Chưa rõ"), button:text-is("Chưa rõ")').first().click()
}
const verdictText = async () => {
  await page.getByRole('region', { name: 'Bước 3: kết luận' }).waitFor()
  return page.getByRole('region', { name: 'Bước 3: kết luận' }).innerText()
}

await check('no verdict before every row the rules use is confirmed, even rows read as stated', async () => {
  await read(REFUSED)
  expect(await verdictButton().isDisabled(), '"Xem kết luận" is enabled with nothing confirmed')
})

await check('the misread row corrected gives a violation that names the change', async () => {
  await read(ERASED)
  await choose('Đã áp dụng biện pháp bảo mật', 'Không')
  expect(await verdictButton().isDisabled(), 'enabled with rows still unconfirmed')
  await confirmTheRest()
  await verdictButton().click()
  const text = await verdictText()
  expect(text.includes('Vi phạm'), 'no violation')
  expect(text.includes('Đã sửa: Không'), 'the corrected row is not listed')
  expect(text.includes('Dữ kiện kết luận dựa vào'), 'the confirmed facts are not listed')
})

await check('a head count typed with Vietnamese thousands dots is read as thousands', async () => {
  await read(ABROAD)
  const box = page.getByRole('spinbutton', { name: /Số chủ thể có dữ liệu nhạy cảm/ }).or(
    page.getByRole('textbox', { name: /Số chủ thể có dữ liệu nhạy cảm/ }),
  )
  await box.fill('15.000')
  await box.blur()
  await choose('đánh giá tác động đến an ninh quốc gia', 'Không')
  await confirmTheRest()
  await verdictButton().click()
  const text = await verdictText()
  expect(text.includes('Vi phạm'), `15.000 people without a national-security assessment is not a violation: ${text.slice(0, 120)}`)
  expect(text.includes('15.000'), 'the confirmed head count is not shown as 15.000')
})

await check('a question a flipped answer opens can be answered after "Sửa dữ kiện"', async () => {
  await read(LICENSED)
  await choose('nhà cung cấp nước ngoài', 'Có')
  await confirmTheRest()
  await verdictButton().click()
  await verdictText()
  const asked = await page.getByRole('region', { name: /Câu hỏi còn mở/ }).innerText()
  expect(asked.includes('Đã đăng ký thuế chưa'), 'the open question is not asked')
  await page.getByRole('button', { name: 'Sửa dữ kiện' }).click()
  await page.getByRole('heading', { name: 'Rà dữ kiện máy đã đọc' }).waitFor()
  await choose('Đã đăng ký thuế chưa', 'Có')
  await confirmTheRest()
  await verdictButton().click()
  await verdictText()
  const open = page.getByRole('region', { name: /Câu hỏi còn mở/ })
  const still = (await open.count()) ? await open.innerText() : ''
  expect(!still.includes('Đã đăng ký thuế chưa'), 'the answered question is asked again')
})

await check('a question from another area than the deciding one opens on its own row', async () => {
  await read(
    'Hợp đồng cung cấp dịch vụ trị giá 500 triệu đồng, phạt vi phạm 60 triệu đồng. Hệ thống chấm công lưu vân tay nhân viên, có mã hóa, có phân quyền truy cập.',
  )
  await choose('Có chuyển dữ liệu cá nhân ra nước ngoài', 'Có')
  await confirmTheRest()
  await verdictButton().click()
  await verdictText()
  await page.getByRole('button', { name: 'Sửa dữ kiện' }).click()
  await page.getByRole('heading', { name: 'Rà dữ kiện máy đã đọc' }).waitFor()
  const row = page.locator('li', { hasText: 'Số ngày từ khi chuyển ra nước ngoài đến khi nộp hồ sơ' })
  expect(await row.locator('span:text-is("Cần trả lời")').isVisible(), 'the data-protection question is not asked')
  expect(await verdictButton().isDisabled(), 'a verdict is allowed with the question unanswered')
})

await check('answers settled for one description never carry into another after a failed read', async () => {
  await read(ERASED)
  await confirmTheRest()
  await verdictButton().click()
  await verdictText()
  await page.getByRole('button', { name: 'Kiểm tra mô tả khác' }).click()
  await page
    .getByLabel('Mô tả hành vi hoặc giao dịch')
    .fill('Hệ thống chấm công lưu vân tay 2.000 nhân viên, chưa mã hóa, chưa phân quyền truy cập, không chuyển ra nước ngoài.')
  let failed = false
  await page.route('**/api/v1/facts/extract', (route) => {
    if (failed) return route.continue()
    failed = true
    return route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"Tạm thời không phục vụ được."}' })
  })
  await page.getByRole('button', { name: 'Đọc dữ kiện' }).click()
  await page.getByRole('alert').filter({ hasText: 'Chưa thực hiện được' }).waitFor()
  await page.getByRole('button', { name: 'Thử lại' }).click()
  await page.getByRole('heading', { name: 'Rà dữ kiện máy đã đọc' }).waitFor()
  await page.unroute('**/api/v1/facts/extract')
  expect(await verdictButton().isDisabled(), 'the new description is ready for a verdict with nothing confirmed')
})

await browser.close()
if (failures.length) {
  console.log(`${failures.length} UI check(s) failed`)
  process.exit(1)
}
console.log('ui e2e: ok')
