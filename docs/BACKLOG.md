# Product Backlog & Acceptance Criteria — Safe AI Coding Assistant Pipeline

## 1. Mục tiêu sản phẩm
Xây dựng hệ thống trợ lý lập trình AI an toàn (CLI 1 lệnh + Web UI) hỗ trợ 3 tác vụ `debug`, `review`, `generate`, tích hợp pipeline 8 bước kiểm soát bảo mật, ép JSON có cấu trúc, kiểm thử nghiệp vụ Discount bằng Test Oracle, so sánh 2 model Groq Cloud (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`) và ghi nhật ký Audit + AI Attribution cho 100% lượt chạy.

## 2. User Stories (Steps 0–8)
- **US-01 (Input Guard):** Là Developer, tôi muốn hệ thống kiểm tra tính hợp lệ của tác vụ (`debug`/`review`/`generate`), input rỗng và giới hạn token trước khi xử lý, để tránh lỗi và lãng phí chi phí token.
- **US-02 (Classify & Redact):** Là Security Engineer, tôi muốn hệ thống tự động phân loại input (`SAFE` / `REDACTED` / `BLOCKED`), ẩn danh PII/IP/URL nội bộ thành `<PLACEHOLDER>` và dừng ngay pipeline khi gặp secrets/credentials, để không rò rỉ dữ liệu nhạy cảm lên LLM.
- **US-03 (Prompt Builder & Library):** Là Engineer, tôi muốn tái sử dụng ≥ 3 prompt template có phiên bản theo chuẩn Role/Context/Task + XML delimiters (kèm đối chiếu Before/After), để đầu ra nhất quán.
- **US-04 (Model Runner):** Là Tech Lead, tôi muốn chạy benchmark song song ≥ 2 model (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`) qua `.env` và có chế độ `--mock` cho test tự động, để so sánh chất lượng mà không lộ API key.
- **US-05 (Structured Output Validator):** Là Backend Engineer, tôi muốn kiểm tra JSON theo schema (bắt đủ 4 lỗi `syntax`, `missing_field`, `enum`, `length`) và retry giới hạn tối đa 2 lần trước khi `REJECT`, để code backend parse an toàn.
- **US-06 (QA/QC Gate & Discount Oracle):** Là QA Engineer, tôi muốn mọi code Discount do AI sinh/sửa được chạy tự động qua bộ test mốc biên (`âm`, `0`, `999.999`, `1tr`, `5tr`, `10tr`, 4 ngày lễ, `cap 18%`, `round down`), phân loại `Syntax`/`Logic` và ra quyết định `ACCEPT`/`FIX`/`REJECT`.
- **US-07 (Audit & AI Attribution):** Là Reviewer/Mentor, tôi muốn 100% lượt chạy đều được lưu log truy vết và AI Attribution (4 thành phần), đồng thời mọi báo cáo trong `reports/` do pipeline tự sinh.
- **US-08 (CLI & Web UI):** Là Người dùng/Mentor, tôi muốn chạy toàn bộ pipeline bằng 1 lệnh CLI hoặc qua giao diện Web để demo đủ 3 kịch bản `safe`, `redacted`, `blocked`.

## 3. Acceptance Criteria (WHEN / THEN)
- **AC-01 (Redaction):** WHEN chạy bộ 10 mẫu Session 4 (`samples/s4_samples.json`) THEN 10/10 mẫu được phân loại đúng (`SAFE`/`REDACTED`/`BLOCKED`); mẫu `BLOCKED` dừng ngay ở Step 2 (`model_response is None`, `final_decision == REJECT`).
- **AC-02 (Prompt):** WHEN gọi `build_prompt` cho `debug`/`review`/`generate` THEN tải đúng template có version, không còn biến `{{...}}` chưa điền, có báo cáo tự sinh Before vs. After.
- **AC-03 (JSON Validator):** WHEN đưa 4 đầu ra lỗi (`syntax`, `missing_field`, `enum`, `length`) THEN validator bắt đúng đủ 4 loại lỗi; pipeline retry tối đa 2 lần rồi `REJECT` nếu vẫn sai.
- **AC-04 (Discount Oracle):** WHEN chạy hàm `calculate_discount(order_value, order_date)` THEN `âm` ném `ValueError`; `0` và `999.999` → `0`; `1.000.000` → `50.000` (lễ `100.000`); `5.000.000` → `500.000` (lễ `750.000`); `10.000.000` → `1.500.000` (lễ cap 18% → `1.800.000`); làm tròn xuống số tiền giảm giá đến đồng.
- **AC-05 (QA/QC & Audit):** WHEN kết thúc bất kỳ lượt chạy nào THEN `reports/audit_log.jsonl` ghi đủ `error_category`, `final_decision`, và `attribution` (tool, purpose, phần AI tạo, phần người kiểm chứng).