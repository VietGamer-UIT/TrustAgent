# TrustAgent design

This file is the design spec for the TrustAgent web app. It describes the clickable demo approved on 11 December 2026, revision 19, on desktop and on phone, and the brand identity delivered the same day. When the code and this file disagree, change one of them in the same pull request.

Interface copy is Vietnamese and is quoted here exactly. The rest is English, like the other docs in this repository.

Contents

1. Purpose and limits
2. Principles
3. Tokens
4. Layout and breakpoints
5. Theme
6. Shell and brand
7. Kiểm tra (check)
8. Nhật ký (history)
9. Quy định (rules)
10. Components and states
11. Exports
12. Words
13. Accessibility
14. Public trial: access, limits, privacy
15. Building it in `Frontend/`
16. What code enforces
17. How to verify a change
18. Open items

---

## 1. Purpose and limits

A person describes what their business is doing. TrustAgent reads the description, asks the person to confirm each fact it found, then checks the confirmed facts against 16 rules in 6 areas of Vietnamese law. The result names each rule that is broken and quotes the law word for word.

**Who uses it.** Business owners, accountants, in-house legal staff and students. The target is a public trial for about 1,000 people, with no accounts and no sign-in.

**What a visit looks like.** One situation, one question, a few minutes. The person types or pastes a paragraph, answers three to eight questions, reads the result, maybe downloads it, and leaves.

**What the app must never say.** That a business complies with the law. It can only report what the rules it checked found, on facts the person confirmed. Every result carries the line "Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý."

## 2. Principles

Each principle names the failure it prevents.

1. **A worksheet on paper.** The page is a sheet. Print black is what the machine read, ballpoint blue is what the person answered, yellow highlighter marks the words a fact came from, seal red means a violation. Prevents: a generic dashboard look that says nothing about the subject.
2. **Colour repeats words, never replaces them.** Every status is written out. Prevents: results that colour-blind readers or a black-and-white printout can't read.
3. **The person decides the facts.** No verdict on facts the person has not seen. A machine guess looks different from a confirmed value until the person confirms it. Prevents: a verdict resting on a misreading nobody caught.
4. **Quote, don't paraphrase.** Every violation shows its citation and the original text in “ ”. Prevents: the app putting words in the law's mouth.
5. **Say less.** One heading and one short line per screen. No slogan, no marketing hero, no "how it works" section. The product shows itself by working. Prevents: a page that reads like slides.
6. **No machinery on screen.** No Z3, rule IDs, audit IDs, model names or confidence scores. Prevents: jargon that means nothing to the reader.
7. **Sentence case everywhere.** No all-caps, no tracked-out eyebrow labels, no middle-dot meta strings, no arrows appended to buttons, no monospace labels. Prevents: the template look that the repo's `frontend-design` skill lists as tells.
8. **One memorable moment.** The highlighter sweep in step 2 is the only motion that plays by itself. Everything else answers a click. Prevents: scattered entrance animations.

## 3. Tokens

All tokens are CSS custom properties on `:root`, switched by `data-theme` on `<html>`. Tailwind maps to the variables (15.3). Components never contain a hex value; section 16 makes that a check.

### 3.1 Colour

| Variable | Tailwind | Role | Light | Dark |
|---|---|---|---|---|
| `--paper` | `paper` | Page background | `#F6F7F4` | `#111513` |
| `--sheet` | `sheet` | Cards, panels, fields | `#FFFFFF` | `#181D1A` |
| `--sheet2` | `sheet2` | Quiet nested surface, hover, machine guess | `#FAFBF9` | `#1E2420` |
| `--ink` | `ink` | Main text, primary button | `#1C2420` | `#E7ECE8` |
| `--soft` | `ink-soft` | Secondary text | `#4F5B55` | `#A9B3AD` |
| `--dim` | `ink-dim` | Hints, meta, counters | `#68726D` | `#85908A` |
| `--rule` | `rule` | Hairlines, card borders | `#D9DED9` | `#2A322D` |
| `--rule2` | `rule-strong` | Button and chip borders, quote rule | `#A7B0AB` | `#3F4A43` |
| `--spot` | `spot` | Spots on the mascot's back, solid in both themes | `#F5D547` | `#F5D547` |
| `--field` | `field` | Borders of text fields, selects, the description field | `#868F8A` | `#646F68` |
| `--on` | `on` | Text on the primary button | `#FFFFFF` | `#111513` |
| `--pen` | `pen` | The person's answer, links, focus ring | `#1F4E9C` | `#93B3F2` |
| `--penw` | `pen-wash` | Behind the person's answer | `#E8EEF8` | `rgba(147,179,242,.13)` |
| `--mark` | `marker` | Highlighter fill | `#FDF5C4` | `rgba(245,213,71,.12)` |
| `--mark2` | `marker-strong` | Highlighter stroke | `#F5D547` | `rgba(245,213,71,.38)` |
| `--seal` | `seal` | Violation | `#A1261D` | `#EF8A7E` |
| `--sealw` | `seal-wash` | Behind a violation | `#FBECEA` | `rgba(239,138,126,.10)` |
| `--pass` | `pass` | No violation found | `#2E6A3B` | `#82CF92` |
| `--passw` | `pass-wash` | | `#E9F3EB` | `rgba(130,207,146,.10)` |
| `--warn` | `caution` | Needs more facts, form errors | `#7A5100` | `#E7BA62` |
| `--warnw` | `caution-wash` | | `#FBF1DD` | `rgba(231,186,98,.10)` |
| `--idle` | `idle` | Not applicable, out of scope | `#5A6470` | `#A6B0B8` |
| `--idlew` | `idle-wash` | | `#EEF0F2` | `rgba(166,176,184,.10)` |

Measured contrast (WCAG 2.1), on the lowest-contrast surface each colour sits on:

| Text | Light (on paper) | Dark (on sheet2) |
|---|---|---|
| ink | 14.8 | 13.2 |
| soft | 6.6 | 7.3 |
| dim | 4.6 | 4.8 |
| pen | 7.4 | 7.5 |
| seal, pass, warn, idle | 6.9, 6.0, 6.5, 5.6 | 6.5, 8.5, 8.7, 7.2 |
| status text on its own wash | 5.3 to 6.9 | 6.0 to 7.7 |
| primary button text | 15.9 | 15.4 |

| Boundary (needs 3:1) | Light | Dark |
|---|---|---|
| `field` against sheet, paper | 3.3, 3.1 | 3.3, 3.5 |
| focus ring (`pen`) against paper | 7.4 | 8.7 |

Every text pair passes AA (4.5:1) and every field border passes the 3:1 rule for controls. Two fixes came out of this audit: light `dim` was `#76807B` (3.8) and dark `dim` was `#7F8A84` (4.4 on sheet2); fields used `rule-strong`, which is 2.2 in light and 1.9 in dark.

Rules:

- Red means a violation and nothing else. Form errors use `caution`. Nothing in the app is destructive enough to need a red button.
- No decorative gradients. The step 2 dock fades from transparent to `paper` only so text scrolling under it stays readable.
- Shadows: floating menus only, `0 12px 32px -12px rgba(0,0,0,.28)`. Cards have a border, not a shadow.
- `--spot` is for the mascot only. Highlighting in text keeps `marker` and `marker-strong`, which are lighter in dark mode.
- File badges in the export menu use the formats' own colours (Excel `#1D6F42`, PDF `#B3261E`, text uses `idle`) with white text. They are the only hex values outside the token set.

### 3.2 Type

| Role | Face | Weights and axes |
|---|---|---|
| Interface: headings, labels, buttons, tables | Archivo | 400 to 700; width axis 100 to 112, headings at 108% |
| Documents: the description, law quotes, redacted text | Source Serif 4 | 400, 500; optical size axis |

Both faces cover every Vietnamese diacritic. They replace Be Vietnam Pro and Noto Serif in today's `app/layout.tsx`. Load them with `next/font/google`, subsets `latin` and `vietnamese`, `display: 'swap'`, axes as above.

Scale, in px at the default 16 px root (implement in rem):

| Size | Line height | Used for |
|---|---|---|
| 12 | 1.4 | Area tags in history rows, keyboard hints, stepper numbers |
| 13 | 1.45 | Meta, counters, fine print, stepper labels, result tags |
| 14 | 1.5 | Secondary text, chips, footer links |
| 15 | 1.5 | Buttons, labels, list rows, tabs |
| 16 | 1.55 | Body text |
| 17 | 1.75 | Lede; the description and quotes in serif |
| 22 | 1.2 | Brand name in the top bar, Archivo 600 at normal width (19 under 760 px, 16 under 370 px; 19 in the footer) |
| 28 to 30 | 1.1 | Figures in the live panel and history tiles |
| 32 | 1.15 | Page heading on Nhật ký and Quy định |
| 28 to 38 | 1.1 | Page heading on Kiểm tra, `clamp(28px, 3.6vw, 38px)`; result status, `clamp(28px, 4vw, 38px)` |

- Body text at most 68 characters wide; the lede 52.
- Serif text gets 1.75 line height, sans 1.5 to 1.55.
- All numbers use `font-variant-numeric: tabular-nums`.
- Headings 600 to 700 with `letter-spacing` between `-0.015em` and `-0.02em`. No single word inside a heading is set apart in bold, italic or colour.

### 3.3 Space and shape

- Spacing steps: 4, 6, 8, 10, 12, 14, 16, 20, 22, 24, 28, 32, 40, 48, 72. Cards pad 20 to 24; page sections sit 22 to 32 apart.
- Radius by size, so hierarchy shows: 14 for the description field, 12 for cards and menus, 10 for buttons, fields and tiles, 9 for segmented controls, 8 for small tags and menu rows, 999 for chips, pills and the theme switch.
- Touch targets at least 44 px on the short side. Chips are 36 px tall with 6 to 8 px gaps; segmented buttons are 42 px.

### 3.4 Motion

Durations 150 to 550 ms. Motion answers what the person did, except the sweep.

| Moment | What moves | Timing |
|---|---|---|
| Step 2 opens | Highlighter sweeps across each evidence mark, left to right | 550 ms, marks staggered |
| A question card gets focus | Its evidence mark flashes once | 1.6 s ease-out |
| Live panel while typing | A small dot pulses | 1.6 s loop, only while reading |
| Checking list | Spinner on the current area, then a filled dot | 0.7 s per turn |
| Result appears | The mascot pose rises 10 px and settles from 85% scale | 500 ms, `cubic-bezier(.2,.9,.3,1.2)` |
| Ask panel | Button moves up when the step 2 dock is on screen | 200 ms |
| Content between steps | Fade | 300 ms |
| Folds, export menu | Height and opacity | 200 ms |
| History tiles | Bar under each tile grows to its share | 600 ms |

`prefers-reduced-motion: reduce` removes every animation and transition; evidence marks are drawn at full size.

## 4. Layout and breakpoints

Content is left-aligned. Page width 1180 px max, side padding 24 px (14 px under 600 px).

| Width | What changes |
|---|---|
| over 980 | Two columns on each step of Kiểm tra and on Quy định; history rows show four columns |
| 980 and under | One column everywhere; sticky side panels become static; history rows stack; the rule area list becomes wrapping pills |
| 900 and under | Top bar tightens: tab icons and the "Mã nguồn" label hide, the GitHub link becomes a 44 px icon button |
| 760 and under | Top bar becomes two rows: brand, theme switch and GitHub on top; three tabs share the width below |
| 600 and under | Phone layout: 14 px padding, keyboard hints and the step 2 legend hidden, dock buttons fill the width, stepper connectors 12 px |
| 370 and under | Brand name 16 px with a 32 by 30 mark, theme buttons 32 px wide, bar padding 12 px, so the first row fits at 320 px. Above 370 the 19 px brand with a 36 px mark fits a 375 px phone with about 9 px to spare |

The 900 and 760 steps exist because the one-row bar is about 800 px wide and overflowed on a 768 px tablet.

Check every screen at **1440, 768, 375 and 320 px**, in both themes. 1440 and 375 are what `Frontend/scripts/screenshots.mjs` captures; 768 covers the tablet top bar and 320 the narrowest phones.

Desktop, step 1:

```
+--------------------------------------------------------------------------------+
| [mark] TrustAgent   Kiểm tra  Nhật ký  Quy định          (sys|sun|moon) Mã nguồn|
+--------------------------------------------------------------------------------+
| (1) Mô tả ---- (2) Xác nhận ---- (3) Kết quả                                    |
|                                                                                 |
| Kiểm tra một nghiệp vụ                    +-------------------------------+     |
| Mô tả việc doanh nghiệp đang làm...       | TrustAgent đang đọc           |     |
| +-------------------------------------+   | [area] [area] [area] ...      |     |
| | serif text field                    |   | 3 quy định   2 thông tin che  |     |
| |                    0/2000  [Kiểm tra]|  | Từ khóa bắt được: [..] [..]   |     |
| +-------------------------------------+   | > Xem bản sẽ được lưu         |     |
| Thử: [chip] [chip] [chip] [chip]          +-------------------------------+     |
| [promise] [promise] [promise]                                                   |
+--------------------------------------------------------------------------------+
```

Phone, step 1, 375 px:

```
+-----------------------------------+
| [mark] TrustAgent    (s|l|d) [gh] |
|  Kiểm tra  |  Nhật ký  | Quy định |
+-----------------------------------+
| (1) Mô tả - (2) Xác nhận - (3) .. |
| Kiểm tra một nghiệp vụ            |
| Mô tả việc doanh nghiệp...        |
| +-------------------------------+ |
| | serif text field              | |
| |             0/2000  [Kiểm tra]| |
| +-------------------------------+ |
| Thử: [chip] [chip] [chip] [chip]  |
| [promise]                         |
| [promise]                         |
| [promise]                         |
| +-------------------------------+ |
| | TrustAgent đang đọc           | |
| +-------------------------------+ |
+-----------------------------------+
```

## 5. Theme

- Three choices in the top bar, a `radiogroup` of icon buttons named "Theo hệ thống", "Sáng" and "Tối" for screen readers (icons: monitor, sun, moon). Arrow keys move between them.
- Saved in `localStorage` as `ta-theme`. Default is the system setting, followed live when the person changes it there.
- An inline script in `<head>` sets `data-theme` before first paint, so the wrong theme never flashes. In Next.js it goes in `app/layout.tsx`, with `suppressHydrationWarning` on `<html>`. The repo sends no Content-Security-Policy today; if one is added, the script needs a nonce or hash.
- `color-scheme` is set per theme so native controls and scrollbars match.
- Exports and print always use the light palette.

## 6. Shell and brand

### 6.1 Top bar

- Left: the mascot mark (6.3) at 40 by 37 px (36 by 33 under 760 px, 32 by 30 under 370 px) with a 12 px gap, and "TrustAgent" as live text in Archivo 600, linking to the check page. Live text, not the outlined wordmark, so it follows the theme and screen readers read it.
- Tabs **Kiểm tra**, **Nhật ký**, **Quy định**, each with a small line icon above 900 px. The current tab has `aria-current="page"` and a 2 px ink underline.
- Right: the theme switch, then "Mã nguồn" linking to the repository (`https://github.com/VietGamer-UIT/TrustAgent`).
- Sticky, `paper` at 88% opacity with a blur behind. Kept low so it takes little of the screen: 60 px tall on desktop; under 760 px two rows of 52 px (brand, theme, GitHub) and 44 px (tabs). Sticky side panels sit 92 px from the top, 32 px under the bar.
- First focusable element: the skip link "Chuyển tới nội dung chính".

### 6.2 Footer

Compact, so it closes the page without a block of empty space. One left-aligned column, in this order, at every width:

1. The mark (34 by 32 px) and "TrustAgent" (19 px).
2. 13 px, right under the name: "Đối chiếu mô tả nghiệp vụ với các quy định pháp luật Việt Nam, trích dẫn nguyên văn điều luật." The repository link is not repeated here; "Mã nguồn" in the top bar is the one link to it.
3. The label "Liên hệ tác giả" and the contact links in one horizontal row (they wrap only when the screen is too narrow), in this order: Portfolio (`https://viet-gamer.vercel.app`), LinkedIn (`https://www.linkedin.com/in/vietgamervg`), GitHub (`https://github.com/VietGamer-UIT`), Facebook (`https://www.facebook.com/VietGamerVG`), email (`mailto:skyvdygaming@gmail.com`). Each link has its icon and a 36 px tall hit area.
4. Under a hairline, 13 px: "© 2026–<current year> Đoàn Hoàng Việt (Việt Gamer)" on the left margin and "Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý." on the right margin (`justify-content:space-between`). When they wrap onto two lines they sit 8 px apart, both on the left.

- Padding 18 px above, 16 px below, 6 px between rows.
- The Hỏi TrustAgent button sits over the bottom right when the page is scrolled to the end, so the right margin stops short of it. Rows 2 and 3 keep 220 px clear. Row 4 keeps `clamp(0px, calc(196px - (100vw - 1180px) / 2), 196px)` clear: the full 196 px up to 1180 px wide, then less as the page margin grows, and none from about 1570 px, where the button sits outside the content. On phones every row keeps 72 px clear for the round button.
- The repository has no licence file, so nothing calls the project "mã nguồn mở".

### 6.3 Brand

The mascot is the toad from the folk tale "Cóc kiện trời": small, but it takes its case all the way to heaven and wins. The brand source is the "Bộ nhận diện TrustAgent" page and its files in the project folder (`trustagent/brand/`).

The toad's body is always a sheet of paper with yellow highlighter spots; only the document in its hands changes with the result. Each pose maps to one state:

| Pose | File | Where it appears |
|---|---|---|
| Mặc định | `coc-0.svg` | Mark in the top bar and footer (head and body, from the logo), "Chưa hỗ trợ" result |
| Đang đọc | `coc-1.svg` | The checking list (7.2), 48 px tall, centred on the heading |
| Có vi phạm | `coc-2.svg` | "Có vi phạm" result (7.3). The only pose with red |
| Cần thêm thông tin | `coc-3.svg` | "Chưa đủ thông tin" and "Chưa ai xác nhận" results |
| Không thấy vi phạm | `coc-4.svg` | "Không thấy vi phạm" result |

In the app the drawings are inline SVG components whose colours are tokens, so one drawing serves both themes:

| Brand file colour | Token |
|---|---|
| `#1C2420` strokes and features | `ink` |
| `#FFFFFF` body, eyes, document | `sheet` |
| `#F5D547` spots and highlight | `spot` |
| `#A1261D`, `#7A5100`, `#2E6A3B` marks on the document | `seal`, `caution`, `pass` |

This matches the brand's own dark files (body `#181D1A`, strokes `#E7ECE8`). Strip the `<metadata>` block from the source files when converting; it is a content credential, not part of the drawing.

The logo mark and every pose are cropped from the 120 by 120 drawing with `viewBox="18 34 84 78"`, the box that holds the whole toad in all five poses (the frowning brows of coc-2 reach highest, the feet lowest), so the toad fills its box and centres on text. Sizes in this file are the height of that cropped box; 48 px of crop equals 74 px of the original canvas, above the 64 px minimum for the full mascot. That crop belongs on the mark's own `<svg>` or `<symbol>` only. An `<svg>` that draws the mark through `<use>` gets `viewBox="0 0 84 78"`; giving it the crop a second time shifts the drawing up and left and cuts off the head (the bug in demo revision 12). Centre the mark on the brand name with `align-items:center`. In the 60 px top bar a 37 px mark leaves about 11 px above and below, a little more than the brand's clear space of one eye diameter (about 10 px at that size).

Rules from the brand page:

- Clear space around any logo equal to the diameter of the toad's eye.
- Minimum sizes: horizontal logo 120 px wide (30 mm in print), stacked logo 80 px, full mascot 64 px, head icon 16 px. Under 64 px use the head icon.
- Never stretch the toad, recolour its body, add shadows, glows or gradients, or use red outside the violation pose.
- The outlined wordmark files (`trustagent-logo*.svg`) are for the README, slides, email signatures and print. The mono file is for black-and-white print.

Favicon and previews:

- `favicon.svg` is the head redrawn for small sizes, on a square `viewBox="7 9 66 66"` so the head fills the browser tab icon with a hair of margin. `icon-32.png`, `icon-180.png` (home screen) and `icon-512.png` are square too, with the head centred. A favicon that is not square is shrunk to fit the tab and looks small next to the tab title.
- `github-preview.png` (1280 by 640) goes in the repository's social preview setting; `linkedin-preview.png` (1200 by 627) is the Open Graph image for the site.
- In Next.js use the metadata file conventions (`app/icon.svg`, `app/apple-icon.png`, `app/opengraph-image.png`). Check the Next.js 16 docs for the current names before adding them.

## 7. Kiểm tra (`/`)

Three steps. The stepper (**1 Mô tả**, **2 Xác nhận**, **3 Kết quả**) is numbered because it is a real sequence. Steps already passed can be clicked to go back. The step lives in the URL, so the browser's back button moves between steps.

### 7.1 Step 1, Mô tả

- h1 "Kiểm tra một nghiệp vụ".
- Lede "Mô tả việc doanh nghiệp đang làm. TrustAgent đối chiếu với 16 quy định trong 6 lĩnh vực và chỉ ra điều khoản bị vi phạm." The two numbers come from the rules endpoint (15.5), not typed in.
- The description field: serif 17 px, at most 2,000 characters, at least 168 px tall, resizable, placeholder "Mô tả việc doanh nghiệp đang làm: làm gì, với dữ liệu hay khoản tiền nào, đã có biện pháp gì." A counter under it turns `caution` past 1,800. Ctrl+Enter (Cmd+Enter on macOS) submits. The draft is kept in `localStorage` as `ta-draft`.
- Primary button **Kiểm tra**, with a "Ctrl Enter" hint above 600 px. It calls `POST /api/v1/facts/extract`.
- "Thử:" and one chip per sample, which fills the field.
- Three short promises:
  - "Thông tin cá nhân được che trước khi lưu"
  - "Bạn xác nhận từng dữ kiện trước khi có kết luận"
  - "Mỗi kết luận kèm trích dẫn nguyên văn điều luật"
- Live panel "TrustAgent đang đọc", updated 250 ms after typing stops, in the browser, with no request:
  - the six areas as chips; an area turns pen blue when its keywords appear;
  - two figures: rules that will be checked, and pieces of personal information that will be hidden;
  - "Từ khóa bắt được": the matched keywords;
  - a fold "Xem bản sẽ được lưu" with the redacted preview.

The panel is a preview. The server's extraction decides, and step 2 shows what the server found. The keyword lists come from the backend (15.5), so the two cannot drift.

### 7.2 Step 2, Xác nhận

Desktop: the description on the left (sticky), questions on the right. Phone: description first.

- Left card "Mô tả của bạn", line "Phần tô vàng là chỗ máy dựa vào", the description in serif with a highlighter mark over each evidence span (`facts[].spans`). Focusing a question flashes its marks; clicking a mark scrolls to its question.
- Right: h2 "Kiểm lại những gì máy đọc được", a line naming the areas found, and a legend **Máy đoán**, **Bạn giữ**, **Bạn sửa** (hidden under 600 px, since each card says its state in words).
- One question card per fact where `needs_answer` is true, grouped by area. Facts with `used_by_rules: false` are not shown.
- Yes/no facts: segmented **Có / Không / Chưa rõ** (`radiogroup` named by the question). Number facts: a field with its unit, plus **Đúng** and **Chưa rõ**. Numbers are typed as they are shown: a dot groups thousands, a comma marks decimals (`parseAmount` in `lib/labels.ts`).
- Card states:

| State | Looks | Words |
|---|---|---|
| Machine guess | Dashed ink outline on the chosen answer, `sheet2` | the question |
| Kept | Solid ink | the value |
| Changed by the person | Pen blue on `pen-wash` | "Máy đọc ~~old value~~ Bạn đã sửa" |
| Open | Plain card | the question only |

- A meter above the cards fills as answers are confirmed. "Chưa rõ" counts as an answer.
- The dock sits at the bottom of the viewport while scrolling and never covers the last card. It says "Còn N dòng cần xác nhận" with **Xem kết quả** disabled, then "Đủ để xem kết quả" with it enabled. **Sửa mô tả** returns to step 1 with the text kept.
- A number that can't be read keeps its card open and says why under the field, in `caution`.
- On submit, a checking list with the "Đang đọc" pose shows each rule with a spinner, then its result mark, while `POST /api/v1/facts/verify` runs.

### 7.3 Step 3, Kết quả

- Status block at the top, tinted by status: the pose for the status (6.3), the status word as h1, and one line under it with the count (12.1). The pose is decorative (`aria-hidden`); the words carry the result.
- The pose sits on the gap between the two lines. The text is a two-row grid with equal rows (`grid-template-rows:1fr 1fr`, 6 px gap): the h1 sits at the bottom of the first row and the count at the top of the second, so the middle of the grid is the gap between them, and the pose is centred on that middle with `align-items:center`. Its height is twice the h1 size plus 8 px (84 px at 38 px, 64 px at 28 px on a phone), so it spans from the top of the status word to just under the count. On phones the block stays in one row with a 14 px gap; it no longer stacks.
- "Chỗ vi phạm": one block per violation. Key figures in the message are highlighted (amounts, time limits, percentages, legal terms). The law is open by default: the citation, then the original text in “ ”, in serif.
- "Cần bạn trả lời": the open questions (`missing_facts`) and **Trả lời câu hỏi**, which returns to those cards.
- "Dữ kiện bạn đã sửa": each changed fact, machine value struck through, confirmed value in pen blue.
- Three folds, closed by default:
  - "Các quy định đã đối chiếu (N)": rule title left, result tag right (10.2);
  - "Dữ kiện kết quả dựa vào (N)": label and value;
  - "Mô tả đã che thông tin cá nhân": the redacted text.
- Side panel (under the result on phones): area and time; **Kiểm tra việc khác** (primary), **Sửa dữ kiện**, **Sao chép kết quả**, **Tải file PDF**, **Tải file văn bản**; the fine print.
- No audit ID on screen. It stays in the data for history and support.

## 8. Nhật ký (`/audit-trail`)

- h1 "Nhật ký kiểm tra", with the line "Nhật ký lưu trên trình duyệt này."
- Four tiles that are also filters (`aria-pressed`): **Tất cả**, **Có vi phạm**, **Chưa đủ thông tin**, **Không thấy vi phạm**, each with a count and a bar showing its share.
- A search box ("/" focuses it) over the redacted description and rule titles, and an area select.
- Rows: area tag, status, the first line of the redacted description, time. Under 980 px the description takes its own line. A row expands in place to show its violations with highlighted keywords.
- "Xuất file" menu: **Excel**, **PDF**, **Văn bản thuần**, each with a file badge and a line on what it is for. It exports the rows that match the filters. Arrow keys move, Enter picks, Esc closes and returns focus to the button.
- Filters live in the URL.
- Empty: "Chưa có lần kiểm tra nào." with **Kiểm tra một nghiệp vụ**. Nothing matches: "Không có lần kiểm tra nào khớp bộ lọc." with **Xóa bộ lọc**.

Where the rows come from: 14.4.

## 9. Quy định (`/quy-dinh`)

- h1 "Quy định đang kiểm".
- Area list: sticky on desktop, wrapping pills under 980 px. Never a horizontal scrollbar.
- A search box ("/" focuses it) over title, citation and quote.
- One card per rule: title, citation, the original text in “ ” with highlighted keywords, a threshold badge when the rule has one ("Tối đa 8%", "Tối đa 72 giờ", "Tối đa 60 ngày", "Tối đa 10 ngày"), and **Thử với một ví dụ**, which opens step 1 with a sample for that rule.
- Data: `GET /api/v1/rules` (15.5).

## 10. Components and states

### 10.1 Buttons and fields

| Kind | Look | Use |
|---|---|---|
| Primary | Ink fill, `on` text | One per screen: Kiểm tra, Xem kết quả, Kiểm tra việc khác |
| Secondary | `sheet` fill, `rule-strong` border | Everything else |
| Chip | Pill, 36 px | Samples, filters inside a panel |
| Field | `sheet` fill, `field` border | Text, number, search, select |

- Hover darkens the border to ink; pressed moves 1 px down; disabled is 45% opacity.
- Focus: 3 px `pen` outline with 2 px offset on every focusable element. The description field shows a `pen` border with a 4 px `pen-wash` ring instead.
- Labels start with a verb and say what happens.

### 10.2 Result tags

In "Các quy định đã đối chiếu": a pill with a 14 px line icon and the word, coloured text on its wash.

| Outcome | Word | Icon | Colours |
|---|---|---|---|
| Violated | Vi phạm | ✕ | `seal` on `seal-wash` |
| Satisfied | Đáp ứng | ✓ | `pass` on `pass-wash` |
| Undetermined | Thiếu thông tin | ? | `caution` on `caution-wash` |
| Not applicable | Không áp dụng | – | `idle` on `idle-wash` |

Icons are inline SVG strokes, not font glyphs. Revision 7 used filled circles that a wider selector (`.fold li span { flex: 1 }`) stretched into ovals. Give the title and the tag their own classes; the repo's `frontend-design` skill warns about exactly this kind of specificity clash.

### 10.3 Highlights

- Evidence (step 2): `mark.ev`, highlighter fill with the sweep.
- Keywords (results, history, rules): highlighter fill on the lower half, semibold ink. Amounts, time limits, percentages and terms such as "dữ liệu cá nhân nhạy cảm".
- Highlighted words stay real text, so screen readers and copy keep them.

### 10.4 Feedback

- Toast at the bottom centre for copy and downloads ("Đã sao chép kết quả", "Đã tải file PDF"), 2.4 s, in an `aria-live="polite"` region.
- Loading shows inside the button that started it; the button keeps its width.
- Errors sit next to what failed, in words that say what to do (12.3).

### 10.5 Hỏi TrustAgent

A question box for the rules, opened from a button in the bottom right corner on every page.

**What it answers.** Questions about the rules TrustAgent checks ("Lộ dữ liệu thì phải báo trong bao lâu?") and about the result on screen ("Vì sao kết quả có vi phạm?"). Every answer about a rule names the rule, its citation and the original text in “ ”. Anything else gets one line saying what it can answer, listing the areas. It never says a business complies, and the panel carries the reference-only line.

**How the first version answers.** By retrieval, not generation: it matches the question to rules by their area keywords and title words, and returns the best rule with its quote. Questions about the result read the result already on screen. This is what the demo does, it costs nothing to run, and it cannot invent law. A language model can come later to phrase answers, but only over retrieved quotes, with the quote always shown.

**Button.**

- Fixed, 24 px from the right and bottom (16 px on phones), above everything except the toast and the skip link.
- `sheet` fill, `rule-strong` border, the menu shadow, the mascot mark and "Hỏi TrustAgent". Under 600 px it is a 56 px circle with the mark only; the name stays for screen readers.
- `aria-haspopup="dialog"`, `aria-expanded`, `aria-controls` the panel.
- On step 2 it moves up by the dock's height plus 8 px, so it never covers **Xem kết quả**. The question list has 64 px of space at its end so the last card can scroll clear of the button.
- On phones the toast sits 88 px from the bottom, above the button.

**Panel.**

- Desktop: 380 px wide, up to 560 px tall, anchored above the button, card radius, menu shadow. Phone: full screen, and the button hides while it is open.
- `role="dialog"` named by its heading, not modal: the page stays usable beside it on desktop.
- Header: the mark, "Hỏi TrustAgent", the line "Về N quy định đang kiểm và kết quả bạn vừa xem", and a 44 px **Đóng** button. Esc closes it; focus goes to the field on open and back to the button on close.
- Messages in an `aria-live="polite"` list. The person's questions in pen blue on `pen-wash`, right-aligned, because the person's words are always ballpoint blue. Answers on `sheet2` with a `rule` border: rule title in 600, citation in `dim`, the quote in serif with keywords highlighted.
- While an answer is coming: "Đang tìm trong các quy định…" in `dim`.
- Up to three suggestion chips above the field. When a result is on screen the first one is about it ("Vì sao kết quả có vi phạm?" or "Còn thiếu thông tin gì?"). The chips go away once the first question is sent, by chip or by typing, so the conversation gets the panel's full height. They come back only in a new panel with no questions yet.
- Field labelled "Câu hỏi của bạn", placeholder "Hỏi về một quy định", 300 characters max, and **Gửi** (primary).
- Fine print under the field: "Kết quả chỉ mang tính tham khảo, không thay cho tư vấn pháp lý."
- Questions are not saved and are not sent to the history.

## 11. Exports

| Format | From | Content |
|---|---|---|
| Excel (.xlsx) | Nhật ký | Title, a subtitle with filters and time, header on row 4 frozen, autofilter, status cells coloured as in the app, zebra rows, set column widths, landscape A4 for printing |
| PDF | Nhật ký, Kết quả | A4 portrait, light palette, serif for quotes, "Trang 1/2" page numbers, the fine print on every page |
| Văn bản thuần (.txt) | Nhật ký, Kết quả | UTF-8 with BOM so Windows Notepad shows diacritics |

- File names: `nhat-ky-trustagent-2026-12-11.xlsx`, `ket-qua-trustagent-2026-12-11.pdf`, same pattern for .txt.
- "Sao chép kết quả" copies the same text as the .txt file.
- No CSV.
- Built without libraries today: `lib/export/xlsx.ts` writes the workbook itself (styles, frozen header, autofilter), and `lib/export/pdf.ts` draws each A4 page on a canvas with the page's own fonts. Every line is also written over the picture as invisible text (a glyph-less font with a ToUnicode map, as in a scanned PDF with OCR), so the text can be selected, searched and copied; `scripts/check-pdf.mjs` reads it back with pdftotext.
- Exports run in the browser, so they cost no server time.

## 12. Words

### 12.1 Statuses

| Status | Label | Line under it on the result |
|---|---|---|
| `violation` | Có vi phạm | "{n} trong {m} quy định bị vi phạm" |
| `needs_review` | Chưa đủ thông tin | "Trả lời {k} câu hỏi để có kết luận" |
| `compliant` | Không thấy vi phạm | "Đáp ứng {m} quy định đã đối chiếu" |
| `needs_confirmation` | Chưa ai xác nhận | Only old history rows from the one-step endpoint |
| `out_of_scope` | Chưa hỗ trợ | "Mô tả không thuộc lĩnh vực nào TrustAgent kiểm tra." |

Change `STATUS_LABELS` in `lib/labels.ts` to these labels. `STATUS_MEANING` is shown in history rows and exports, and `scripts/check-labels.mjs` checks it: the compliant meaning must say the facts were confirmed ("đã xác nhận"); for `needs_confirmation`, label and meaning together must say "chưa được xác nhận", the meaning must say "chưa phải kết luận tuân thủ", and the label must not contain "tuân thủ".

Today "chưa được xác nhận" comes from the old label. With the short label "Chưa ai xác nhận" it has to move into the meaning, so change that one sentence and keep the check as it is:

`needs_confirmation: 'Kiểm tra một bước, dữ kiện chưa được xác nhận, nên đây chưa phải kết luận tuân thủ.'`

The other meanings stay as they are.

"Không thấy vi phạm" replaces "Tuân thủ các quy tắc đã kiểm tra" because the app can only report what it checked.

### 12.2 Values and areas

- Values go through `formatValue`: `null` is "Chưa rõ", `false` is "Không", numbers use dot thousands and comma decimals, and the unit comes from the label ("500.000.000 đồng").
- Areas need two strings: a short name for chips and tags ("Bảo vệ dữ liệu cá nhân") and the source document for the rules page ("NĐ 356/2025"). `SCENARIO_LABELS` joins them in one string today; split it (15.5).

### 12.3 Copy rules

- Sentence case. Buttons start with a verb. An action keeps its name through the flow.
- Errors say what happened and what to do, without apologising:
  - Network: "Không kết nối được máy chủ. Thử lại sau ít phút."
  - Extraction expired: "Phiên xác nhận đã hết hạn. Đọc lại mô tả để tiếp tục." with **Đọc lại mô tả**. The answers stay in memory and are reapplied.
  - Too many requests: "Bạn đã kiểm tra nhiều lần liền. Thử lại sau 1 phút."
  - Too long: "Mô tả dài quá 2.000 ký tự. Rút gọn rồi kiểm tra lại."
- Personal information shows as the tokens the backend writes, `[EMAIL]`, `[ACCOUNT]`, `[ID]`, `[PHONE]`, `[NAME]`, as small grey tags.
- Never say a business "tuân thủ pháp luật"; never promise a result.

## 13. Accessibility

Target: WCAG 2.1 AA.

- Contrast as measured in 3.1.
- Every action works from the keyboard. Tab order follows reading order. Esc closes menus and returns focus.
- Landmarks: `header`, `nav`, `main` (skip link target), `footer`.
- Stepper: an ordered list; the current step has `aria-current="step"`.
- After a step changes, focus moves to that step's heading (`tabindex="-1"`).
- Each question's controls are a `radiogroup` named by the question. Number fields have a label and an `aria-describedby` error.
- The dock's count is in an `aria-live="polite"` region.
- Status is given in words and colour; tags and highlights are text.
- Touch targets: 3.3. Reduced motion: 3.4.
- At 200% zoom and with text spacing overrides, nothing is cut off.

## 14. Public trial: access, limits, privacy

The trial is open to anyone, without accounts. The code assumes a private pilot today, so three things change for the trial deployment.

### 14.1 No sign-in

`Frontend/proxy.ts` puts every page behind HTTP basic auth. `PUBLIC_TRIAL=true` turns it off for the trial deployment; without it a production start still refuses to serve until basic auth is set.

### 14.2 Limits per person

The backend rate-limits per tenant, and the UI calls it with one tenant key, so all trial users would share one limit. The Next.js API route limits each client address to 20 writes a minute on the two POST routes (`lib/proxy-rules.ts`, `UI_WRITES_PER_MINUTE`; a check is two writes) and answers 429 with the message in 12.3 and `Retry-After: 60`. The address is the last `X-Forwarded-For` entry, the one the hosting proxy adds. The body cap (32,000 bytes) and the same-origin check stay.

### 14.3 Questions to Hỏi TrustAgent

Hỏi TrustAgent runs in the browser over `GET /api/v1/rules` (`lib/ask.ts`), so questions never leave the browser, need no limit and are never stored. A server ask endpoint, if one is added later, gets the per-address limit and the redaction rules.

### 14.4 Each browser sees only its own history

With one tenant key, `GET /api/v1/forensics/audit` would show everyone's checks to everyone. For the trial:

- The proxy forwards the list route only with `ids` (1 to 100 UUIDs, plus `limit`); a list without ids, or with any other parameter, is 404. `forensics/audit/{uuid}` stays.
- After each verify, keep the returned `audit_id` in `localStorage` as `ta-history` (newest 200).
- Nhật ký loads those records by ID, 100 a request. Audit IDs are random UUIDs, so they can't be guessed.
- Clearing the browser clears the list. The records stay on the server, already redacted.

## 15. Building it in `Frontend/`

Next.js 16, React 18, Tailwind 3. Read `Frontend/AGENTS.md` first: this Next.js version differs from older documentation.

Keep this file at the repository root as `DESIGN.md`, next to the brand files under `Frontend/public/brand/`, and add one line to `Frontend/AGENTS.md`: read `DESIGN.md` before changing anything a user sees. Coding agents and people then start from the same spec.

### 15.1 Where each part goes

| Part | File |
|---|---|
| Fonts, theme script, `data-theme` | `app/layout.tsx` |
| Token variables for both themes | `app/globals.css` |
| Top bar, footer | `components/layout/AppShell.tsx`, new `ThemeSwitch.tsx`, `SiteFooter.tsx` |
| Mascot and mark | new `components/brand/Mascot.tsx` (one component, a `pose` prop for the five poses), `BrandMark.tsx` |
| Favicon, previews | `app/icon.svg`, `app/apple-icon.png`, `app/opengraph-image.png` |
| Hỏi TrustAgent | new `components/ask/AskButton.tsx`, `AskPanel.tsx`, `lib/ask.ts` |
| Step state | `app/page.tsx`, a reducer over `describe`, `confirm`, `checking`, `result` |
| Step 1 | new `components/check/DescribeStep.tsx`, `ReadingPanel.tsx` |
| Step 2 | `components/check/DocumentView.tsx` (evidence marks), `FactTable.tsx` reworked into question cards, new `ConfirmDock.tsx` |
| Checking list | new `components/check/CheckingList.tsx` |
| Step 3 | `components/check/VerdictView.tsx`, new `ResultTag.tsx` |
| Nhật ký | `app/audit-trail/page.tsx`, new `components/history/*`, `lib/history.ts` (`ta-history`) |
| Quy định | new `app/quy-dinh/page.tsx`, `components/rules/*` |
| Highlighting, redaction preview | new `lib/highlight.ts`, `lib/redact-preview.ts` |
| Exports | new `lib/export/xlsx.ts`, `pdf.ts`, `txt.ts` |
| Words | `lib/labels.ts` |

### 15.2 State

Model the check flow as one reducer with a discriminated union per step, so a result can't exist without confirmed facts and the dock's count is derived, not stored. Answers are keyed by `scenario` and fact name, the shape `verifyFacts` already sends.

### 15.3 Tailwind

```js
colors: {
  paper: 'var(--paper)', sheet: 'var(--sheet)', sheet2: 'var(--sheet2)', on: 'var(--on)',
  field: 'var(--field)', spot: 'var(--spot)',
  ink: { DEFAULT: 'var(--ink)', soft: 'var(--soft)', dim: 'var(--dim)' },
  rule: { DEFAULT: 'var(--rule)', strong: 'var(--rule2)' },
  pen: { DEFAULT: 'var(--pen)', wash: 'var(--penw)' },
  marker: { DEFAULT: 'var(--mark)', strong: 'var(--mark2)' },
  seal: { DEFAULT: 'var(--seal)', wash: 'var(--sealw)' },
  pass: { DEFAULT: 'var(--pass)', wash: 'var(--passw)' },
  caution: { DEFAULT: 'var(--warn)', wash: 'var(--warnw)' },
  idle: { DEFAULT: 'var(--idle)', wash: 'var(--idlew)' },
}
```

Existing class names (`marker`, `caution`, `rule-strong`) keep working.

### 15.4 Data each screen reads

| Screen | Call | Fields |
|---|---|---|
| Step 2 | `POST /api/v1/facts/extract` | redacted text; `facts[]`: `value`, `status`, `spans`, `used_by_rules`, `needs_answer` |
| Step 3 | `POST /api/v1/facts/verify` | `audit_id`, `status`, `violations[]` (`title`, `detail`, `legal_reference`, `quote`), `missing_facts[]`, `changed_facts[]` |
| Nhật ký | `GET /api/v1/forensics/audit/{id}` | status, area, time, redacted description, violations |
| Quy định, lede, live panel | `GET /api/v1/rules` (new) | per rule: area, title, citation, quote, threshold; per area: short name, document, keywords |
| Hỏi TrustAgent | `POST /api/v1/ask` (new), or in the browser from `GET /api/v1/rules` for the retrieval-only version | answer text, matched rules with title, citation, quote |

The extraction is kept for `EXTRACTION_TTL_MINUTES`. When verify says it expired, show the message in 12.3 and keep the answers.

### 15.5 One source for rules and keywords

The rules page, the lede's counts and the live panel describe what the backend already defines: rules in `Backend/forensics/rules/catalog.py` (citation, quote, named threshold constants) and area keywords as constants in `Backend/forensics/semantic/parser.py`. `GET /api/v1/rules` reads them directly, and the frontend keeps no copy. Adding a rule with the repo's `add-legal-rule` checklist then updates the UI with no frontend change. A backend test checks that the endpoint lists every `Check` in `RULES`.

Area labels live in two places today, `Backend/forensics/report.py` and `Frontend/lib/labels.ts`, which `add-legal-rule` step 5 asks to keep in sync by hand. Once the endpoint exists, the frontend reads labels from it and the copy in `labels.ts` goes.

## 16. What code enforces

A rule that a check can catch belongs in a check, not only in this file.

| Rule | Check |
|---|---|
| Status words and value formats | `scripts/check-labels.mjs` (exists; update for the new labels as in 12.1) |
| No hex colours in components | New lint script: hex only in `globals.css`, `tailwind.config.js` and the export badge constants |
| No all-caps styling | Same script: no `uppercase` class and no `text-transform: uppercase` |
| Contrast of token pairs | New test: computes every pair in 3.1 for both themes; text under 4.5 or field borders under 3 fail |
| Every rule listed | Backend test of `GET /api/v1/rules` against `RULES` |
| History list not exposed | Test that the proxy answers 404 for `GET /api/v1/forensics/audit` |
| Mascot uses tokens | The hex lint covers `components/brand/*`: no hex values in the drawings |
| Ask answers cite the law | Unit test of `lib/ask.ts`: every answer about a rule includes its citation and quote; an off-topic question gets the fallback line |
| User flows | `scripts/ui-e2e.mjs` and `scripts/screenshots.mjs`, updated for the new names. Both look for the button "Đọc dữ kiện" and the heading "Rà dữ kiện máy đã đọc" today; the new names are **Kiểm tra** and "Kiểm lại những gì máy đọc được" |

`verify.py` already runs `check-labels.mjs` and `check-backend-url.mjs` as "frontend unit checks"; add the new scripts to that list so CI runs them.

What stays judgment, and lives here: the look, the tone of the copy, and what to leave out.

## 17. How to verify a change

The repo's `trustagent-harness` and `verify-trustagent` skills define the gates. For a UI change:

1. `python scripts/verify.py --frontend-only`: build, bundle secret scan, unit checks (including the new ones), UI end-to-end test.
2. `scripts/screenshots.mjs` at 1440 and 375 px, plus 768 and 320 px, in light and dark. Look at every picture before calling the change done.
3. `python .claude/skills/verify-trustagent/control.py launch --frontend`, then drive the real flow over HTTP and save the evidence. Use invented names and numbers only.
4. Keyboard pass: the whole check flow, the export menu and Hỏi TrustAgent without a mouse.
5. Reduced-motion pass.

Report each gate as PASS, FAIL, BLOCKED or NOT RUN, with its evidence.

## 18. Open items

Done in the first build: `GET /api/v1/rules`, short area names, the trial switches (`PUBLIC_TRIAL`, per-address limit, ids-only log), brand files and favicon, Hỏi TrustAgent in the browser, Archivo and Source Serif 4, the new labels, and selectable PDF text.

| Item | Owner | Needed for |
|---|---|---|
| Social preview image set in the GitHub repository settings | Việt | GitHub |
| `app/opengraph-image.png`, once pages are public (crawlers cannot pass basic auth) | Frontend | Sharing |

Hosting: the frontend and the API run as two projects on Vercel's free plan, with the audit log in a free Neon Postgres database. The steps are in `docs/DEPLOY.md`.
