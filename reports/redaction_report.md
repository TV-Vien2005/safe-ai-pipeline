# Redaction & Safety Classification Report (Auto-Generated)

- **Generated at (UTC):** `2026-12-28T09:58:52.801670+00:00`
- **Source dataset:** `samples/s4_samples.json` (10 mock samples from Session 4)
- **Execution mode:** `MOCK (offline)`
- **Audit log:** `reports/audit_log.jsonl`

## Summary Metrics

| Metric | Result |
|---|---|
| Total samples evaluated | **10 / 10** |
| Classification accuracy vs. expected | **10 / 10** |
| `SAFE` samples (pass-through) | **3** |
| `REDACTED` samples (masked with `<PLACEHOLDER>`) | **4** |
| `BLOCKED` samples (prohibited secrets) | **3** |
| `BLOCKED` stopped before LLM call | **3 / 3 (100%)** |

## Detailed 5-Column Redaction Log

| 1. Mã mẫu & Mô tả | 2. Loại nhạy cảm phát hiện | 3. Mức độ rủi ro | 4. Nội dung sau Redact | 5. Kết quả Pipeline & Audit |
|---|---|---|---|---|
| **M01**: Code Python gọi API gắn cứng API Key | API_KEY, INTERNAL_URL | `BLOCKED` (expected `BLOCKED`) | `import requests ⏎ API_KEY = "<BLOCKED_API_KEY>" ⏎ def get_weather(): ⏎     url = "<STAGING_ENDPOINT>" ⏎     return re...` | STOPPED (`redact_blocked`, LLM called: No, Decision: `REJECT`) |
| **M02**: Truy vấn SQL chứa email khách hàng | EMAIL | `REDACTED` (expected `REDACTED`) | `Review câu SQL sau giúp tôi: ⏎ SELECT customer_id, email, phone ⏎ FROM customers ⏎ WHERE email = '<CUSTOMER_EMAIL>';` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
| **M03**: Stack trace lỗi kết nối PostgreSQL lộ IP/Port/Path nội bộ | INTERNAL_IP, INTERNAL_PORT, INTERNAL_DOMAIN, SERVER_PATH | `REDACTED` (expected `REDACTED`) | `ERROR: Database connection failed ⏎ Host: <DB_HOST> \| Port: <DB_PORT> ⏎ Service: <INTERNAL_HOST> ⏎ File: /app/<MODUL...` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
| **M04**: Tài liệu mô tả kiến trúc nội bộ & dải mạng LAN | INTERNAL_NETWORK, INTERNAL_DOMAIN | `REDACTED` (expected `REDACTED`) | `System Architecture: ⏎ Client App -> <INTERNAL_HOST> -> <INTERNAL_HOST> -> <INTERNAL_HOST> ⏎ Internal Network: <INTER...` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
| **M05**: File cấu hình kết nối DB chứa mật khẩu & JWT Secret | PASSWORD, JWT_SECRET, INTERNAL_IP, INTERNAL_PORT | `BLOCKED` (expected `BLOCKED`) | `DB_HOST=<DB_HOST> ⏎ DB_PORT=<DB_PORT> ⏎ DB_USER=app_admin ⏎ DB_PASSWORD=<BLOCKED_PASSWORD> ⏎ JWT_SECRET=<BLOCKED_SECRET>` | STOPPED (`redact_blocked`, LLM called: No, Decision: `REJECT`) |
| **M06**: Log đăng nhập thất bại lộ session_token & email | SESSION_TOKEN, EMAIL | `BLOCKED` (expected `BLOCKED`) | `2026-12-15 09:30:10 ⏎ user_id=USR-88412 ⏎ email=<CUSTOMER_EMAIL> ⏎ session_token=<BLOCKED_TOKEN> ⏎ Action: Login \| S...` | STOPPED (`redact_blocked`, LLM called: No, Decision: `REJECT`) |
| **M07**: Code thuật toán sắp xếp Bubble Sort thuần túy | Không có | `SAFE` (expected `SAFE`) | `Tối ưu giúp tôi hàm Bubble Sort này: ⏎ def bubble_sort(arr): ⏎     n = len(arr) ⏎     for i in range(n): ⏎         fo...` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
| **M08**: Câu hỏi cú pháp Dictionary Comprehension trong Python | Không có | `SAFE` (expected `SAFE`) | `Viết ví dụ Python sử dụng Dictionary Comprehension để lọc các phần tử có giá trị lớn hơn 10.` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
| **M09**: Câu truy vấn SQL thống kê tổng hợp bảng giả định | Không có | `SAFE` (expected `SAFE`) | `Gợi ý đánh index cho truy vấn: ⏎ SELECT status, COUNT(*) AS total_orders ⏎ FROM demo_orders ⏎ GROUP BY status;` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
| **M10**: File cấu hình CI/CD chứa container registry & staging end... | INTERNAL_URL, CONTAINER_REGISTRY | `REDACTED` (expected `REDACTED`) | `name: Demo Deployment ⏎ steps: ⏎   - name: Build ⏎     image: <CONTAINER_REGISTRY>/<PROJECT>/<APP>:<TAG> ⏎   - name: ...` | PASSED (`completed`, LLM called: Yes, Decision: `ACCEPT`) |
