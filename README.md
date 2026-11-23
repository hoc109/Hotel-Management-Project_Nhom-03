# Hệ thống Quản lý Khách sạn (Hotel Management System)

Bài tập lớn – Chủ đề 03. Hệ thống viết **100% bằng Python** theo hướng đối tượng (OOP): quản lý phòng Tiêu chuẩn / Cao cấp / Suite, khách hàng, đặt phòng – nhận phòng – trả phòng – dọn dẹp (`CLEANING`), dịch vụ phát sinh, hóa đơn `.txt` / `.pdf` Unicode, thống kê biểu đồ trực quan, xuất CSV và phân quyền đa phiên.

Hỗ trợ **song song 2 giao diện** dùng chung tầng nghiệp vụ `HotelManager` và CSDL **SQLite (`data/hotel.db`)**:
- **Giao diện hiện đại 100% Python (NiceGUI):** chạy trên trình duyệt Web (`http://127.0.0.1:8080`) hoặc cửa sổ Desktop (`--native`).
- **Giao diện Console CLI (`main.py`):** giữ nguyên 100% menu truyền thống trên terminal.

## 1. Cài đặt và chạy

Yêu cầu Python 3.10 trở lên (đã kiểm thử trên Python 3.14).

```powershell
cd "c:\Project Python-QLKS"
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

**Chạy giao diện Web / Desktop (NiceGUI):**

```powershell
python web_app.py              # Mở giao diện Web tại http://127.0.0.1:8080
python web_app.py --native     # Mở dạng cửa sổ Desktop độc lập (pywebview)
python web_app.py --port 9000  # Đổi cổng lắng nghe (thêm --no-browser để không tự mở tab)
```

**Hoặc chạy giao diện Console CLI:**

```powershell
python main.py
```

| Tài khoản mặc định | Mật khẩu | Vai trò |
|---|---|---|
| `admin` | `admin123` | Quản trị viên – toàn quyền (Dashboard, Xuất CSV, Quản lý phòng/dịch vụ/tài khoản) |
| `letan` | `letan123` | Lễ tân – Sơ đồ phòng, Đặt/Nhận/Trả phòng, Xác nhận đã dọn, Dịch vụ, Hóa đơn, Khách hàng (không sửa phòng/dịch vụ/tài khoản, không xuất CSV) |

- **Lưu trữ mặc định (`SQLite`):** tự động tạo `data/hotel.db` bật `PRAGMA foreign_keys = ON` và `PRAGMA journal_mode = WAL`. Nếu đã có sẵn dữ liệu cũ `data/*.json` mà chưa có DB (hoặc DB rỗng), hệ thống tự động migrate sang SQLite ngay lần nạp đầu (hoặc chạy thủ công `python -m hotel.storage.migrate`).
- Lần chạy đầu tiên khi chưa có dữ liệu, chương trình tự tạo **dữ liệu mẫu** với các ngày tính theo hôm nay.
- Trên Console: gõ `q` ở bất kỳ ô nhập nào để hủy thao tác; khi cập nhật nhấn Enter để giữ giá trị cũ; `Ctrl+C` thoát an toàn.

**Chạy kiểm thử tự động (106 unit test):**

```powershell
python -m unittest discover -s tests -t . -v
```

## 2. Cấu trúc mã nguồn

```
web_app.py              Điểm khởi chạy giao diện NiceGUI (Web mặc định / --native Desktop)
main.py                 Điểm khởi chạy giao diện Console CLI
hotel/models/           Thực thể OOP: Room (ABC) → StandardRoom, DeluxeRoom → SuiteRoom;
                        Guest; Booking; Service, ServiceUsage; DiscountPolicy (ABC);
                        Invoice (hỗ trợ .txt và .pdf Unicode via fpdf2); User (ABC) → Admin, Receptionist
hotel/managers/         Lớp quản lý: BaseManager (ABC, Generic) → Room/Guest/Service/Booking/AuthManager;
                        ReportManager (dashboard_summary, occupancy, revenue, CSV); HotelManager (Facade + RLock)
hotel/storage/          StorageBackend (ABC), SqliteStorage (WAL + FK + auto-migrate từ JSON),
                        JsonStorage (RLock), migrate (CLI migrate JSON → SQLite), seed_data
hotel/web/              Giao diện NiceGUI: state (EventBus, run_action), auth_guard (đa phiên cookie),
                        layout (App Shell, Topbar, Sidebar theo quyền, Dark/Light mode),
                        components/ (kpi_card, room_card, booking_dialog, invoice_dialog, confirm_dialog),
                        pages/ (login, dashboard, room_grid, bookings, rooms, guests, services, invoices, accounts)
hotel/ui/               Console UI: Menu, BaseScreen và 6 màn hình con, HotelApp
hotel/utils/            Exception, validators, format_utils (thuần logic), formatter (CLI), input_helper, text_utils
tests/                  Bộ kiểm thử unittest (106 test cho Console, Core, SQLite, PDF và NiceGUI)
docs/                   UML, lưu đồ, bảng kiểm thử, kịch bản demo
data/ invoices/ exports/  CSDL SQLite (hotel.db), dữ liệu JSON, hóa đơn .txt/.pdf, báo cáo .csv
```

## 3. Đối chiếu yêu cầu của đề

| Yêu cầu | Nơi thực hiện |
|---|---|
| Kế thừa, đa hình, đóng gói, ABC | `hotel/models/room.py`, `user.py`, `discount.py`, `managers/base_manager.py`. Giải thích chi tiết ở [docs/uml_class_diagram.md](docs/uml_class_diagram.md) |
| 1. Thêm (bắt buộc nhập, không trùng mã) | Menu Phòng/Khách/Dịch vụ → Thêm; gợi ý mã kế tiếp, báo trùng ngay khi nhập |
| 2. Cập nhật theo mã | Enter giữ nguyên; cập nhật nguyên tử (một trường sai thì không đổi gì) |
| 3. Xóa có xác nhận, kiểm tra dữ liệu liên quan | Không xóa phòng/khách còn đặt phòng hiệu lực; không xóa admin cuối cùng |
| 4. Hiển thị theo cột, xử lý danh sách rỗng | `tabulate`; thông báo "⚠ … rỗng" |
| 5. Sắp xếp ≥ 2 tiêu chí, tăng/giảm | Phòng: giá, số phòng, loại. Khách: họ tên, tên, mã. Đặt phòng: ngày nhận, tổng tiền, mã |
| 6. Tìm kiếm chính xác + gần đúng | Mã chính xác; tên khách không dấu; SĐT, số phòng gần đúng; khoảng giá |
| 7. Nghiệp vụ đặc thù | Đặt / sửa / hủy / nhận / trả phòng, cập nhật trạng thái phòng, **chống đặt trùng lịch** |
| 8. Tìm và sắp xếp phòng | Theo mã, loại, giá, trạng thái; sắp xếp theo giá hoặc số phòng |
| 9. Thống kê | Doanh thu (tổng, khoảng ngày, loại phòng, tháng), tỷ lệ phòng đang sử dụng, đặt phòng theo ngày |
| 10. Menu | Nhập lại khi chọn sai, thoát an toàn có xác nhận |
| Mở rộng | **Giao diện Web/Desktop NiceGUI** (Dashboard ECharts, Sơ đồ phòng 5 trạng thái, báo giá realtime, Dark/Light mode) · **CSDL SQLite WAL + FK + auto-migrate JSON** · Trạng thái **Đang dọn dẹp (`CLEANING`)** · Lọc phòng trống theo khoảng ngày (`1 → 7` / Sơ đồ phòng) · Xuất hóa đơn chi tiết **`.txt` & `.pdf` Unicode** (`3 → 6`, `3 → 11`, `/invoices`) · Dịch vụ phát sinh · Đăng nhập đa phiên phân quyền · Phòng Suite · Giảm giá · Xuất CSV |

## 4. Quy tắc nghiệp vụ chính

- **Số đêm** = `max(1, ngày trả − ngày nhận)`: nhận và trả cùng ngày vẫn tính 1 đêm.
- **Tiền phòng:**
  - Tiêu chuẩn = giá × số đêm.
  - Cao cấp = (giá + phụ phí dịch vụ) × số đêm.
  - Suite = như Cao cấp + phí quản gia (tính 1 lần).
- **Chống trùng lịch:** hai lượt đặt cùng phòng bị coi là trùng khi `nhận_A < trả_B` và `nhận_B < trả_A`. Chỉ xét các lượt "Đã đặt" và "Đang ở"; khách mới được nhận phòng đúng ngày khách cũ trả.
- **Nhận phòng & Dọn phòng:** chỉ cho nhận phòng khi hôm nay nằm trong thời gian lưu trú và phòng đang **Trống**. Khi **Trả phòng**, phòng tự động chuyển sang **Đang dọn dẹp (`CLEANING`)**; Admin hoặc Lễ tân bấm xác nhận đã dọn (`mark_room_cleaned`) để đưa phòng về **Trống**.
- **Trả phòng:** tính theo số đêm đã đặt; trả sớm vẫn tính đủ, giá được chốt tại thời điểm đặt.
- **Giảm giá** (cộng dồn, tối đa 15%, chỉ áp lên tiền phòng):
  - Từ 3 đêm giảm 5%, từ 7 đêm giảm 10%.
  - Khách đã có ≥ 3 lượt trả phòng giảm thêm 5%.
- **Mật khẩu:** băm SHA-256 kèm salt; phiên đăng nhập Web ký cookie bằng `data/.web_secret` kết hợp `ContextVar`.

## 5. Tài liệu

- [Sơ đồ lớp UML và giải thích quan hệ OOP](docs/uml_class_diagram.md)
- [Lưu đồ menu và nghiệp vụ](docs/flowchart_menu.md)
- [Bảng kiểm thử (106 unit test)](docs/test_cases.md)
- [Kịch bản demo để chụp màn hình](docs/demo_script.md)

## 6. Đề xuất chức năng mở rộng tiếp theo

Các chức năng dưới đây **chưa** được làm trong bài:

- Đặt cọc và thanh toán một phần, hỗ trợ nhiều phương thức thanh toán.
- Giá phòng theo mùa / cuối tuần (thêm một `PricingPolicy` theo mẫu Strategy).
- Gửi xác nhận đặt phòng qua email/SMS.
