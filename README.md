# BayesMix

Ứng dụng web Marketing Mix Modeling theo hướng Bayes phân cấp: người dùng tải dữ liệu chi tiêu quảng cáo và doanh thu, kiểm tra chất lượng, cấu hình adstock, bão hòa và prior, chạy fit, xem báo cáo ROI và tối ưu ngân sách.

## Chạy ứng dụng

Cần Python 3.14 với `uv`, Node.js và PostgreSQL. Sao chép `.env.example` thành `.env` rồi điền thông tin database và `SESSION_SECRET` (từ 32 ký tự).

```powershell
uv run uvicorn src.api.app:app --reload --port 8000
```

```powershell
uv run python -m src.worker
```

```powershell
cd webapp; npm install; npm run dev
```

Giao diện ở http://localhost:5173, API ở http://127.0.0.1:8000 (tài liệu API ở `/docs`). Worker chạy các lần fit; thiếu worker thì fit chỉ nằm trong hàng đợi.

Kiểm thử: `uv run pytest src/tests` và `cd webapp; npm run build`.

## Thư mục

```
src/            backend FastAPI và engine mô hình
  api/          endpoint
  services/     nghiệp vụ (dữ liệu, đặc trưng, fit, báo cáo, tối ưu, tài khoản)
  database/     kết nối, repository, schema và migration PostgreSQL
  pipeline/     ingestion, modeling (engine PyMC), optimization
  modeling/     mô hình phân cấp bản đầu
  worker.py     tiến trình chạy fit nền
  tests/        pytest
webapp/         giao diện React + Vite + Tailwind
configs/        cấu hình mapping cột, prior học được, worker
scripts/        script chạy tay: chia dữ liệu, ingestion, đánh giá dự báo, vẽ hình, quản trị
research/       học prior hai giai đoạn và kết quả (prior_learning/)
analysis/       phân tích thăm dò dữ liệu
data/           raw/, processed/, outputs/, archives/, backups/ (không đưa lên git)
reports/        bảng và hình kết quả đánh giá
storage/        tệp người dùng tải lên khi chạy web (không đưa lên git)
docs/
  system/       đặc tả hệ thống, API, database, lưu trữ, email, khu quản trị
  model/        prior học được, công thức ROI, hướng dẫn đánh giá và so sánh mô hình
  ui/           mô tả giao diện, thay đổi giao diện, báo cáo kiểm thử
  figures/      biểu đồ lớp CSDL
```
