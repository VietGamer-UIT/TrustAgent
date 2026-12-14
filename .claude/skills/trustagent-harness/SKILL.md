---
name: trustagent-harness
description: Resume a TrustAgent work session and verify it against saved evidence: branch state, verify.py gates, golden eval, CI, and the production smoke test. Use when continuing work on TrustAgent, after a pause, before merging to main, or when recording a verified milestone in docs/HANDOFF.md.
---

# TrustAgent harness

Đọc `AGENTS.md` và `docs/HANDOFF.md`. Trước khi fetch, xem nhánh hiện tại, remote, độ lệch với `origin/main` (`git status -sb`, `git log --oneline origin/main..HEAD`) và working tree. Chỉ fast-forward khi an toàn; giữ nguyên thay đổi chưa commit của Việt.

## Chạy gate có sẵn
1. Từ gốc repo, dùng venv của dự án: `.venv\Scripts\Activate.ps1` (tạo venv theo lệnh trong `AGENTS.md` nếu chưa có).
2. `python scripts/verify.py`. Đọc kết quả từng bước: mọi bước phải PASS, bước SKIPPED phải có lý do in kèm (ví dụ Docker chưa cài).
3. `python scripts/eval_golden.py`. Mỗi bộ (ca vàng, cách viết lạ) in ba số: (a) kết luận trên dữ kiện máy đọc, (b) dữ kiện khớp `gold_facts`, (c) kết luận trên `gold_facts`; bộ cách viết lạ in thêm evidence và kết luận sau khi sửa. Không số nào được thấp hơn ngưỡng ở `EVAL_GATES` trong `scripts/verify.py`, và (c) phải là 1.0; các ca trượt in ở dòng `MISS`.
4. Giao diện: `python scripts/screenshots.py --channel msedge` chụp lại các trạng thái chính ở 1440 px và 375 px vào `docs/screenshots/`; xem từng ảnh trước khi báo xong.
5. Khi cần kiểm hành vi như người dùng: skill `verify-trustagent`.
6. Sau merge: `gh run list --branch main --limit 3` để xem CI trên `main`, rồi `python scripts/smoke_prod.py <URL công khai của API> --commit <sha của main>` (chờ tối đa 3 phút vì Vercel cần thời gian để bản deploy mới chạy). Chưa có service nào được deploy thì ghi NOT RUN, không đoán URL. Không có `TRUSTAGENT_PROD_SMOKE_KEY` trong môi trường thì bước gọi có key là NOT RUN.

Chẩn đoán từ bước fail đầu tiên. Mỗi bug sửa xong có test hồi quy.

## Nghiệm thu và bàn giao
Báo từng gate là PASS, FAIL, BLOCKED hoặc NOT RUN kèm bằng chứng: lệnh, số test, link CI, mã HTTP. Ghi đè `docs/HANDOFF.md` theo khung sẵn có: commit, số test, link CI, kết quả production, việc tiếp theo chạy được ngay, việc chờ Việt, `TODO(legal-review)` (lấy danh sách bằng `git grep -n "TODO(legal-review)"`).
