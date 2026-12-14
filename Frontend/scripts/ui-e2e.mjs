// End-to-end check of the real UI in a browser, run by scripts/verify.py against a built UI and a real API.
// It uses the site the way a person does: every button on the three pages, the files they make, the keyboard,
// both themes and a phone-sized screen. Env: UI_BASE (UI address), UI_USER / UI_PASSWORD (basic auth),
// UI_E2E_SHOTS=<folder> keeps a picture of each failure. Uses Playwright's Chromium, else Edge or Chrome.
import { readFile } from 'node:fs/promises'

import { chromium } from 'playwright'

const BASE = process.env.UI_BASE ?? 'http://127.0.0.1:3000'
const ERASED = 'Hệ thống chấm công lưu vân tay 2.000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập.'
const ABROAD =
  'Tổ chức chuyển dữ liệu cá nhân cơ bản của 20.000 khách hàng sang máy chủ ở Nhật Bản và nộp hồ sơ đánh giá tác động sau 30 ngày.'
// The machine reads "đúng hạn" and every fact as stated: no row is open or assumed, yet the payment was late.
const REFUSED = 'Doanh nghiệp nộp thuế GTGT quý 2 đúng hạn nhưng giao dịch bị ngân hàng từ chối, sau hạn mới nộp lại được.'
const LICENSED = 'Tổ chức được cấp giấy phép hoạt động và đăng ký thuế lần đầu sau 7 ngày.'
const NOWHERE = 'Cả nhà đi dạo công viên vào cuối tuần, trời đẹp và mát mẻ.'
const PENALTY = 'Hợp đồng mua bán trị giá 500 triệu đồng, phạt vi phạm 60 triệu đồng.'

async function launch() {
  for (const channel of [undefined, 'msedge', 'chrome']) {
    try {
      return await chromium.launch({ channel })
    } catch {}
  }
  throw new Error('no browser: run `npx playwright install chromium` in Frontend/')
}

const browser = await launch()
const auth = { username: process.env.UI_USER ?? '', password: process.env.UI_PASSWORD ?? '' }
const failures = []
const pageErrors = []
let page

async function newPage(options = {}) {
  const context = await browser.newContext({
    locale: 'vi-VN',
    httpCredentials: auth,
    acceptDownloads: true,
    reducedMotion: 'reduce',
    ...options,
  })
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE })
  const p = await context.newPage()
  p.setDefaultTimeout(20000)
  p.on('pageerror', (err) => pageErrors.push(`${p.url()}: ${err.message}`))
  p.on('console', (msg) => {
    // A failed request logs a console error by itself; the tests cause some on purpose.
    if (msg.type() === 'error' && !msg.text().startsWith('Failed to load resource')) pageErrors.push(`${p.url()}: ${msg.text()}`)
  })
  return p
}

const check = async (name, fn) => {
  try {
    await fn()
    console.log(`PASS ${name}`)
  } catch (err) {
    failures.push(name)
    if (process.env.UI_E2E_SHOTS && page)
      await page.screenshot({ path: `${process.env.UI_E2E_SHOTS}/fail-${failures.length}.png`, fullPage: true }).catch(() => {})
    console.log(`FAIL ${name}: ${err.message.split('\n').slice(0, 3).join(' | ')}`)
  }
}
const expect = (ok, what) => {
  if (!ok) throw new Error(what)
}
const focused = (locator) => locator.evaluate((el) => el === document.activeElement)

// -- the check page
const box = () => page.getByLabel('Mô tả việc cần kiểm tra')
const startButton = () => page.getByRole('button', { name: 'Kiểm tra', exact: true })
const resultButton = () => page.getByRole('button', { name: 'Xem kết quả' })
const describeHeading = () => page.getByRole('heading', { name: 'Kiểm tra một nghiệp vụ' })
const confirmHeading = () => page.getByRole('heading', { name: 'Kiểm lại những gì máy đọc được' })
const actions = () => page.getByRole('complementary', { name: 'Thao tác với kết quả' })
const read = async (text) => {
  await page.goto(BASE + '/')
  await box().fill(text)
  await startButton().click()
  await confirmHeading().waitFor()
}
const choose = (question, answer) =>
  page.getByRole('radiogroup', { name: question }).getByRole('radio', { name: new RegExp(`^${answer}`) }).click()
// Keep every value the machine proposed, one press each; answer every open question with "Chưa rõ".
const confirmTheRest = async () => {
  for (let i = 0; i < 60; i++) {
    const guess = page.locator('.qs .seg button.guess, .qs .numf button:text-is("Đúng")').locator('visible=true')
    if (await guess.count()) {
      await guess.first().click()
      continue
    }
    const open = page.locator('.qs li.q:has(.tagw)').locator('visible=true')
    if (!(await open.count())) return
    await open.first().getByRole('radio', { name: 'Chưa rõ' }).or(open.first().getByRole('button', { name: 'Chưa rõ' })).first().click()
  }
}
const seeResult = async () => {
  await resultButton().click()
  await actions().waitFor()
  return (await page.locator('main').textContent()) ?? ''
}
const download = async (trigger) => {
  const [file] = await Promise.all([page.waitForEvent('download'), trigger()])
  return { name: file.suggestedFilename(), bytes: await readFile(await file.path()) }
}

page = await newPage()

await check('the check page counts the rules the server checks and waits for a description', async () => {
  await page.goto(BASE + '/')
  await describeHeading().waitFor()
  await page.getByText(/đối chiếu với 16 quy định trong 6 lĩnh vực/).waitFor()
  expect(await startButton().isDisabled(), '"Kiểm tra" is enabled with an empty description')
})

await check('each sample fills the description and the live panel names its area', async () => {
  await page.goto(BASE + '/')
  const chips = page.locator('.ex .chip')
  expect((await chips.count()) === 4, `${await chips.count()} sample buttons, expected 4`)
  for (let i = 0; i < 4; i++) {
    await chips.nth(i).click()
    expect((await box().inputValue()).length > 40, `sample ${i + 1} left the box empty`)
    expect((await chips.nth(i).getAttribute('aria-pressed')) === 'true', `sample ${i + 1} is not shown as chosen`)
  }
  await page.getByRole('button', { name: 'Phạt hợp đồng' }).click()
  await page.getByRole('complementary', { name: 'TrustAgent đang đọc' }).getByText('Phạt vi phạm hợp đồng').first().waitFor()
})

await check('the description survives a reload, and Ctrl+Enter starts the check', async () => {
  await page.goto(BASE + '/')
  await box().fill(PENALTY)
  await page.waitForTimeout(300)
  await page.reload()
  expect((await box().inputValue()) === PENALTY, 'the unfinished description was lost on reload')
  await box().press('Control+Enter')
  await confirmHeading().waitFor()
})

await check('no result before every row the rules use is confirmed, even rows read as stated', async () => {
  await read(REFUSED)
  expect(await resultButton().isDisabled(), '"Xem kết quả" is enabled with nothing confirmed')
  await page.getByText(/Còn \d+ dòng cần xác nhận/).waitFor()
})

await check('the misread row corrected gives a violation that names the change, with the law quoted', async () => {
  const keep = page
  page = await newPage({ reducedMotion: 'no-preference' })
  try {
    await read(ERASED)
    await choose('Đã áp dụng biện pháp bảo mật chưa?', 'Không')
    expect(await resultButton().isDisabled(), 'enabled with rows still unconfirmed')
    await confirmTheRest()
    await resultButton().click()
    await page.getByText(/Đang đối chiếu|Đã đối chiếu xong/).first().waitFor()
    await actions().waitFor()
    const text = (await page.locator('main').textContent()) ?? ''
    expect(text.includes('Có vi phạm'), 'no violation')
    expect(/\d+ trong \d+ quy định bị vi phạm/.test(text), 'no count line')
    expect(text.includes('Dữ kiện bạn đã sửa'), 'the corrected row is not listed')
    expect(text.includes('Nghị định 356/2025/NĐ-CP'), 'the violation has no citation')
    expect(await page.locator('main blockquote').first().isVisible(), 'the law is not quoted')
  } finally {
    await page.context().close()
    page = keep
  }
})

await check('the result copies, makes a PDF and a text file, and goes back to the answers', async () => {
  await read(ERASED)
  await choose('Đã áp dụng biện pháp bảo mật chưa?', 'Không')
  await confirmTheRest()
  await seeResult()
  await page.getByRole('button', { name: 'Sao chép kết quả' }).click()
  await page.getByRole('status').filter({ hasText: 'Đã sao chép kết quả' }).waitFor()
  const copied = await page.evaluate(() => navigator.clipboard.readText())
  expect(copied.includes('Có vi phạm') && copied.includes('Nghị định'), 'the copied text is not the result')
  const pdf = await download(() => page.getByRole('button', { name: 'Tải file PDF' }).click())
  expect(/^ket-qua-trustagent-\d{4}-\d{2}-\d{2}\.pdf$/.test(pdf.name), `PDF named ${pdf.name}`)
  expect(pdf.bytes.subarray(0, 5).toString() === '%PDF-' && pdf.bytes.length > 2000, 'the PDF is not a PDF')
  // the text layer: each line is written as UTF-16 hex, so the words can be selected and copied
  const hex = (t) => [...t].map((c) => c.charCodeAt(0).toString(16).padStart(4, '0')).join('')
  expect(pdf.bytes.toString('latin1').includes(hex('Có vi phạm')), 'the PDF has no selectable text')
  const txt = await download(() => page.getByRole('button', { name: 'Tải file văn bản' }).click())
  expect(/^ket-qua-trustagent-\d{4}-\d{2}-\d{2}\.txt$/.test(txt.name), `text file named ${txt.name}`)
  expect(txt.bytes.toString('utf8').includes('Có vi phạm'), 'the text file has no result')
  await page.getByRole('button', { name: 'Sửa dữ kiện' }).click()
  await confirmHeading().waitFor()
  expect(!(await resultButton().isDisabled()), 'the answers given before were lost')
  await seeResult()
  await page.goBack()
  await confirmHeading().waitFor()
})

await check('"Kiểm tra việc khác" starts over with an empty description', async () => {
  await read(PENALTY)
  await confirmTheRest()
  await seeResult()
  await page.getByRole('button', { name: 'Kiểm tra việc khác' }).click()
  await describeHeading().waitFor()
  expect((await box().inputValue()) === '', 'the old description is still there')
})

await check('a head count typed with Vietnamese thousands dots is read as thousands', async () => {
  await read(ABROAD)
  const field = page.getByRole('textbox', { name: /Số chủ thể có dữ liệu nhạy cảm/ })
  await field.fill('abc')
  await page.getByRole('alert').filter({ hasText: 'Chỉ nhập số nguyên' }).waitFor()
  expect(await resultButton().isDisabled(), 'a result is allowed with a number that is not one')
  await field.fill('15.000')
  await field.blur()
  expect((await field.inputValue()) === '15.000', `the field shows ${await field.inputValue()}`)
  await choose('đánh giá tác động đến an ninh quốc gia', 'Không')
  await confirmTheRest()
  const text = await seeResult()
  expect(text.includes('Có vi phạm'), `15.000 people without a national-security assessment is not a violation: ${text.slice(0, 160)}`)
  expect(text.includes('15.000'), 'the confirmed head count is not shown as 15.000')
})

await check('a question a flipped answer opens can be answered from the result', async () => {
  await read(LICENSED)
  await choose('nhà cung cấp nước ngoài', 'Có')
  await confirmTheRest()
  const text = await seeResult()
  expect(text.includes('Cần bạn trả lời'), 'the open questions are not listed')
  expect(text.includes('Đã đăng ký thuế chưa'), 'the open question is not asked')
  await page.getByRole('button', { name: 'Trả lời câu hỏi' }).click()
  await confirmHeading().waitFor()
  await choose('Đã đăng ký thuế chưa', 'Có')
  await confirmTheRest()
  const again = await seeResult()
  const asked = again.includes('Cần bạn trả lời') ? again.slice(again.indexOf('Cần bạn trả lời')) : ''
  expect(!asked.includes('Đã đăng ký thuế chưa'), 'the answered question is asked again')
})

await check('a question from another area than the deciding one opens on its own row', async () => {
  await read(
    'Hợp đồng cung cấp dịch vụ trị giá 500 triệu đồng, phạt vi phạm 60 triệu đồng. Hệ thống chấm công lưu vân tay nhân viên, có mã hóa, có phân quyền truy cập.',
  )
  await choose('Có chuyển dữ liệu cá nhân ra nước ngoài không?', 'Có')
  await confirmTheRest()
  await seeResult()
  await actions()
    .getByRole('button', { name: /Sửa dữ kiện/ })
    .or(page.getByRole('button', { name: 'Trả lời câu hỏi' }))
    .first()
    .click()
  await confirmHeading().waitFor()
  const row = page.locator('li.q', { hasText: 'Số ngày từ khi chuyển ra nước ngoài đến khi nộp hồ sơ' })
  expect(await row.locator('.tagw').isVisible(), 'the data-protection question is not asked')
  expect(await resultButton().isDisabled(), 'a result is allowed with the question unanswered')
})

await check('a failed read shows the error, and "Thử lại" reads again without carrying answers over', async () => {
  await page.goto(BASE + '/')
  await box().fill('Hệ thống chấm công lưu vân tay 2.000 nhân viên, chưa mã hóa, chưa phân quyền truy cập, không chuyển ra nước ngoài.')
  let failed = false
  await page.route('**/api/v1/facts/extract', (route) => {
    if (failed) return route.continue()
    failed = true
    return route.abort('connectionrefused')
  })
  await startButton().click()
  await page.getByRole('alert').filter({ hasText: 'Không kết nối được máy chủ. Thử lại sau ít phút.' }).waitFor()
  await page.getByRole('button', { name: 'Thử lại' }).click()
  await confirmHeading().waitFor()
  await page.unroute('**/api/v1/facts/extract')
  expect(await resultButton().isDisabled(), 'the new description is ready for a result with nothing confirmed')
})

await check('an expired confirmation offers "Đọc lại mô tả" and keeps the answers', async () => {
  await read(PENALTY)
  await confirmTheRest()
  await page.route('**/api/v1/facts/verify', (route) =>
    route.fulfill({ status: 409, contentType: 'application/json', body: '{"detail":"used"}' }),
  )
  await resultButton().click()
  await page.getByRole('alert').filter({ hasText: 'Phiên xác nhận đã hết hạn. Đọc lại mô tả để tiếp tục.' }).waitFor()
  await page.unroute('**/api/v1/facts/verify')
  await page.getByRole('button', { name: 'Đọc lại mô tả' }).click()
  await confirmHeading().waitFor()
  expect(!(await resultButton().isDisabled()), 'the answers were lost on the second read')
  await seeResult()
})

await check('too many checks in a minute shows the wait message', async () => {
  await page.goto(BASE + '/')
  await box().fill(PENALTY)
  await page.route('**/api/v1/facts/extract', (route) =>
    route.fulfill({ status: 429, contentType: 'application/json', body: '{"detail":"Too many requests"}' }),
  )
  await startButton().click()
  await page.getByRole('alert').filter({ hasText: 'Bạn đã kiểm tra nhiều lần liền. Thử lại sau 1 phút.' }).waitFor()
  await page.unroute('**/api/v1/facts/extract')
})

await check('a description in no area offers the areas, and can still be checked as out of scope', async () => {
  await page.goto(BASE + '/')
  await box().fill(NOWHERE)
  await startButton().click()
  await page.getByText('Máy chưa nhận ra lĩnh vực nào trong mô tả này.').waitFor()
  const again = page.getByRole('button', { name: 'Đọc lại với lĩnh vực đã chọn' })
  expect(await again.isDisabled(), 'reading again is allowed with no area chosen')
  await page.getByRole('group', { name: 'Chọn lĩnh vực' }).getByRole('button', { name: 'Phạt vi phạm hợp đồng' }).click()
  await again.click()
  await confirmHeading().waitFor()
  await page.getByRole('button', { name: 'Sửa mô tả' }).click()
  await describeHeading().waitFor()
  await box().fill(NOWHERE + ' Không có gì thêm.')
  await startButton().click()
  await page.getByRole('button', { name: 'Vẫn xem kết quả' }).click()
  await actions().waitFor()
  await page.getByText('Mô tả không thuộc lĩnh vực nào TrustAgent kiểm tra.').first().waitFor()
})

await check('the stepper goes back to a finished step', async () => {
  await read(PENALTY)
  await page.getByRole('list', { name: 'Các bước' }).getByRole('button').first().click()
  await describeHeading().waitFor()
  expect((await box().inputValue()) === PENALTY, 'the description was lost going back')
})

// -- the log
await check('the log shows this browser’s checks, filters them and keeps the filter in the address', async () => {
  await page.goto(BASE + '/audit-trail')
  await page.getByRole('heading', { name: 'Nhật ký kiểm tra' }).waitFor()
  const rows = page.locator('ol.rows > li')
  await rows.first().waitFor()
  const all = await rows.count()
  expect(all >= 5, `only ${all} checks in the log`)
  const tile = page.locator('.stats').getByRole('button', { name: /Có vi phạm/ })
  await tile.click()
  expect((await tile.getAttribute('aria-pressed')) === 'true', 'the tile is not shown as pressed')
  expect(page.url().includes('kq=violation'), `the filter is not in the address: ${page.url()}`)
  const violations = await rows.count()
  expect(violations > 0 && violations < all, `${violations} of ${all} rows after filtering`)
  for (const row of await rows.all()) expect((await row.textContent()).includes('Có vi phạm'), 'a row that is not a violation')
  await page.reload()
  await rows.first().waitFor()
  expect((await rows.count()) === violations, 'the filter was lost on reload')
  const first = rows.first().getByRole('button')
  await first.click()
  expect((await first.getAttribute('aria-expanded')) === 'true', 'the row does not open')
  await rows.first().locator('.more').waitFor()
  await page.locator('.stats').getByRole('button', { name: /Tất cả/ }).click()
  await page.locator('h1').click()
  await page.keyboard.press('/')
  const search = page.getByPlaceholder('Tìm theo nội dung mô tả hoặc quy định')
  expect(await focused(search), '"/" does not focus the search')
  await page.keyboard.type('không có chữ này')
  await page.getByText('Không có lần kiểm tra nào khớp bộ lọc.').waitFor()
  await page.locator('.empty').getByRole('button', { name: 'Xóa bộ lọc' }).click()
  await rows.first().waitFor()
  expect((await rows.count()) === all, 'clearing the filter does not bring every row back')
  await page.getByLabel('Lọc theo lĩnh vực').selectOption({ label: 'Phạt vi phạm hợp đồng' })
  expect((await rows.count()) > 0, 'no contract checks in the log')
  for (const row of await rows.all()) expect((await row.textContent()).includes('Phạt vi phạm hợp đồng'), 'a row from another area')
  await page.getByLabel('Lọc theo lĩnh vực').selectOption('')
})

await check('the log exports Excel, PDF and text, and its menu works by keyboard', async () => {
  await page.goto(BASE + '/audit-trail')
  await page.locator('ol.rows > li').first().waitFor()
  const menu = page.getByRole('button', { name: 'Xuất file' })
  await menu.click()
  await page.getByRole('menuitem').first().waitFor()
  expect(await focused(page.getByRole('menuitem').first()), 'the menu does not take focus')
  await page.keyboard.press('ArrowDown')
  expect(await focused(page.getByRole('menuitem').nth(1)), 'ArrowDown does not move in the menu')
  await page.keyboard.press('Escape')
  expect(await page.getByRole('menu').isHidden(), 'Escape does not close the menu')
  expect(await focused(menu), 'focus does not return to "Xuất file"')
  await menu.click()
  await page.locator('h1').click()
  expect(await page.getByRole('menu').isHidden(), 'a click outside does not close the menu')
  for (const [item, ext, magic] of [
    [/^XLS/, 'xlsx', 'PK'],
    [/^PDF/, 'pdf', '%PDF-'],
    [/^TXT/, 'txt', ''],
  ]) {
    await menu.click()
    const file = await download(() => page.getByRole('menuitem', { name: item }).click())
    expect(new RegExp(`^nhat-ky-trustagent-\\d{4}-\\d{2}-\\d{2}\\.${ext}$`).test(file.name), `${ext} named ${file.name}`)
    expect(file.bytes.subarray(0, magic.length).toString() === magic && file.bytes.length > 200, `the ${ext} file is not one`)
    if (ext === 'txt') expect(file.bytes.toString('utf8').includes('Nhật ký kiểm tra TrustAgent'), 'the text file has no title')
    await page.getByRole('status').filter({ hasText: 'Đã tải' }).waitFor()
  }
})

await check('a new browser has an empty log that leads to the check page', async () => {
  const keep = page
  page = await newPage()
  try {
    await page.goto(BASE + '/audit-trail')
    await page.getByText('Chưa có lần kiểm tra nào.').waitFor()
    expect(await page.getByRole('button', { name: 'Xuất file' }).isDisabled(), 'an empty log can be exported')
    await page.locator('.empty').getByRole('link', { name: 'Kiểm tra một nghiệp vụ' }).click()
    await describeHeading().waitFor()
  } finally {
    await page.context().close()
    page = keep
  }
})

// -- the rules
await check('the rules page lists every rule, filters by area and search, and opens a sample', async () => {
  await page.goto(BASE + '/quy-dinh')
  await page.getByRole('heading', { name: 'Quy định đang kiểm' }).waitFor()
  await page.getByText('16 quy định trong 6 lĩnh vực, trích nguyên văn từ văn bản luật').waitFor()
  const cards = page.locator('article.rule')
  expect((await cards.count()) === 16, `${await cards.count()} rules shown`)
  const nav = page.getByRole('navigation', { name: 'Lĩnh vực' })
  await nav.getByRole('button', { name: /Trái phiếu doanh nghiệp riêng lẻ/ }).click()
  expect((await cards.count()) === 4, `${await cards.count()} bond rules shown`)
  await nav.getByRole('button', { name: /Tất cả lĩnh vực/ }).click()
  const search = page.getByPlaceholder('Tìm theo tên, điều khoản hoặc nội dung')
  await search.fill('Điều 301')
  expect((await cards.count()) === 1, `${await cards.count()} rules match "Điều 301"`)
  await search.fill('không có quy định này')
  await page.getByText(/Không tìm thấy quy định nào/).waitFor()
  await search.fill('trái phiếu')
  await cards.getByRole('button', { name: 'Thử với một ví dụ' }).first().click()
  await describeHeading().waitFor()
  expect((await box().inputValue()).includes('trái phiếu'), 'the sample did not open on the check page')
})

// -- ask
await check('"Hỏi TrustAgent" answers from the rules with the citation, and says when it cannot', async () => {
  await page.goto(BASE + '/')
  const open = page.getByRole('button', { name: 'Hỏi TrustAgent' })
  await open.click()
  const panel = page.getByRole('dialog', { name: 'Hỏi TrustAgent' })
  await panel.waitFor()
  await panel.getByRole('button', { name: 'Phạt hợp đồng tối đa bao nhiêu?' }).click()
  await panel.getByText(/Điều 301/).first().waitFor()
  await panel.getByLabel('Câu hỏi của bạn').fill('Hôm nay trời có mưa không?')
  await panel.getByRole('button', { name: 'Gửi' }).click()
  await panel.getByText(/Mình chỉ trả lời về 16 quy định/).waitFor()
  await page.keyboard.press('Escape')
  await panel.waitFor({ state: 'hidden' })
  expect(await focused(open), 'focus does not return to "Hỏi TrustAgent"')
})

// -- the frame
await check('the tabs, the brand link and the theme switch work, and the theme is kept', async () => {
  await page.goto(BASE + '/')
  const nav = page.getByRole('navigation', { name: 'Trang' })
  await nav.getByRole('link', { name: /Nhật ký/ }).click()
  await page.getByRole('heading', { name: 'Nhật ký kiểm tra' }).waitFor()
  expect((await nav.getByRole('link', { name: /Nhật ký/ }).getAttribute('aria-current')) === 'page', 'the tab is not marked current')
  await nav.getByRole('link', { name: /Quy định/ }).click()
  await page.getByRole('heading', { name: 'Quy định đang kiểm' }).waitFor()
  await page.getByRole('link', { name: 'TrustAgent, về trang kiểm tra' }).click()
  await describeHeading().waitFor()
  await page.getByRole('radio', { name: 'Tối' }).click()
  expect((await page.locator('html').getAttribute('data-theme')) === 'dark', 'dark theme not applied')
  await page.reload()
  expect((await page.locator('html').getAttribute('data-theme')) === 'dark', 'dark theme not kept after reload')
  await page.getByRole('radio', { name: 'Tối', checked: true }).waitFor()
  expect((await page.locator('html').getAttribute('data-theme')) === 'dark', 'dark theme lost once the page is ready')
  await page.getByRole('radio', { name: 'Sáng' }).click()
  expect((await page.locator('html').getAttribute('data-theme')) === 'light', 'light theme not applied')
  for (const link of await page.locator('a[target=_blank]').all())
    expect((await link.getAttribute('rel'))?.includes('noopener'), 'a new-tab link without noopener')
})

await check('every page fits a phone screen without sideways scrolling', async () => {
  const keep = page
  page = await newPage({ viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true })
  try {
    const wide = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    for (const path of ['/', '/audit-trail', '/quy-dinh']) {
      await page.goto(BASE + path)
      await page.locator('h1').first().waitFor()
      const extra = await wide()
      expect(extra <= 1, `${path} is ${extra}px wider than the screen`)
    }
    await read(PENALTY)
    const extra = await wide()
    expect(extra <= 1, `the confirm step is ${extra}px wider than the screen`)
    await confirmTheRest()
    await seeResult()
    const after = await wide()
    expect(after <= 1, `the result is ${after}px wider than the screen`)
  } finally {
    await page.context().close()
    page = keep
  }
})

await check('no page logged a script error', async () => {
  expect(!pageErrors.length, pageErrors.slice(0, 3).join(' | '))
})

await browser.close()
if (failures.length) {
  console.log(`${failures.length} UI check(s) failed`)
  process.exit(1)
}
console.log('ui e2e: ok')
