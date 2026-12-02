# Ghi chú sản xuất v2 — Video giới thiệu Sticker Keyboard

- **Thành phẩm:** `Sticker-Keyboard-Promo.mp4` (`1920×1080`, `30.00 fps`, `28.00s`, `840 frames`, H.264 + AAC stereo 48 kHz, shutter blur 180° × 4 subframes, grain 0.02).
- **Mã nguồn chỉnh sửa được:** `index.html` (Motion runtime `M.*` + deterministic GIF sprite stepper 10 fps đồng bộ `M.tl`).

---

## 1. Các nội dung nâng cấp trong v2
- **GIF động chạy thật:** trích xuất 13 sprite-sheet ngang vào `assets/sprites/` từ các `.gif` thật trong `app/src/main/assets/stickers/packs/`, giữ chung bounding box toàn chuỗi để nhân vật chuyển động mượt ở Hook, bảng gợi ý, bong bóng chat và hộp thoại sửa từ khóa.
- **Nhập tệp ZIP & Thêm/Xóa bộ (`Thư viện sticker`):** trình diễn bấm **`Nhập tệp ZIP`**, nạp `Sticker-Packs-200.zip` qua thanh tiến độ, bật thông báo *"Đã thêm 200 bộ sticker từ tệp ZIP"*, cùng các nút `Thêm bộ`, `Đổi tên`, `Gắn từ khóa`, **`Xóa bộ`** (bấm xóa bộ `Vịt Bông Lầy Lội`, giữ nguyên ảnh dùng chung).
- **Chỉnh sửa từ khóa từng sticker:** mở hộp thoại xem trước GIF động `Mèo ôm tim`, gõ thêm `iu quá, cưng xỉu` và bấm **`Lưu`** để thêm 2 thẻ từ khóa mới.
- **Quy mô thư viện rõ ràng:** **`30 bộ mặc định cài sẵn`** + **`200 bộ thêm ngoài qua ZIP`** (`PNG · GIF · WebP động · Chạy 100% offline`).

---

## 2. Phân rã 7 hồi (`28.00s`)
| Hồi | Thời gian | Vai trò | Nội dung chính |
|---|---|---|---|
| **1 — Hook** | `0.00–2.80s` | Mở đề | 3 GIF động thật (`mochi_xin_chao`, `capybara_chill`, `duck_cuoi`) + *"Gõ tiếng Việt. → Bật ngay sticker & GIF."* (*Hỗ trợ PNG, GIF và WebP động*). |
| **2 — Proof 1** | `2.80–7.80s` | Gõ Telex & GIF | Bàn phím `Rừng Đêm`, gõ `iu anh nhìu lắm`, thanh `58dp` hoán đổi tại chỗ và chạm gửi GIF động `mochi_om_tim` (*Đã nhận GIF · Mèo ôm tim*). |
| **3 — Proof 2** | `7.80–12.00s` | Teencode & Phủ định | Gõ `khum chịu đâu` → thanh `58dp` gợi ý nhóm sticker dỗi → chạm gửi GIF động `bunny_doi`. |
| **4 — Proof 3** | `12.00–17.00s` | Nhập ZIP · Thêm/Xóa bộ | Màn hình `Thư viện sticker`: nạp `Sticker-Packs-200.zip`, hiển thị các bộ với preview GIF động, bấm `Xóa bộ` xóa `Vịt Bông Lầy Lội`. |
| **5 — Proof 4** | `17.00–21.00s` | Sửa từ khóa từng sticker | Hộp thoại `Chỉnh sửa từ khóa sticker`: gõ `iu quá, cưng xỉu` và bấm `Lưu`. |
| **6 — Proof 5** | `21.00–25.20s` | 4 Giao diện & 30 + 200 bộ | Xoay 4 bảng màu thật (`Rừng Đêm`, `Giấy Kem`, `Anh Đào`, `Biển Đêm`) → dải GIF động chạy quanh **`30` bộ mặc định cài sẵn + `200` bộ thêm ngoài qua ZIP**. |
| **7 — CTA** | `25.20–28.00s` | Nhận diện cuối | Icon SVG chính thức + **Sticker Keyboard** + *Bàn phím sticker & GIF tiếng Việt*. |

---

## 3. Kết quả kiểm định cuối cùng (`lint.mjs` & `look.py --strict`)
- **G0 (`render exists`):** **PASS** — `28.00s` (`840` frames, `1920×1080`, `30.00 fps`, có audio AAC).
- **G1 / G4 (kiểm tra trên `look-final/sheet.jpg` & `mid.jpg`):** Tất cả chữ tiếng Việt có dấu, nút thao tác, con trỏ và GIF sprite đều rõ nét, đúng tâm điểm.
- **G2 (`no empty frame`):** **PASS** — Không có đoạn đứng hình bất thường (`still` chỉ còn `0.87s` ở phần nghỉ cuối).
- **G3 (`end card`):** **PASS** — `end hold 1.40s` (trong ngưỡng `0.6–1.4s`), `final shot 2.80s = 10%` (`<= 25%`).
- **G5 (`lint.mjs`):** **PASS** — 15/15 quy tắc (`C1–C7`, `D1`, `P1`, `T1`, `V1–V5`) đều `PASS`.
- **Âm thanh (`look.py`):** `integrated -16.4 LUFS`, `LRA 4.6 LU`, `true peak -1.7 dBFS`, `audible 99%`, `tail silence 0.28s`, `cut sync 18/21 (86%)`, `flags: none`. *(Lưu ý: phần âm thanh được kiểm chứng bằng đo đạc từ `look.py`, chưa phát qua loa trực tiếp trong phiên headless).*
