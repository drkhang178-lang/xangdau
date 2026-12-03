# ⛽ App phân tích & dự báo giá xăng dầu Việt Nam

## Chạy app
Nhấp đúp `run.bat`, hoặc:
```
cd C:\Users\HPM\xang-dau-vn
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
Trình duyệt mở tại http://localhost:8501.

## Giao diện
Hướng C · "Bảng đồng hồ" (tinh thần Dieter Rams/Braun): vỏ xám ấm, chữ than chì, một màu cam nhấn.
Thanh trái chọn trang, mặt hàng, **vùng giá (Vùng 1 / Vùng 2)**, giá chuẩn. Theme ở `.streamlit/config.toml`, CSS và thành phần ở `ui.py`.
Bản giao diện cũ lưu ở `app_v1.py`; bản mẫu 3 hướng ở `design-demos/`.

## Vùng 1 / Vùng 2
Giá hiện hành hai vùng lấy từ bảng niêm yết (giaxanghomnay.com, dự phòng webgia.com).
Nguồn lịch sử chỉ có vùng 1, nên lịch sử và dự báo vùng 2 = vùng 1 × tỷ lệ vùng 2/vùng 1 hiện hành (≈1,02), ghi rõ "ước tính".

## Chức năng
| Trang | Nội dung |
|---|---|
| Tổng quan | Giá hiện hành 6 mặt hàng + dự báo kỳ điều hành thứ Năm tới cho tất cả mặt hàng |
| Dự báo | Chi tiết kỳ tới (giá TG kỳ trước/kỳ này, hệ số β, khoảng 80%) + biểu đồ quạt 2–26 tuần |
| Phân tích lịch sử | Diễn biến giá từ 2018, so với giá thế giới, thống kê theo năm, phân bố mức điều chỉnh, mùa vụ |
| Độ chính xác | Kiểm định walk-forward so với cách đoán "giữ nguyên", sai số theo năm |
| Chi phí nhiên liệu | Ước tính chi phí xăng/dầu hàng tháng theo giá hiện tại và dự báo |
| Phương pháp | Giải thích mô hình và giới hạn |

## Dữ liệu
- Giá bán lẻ Petrolimex vùng 1 (2018 → nay): API công khai giaxanghomnay.com, lưu cache tại `data/`.
- Giá Brent, xăng RBOB, Heating oil, tỷ giá USD/VND: Yahoo Finance (`yfinance`).
- Nút **Cập nhật dữ liệu mới** ở thanh bên tải lại tất cả.

## Độ chính xác (kiểm định 2024–2026, dự báo 1 kỳ)
- Năm bình thường (2024–2025): sai số trung bình ~150–250 đ/lít, thấp hơn 40–55% so với đoán "giữ nguyên".
- 2026 (thị trường sốc mạnh): sai số ~900–1.400 đ/lít, vì Quỹ bình ổn/thuế thay đổi mà mô hình không biết trước.
- Đúng chiều tăng/giảm: ~80–90% số kỳ có thay đổi ≥100 đ.

## Files
- `data_sources.py`: tải và chuẩn hóa dữ liệu
- `model.py`: mô hình truyền dẫn giá, kiểm định, mô phỏng Monte Carlo
- `app.py`: giao diện Streamlit
