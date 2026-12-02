# Storyboard v2 — Sticker Keyboard Promo (28.0s · 1920x1080 · 30 fps)

## 1. Mục tiêu bổ sung (v2)
- Thể hiện **GIF động chạy thật** (sprite-sheet deterministic 10 fps trích trực tiếp từ các `.gif` trong `app/src/main/assets/stickers/packs/`).
- Trình diễn **Nhập tệp ZIP** (`Sticker-Packs-200.zip`), **Thêm / Xóa bộ** trong màn hình **Thư viện sticker**, và **Chỉnh sửa từ khóa từng sticker**.
- Nêu rõ quy mô thực tế người dùng cài được: **30 bộ mặc định cài sẵn** + **200 bộ thêm ngoài** (qua tệp ZIP).

## 2. Bảng 7 hồi (840 frames @ 30 fps, 120 BPM = 15 f/beat)

| Hồi | Frames | Thời gian | Vai trò | Nội dung & Chuyển động chính |
|---|---:|---|---|---|
| **1** | `0–84` | `0.00–2.80s` | Hook | Nền `Giấy Kem`. 3 sticker **GIF động chạy thật** (`mochi_xin_chao`, `capybara_chill`, `duck_cuoi`) rơi vào quanh chữ **"Gõ tiếng Việt."** → **"Bật ngay sticker & GIF."** + phụ đề *"Hỗ trợ PNG, GIF và WebP động"*. |
| **2** | `84–234` | `2.80–7.80s` | Proof 1 (Telex + GIF) | Khung điện thoại `Rừng Đêm`. Gõ `iu anh nhìu lắm`, thanh `58dp` hoán đổi tại chỗ sang 5 sticker thật, chạm gửi **GIF động `mochi_om_tim`** kèm nhãn *"Đã nhận GIF · Mèo ôm tim"*. |
| **3** | `234–360` | `7.80–12.00s` | Proof 2 (Teencode & Phủ định) | Tiêu đề *"Hiểu đúng ngữ cảnh Việt."* Gõ `khum chịu đâu` → thanh `58dp` bật 5 sticker dỗi → chạm gửi **GIF động `bunny_doi`** đang phồng má. |
| **4** | `360–510` | `12.00–17.00s` | Proof 3 (Nhập ZIP · Thêm & Xóa bộ) | Màn hình **Thư viện sticker**: con trỏ bấm **`Nhập tệp ZIP`** → nạp `Sticker-Packs-200.zip` với thanh tiến độ → hiện thông báo *"Đã thêm 200 bộ sticker từ tệp ZIP"* và 3 bộ có preview GIF động. Con trỏ bấm **`Xóa bộ`** trên hàng `Vịt Bông Lầy Lội` → hàng trượt biến mất + thông báo *"Đã xóa bộ · Giữ nguyên ảnh dùng chung"*. |
| **5** | `510–630` | `17.00–21.00s` | Proof 4 (Sửa từ khóa từng sticker) | Hộp thoại chỉnh sửa sticker `Mèo ôm tim` (preview GIF động). Con trỏ gõ thêm **`iu quá, cưng xỉu`** → bấm **`Lưu`** → bật xanh 2 thẻ từ khóa mới. |
| **6** | `630–756` | `21.00–25.20s` | Proof 5 (Giao diện & 30 + 200 bộ) | `630–690`: xoay 4 giao diện thật (`Rừng Đêm`, `Giấy Kem`, `Anh Đào`, `Biển Đêm`). `690–756`: 2 dải sticker **GIF động** lướt ngược chiều quanh cặp số **`30` bộ mặc định cài sẵn** + **`200` bộ thêm ngoài qua ZIP** (*PNG · GIF · WebP động · 100% offline*). |
| **7** | `756–840` | `25.20–28.00s` | CTA | Icon SVG chính thức + **"Sticker Keyboard"** + *"Bàn phím sticker & GIF tiếng Việt"*, kết thúc chuyển động tại `f=814`, giữ tĩnh `0.87s` (đạt Gate G3). |
