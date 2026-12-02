# Sticker Keyboard

Bàn phím tiếng Việt cho Android 8 trở lên. Có Telex/VNI, **22 bộ sticker/GIF mặc định (279 ảnh sạch bản quyền)**, hỗ trợ ảnh PNG, GIF và WebP (tĩnh và động), cùng thư viện nhập bộ sticker từ thư mục và gợi ý theo cụm từ hoặc emoji vừa gõ.

## Cài và dùng

1. Chép [APK debug](dist/StickerKeyboard-0.8.0-debug.apk) sang điện thoại Android rồi mở tệp để cài. Có thể cài đè lên các bản `0.1.0`–`0.7.4` để giữ nguyên thư viện cũ, yêu thích/gần đây và dữ liệu từ khóa. Số phiên bản hiển thị ngay dưới tiêu đề màn hình chính. Nếu Android yêu cầu, cho phép ứng dụng quản lý tệp cài APK.
2. Nếu đã nhập sẵn các bộ sticker từ bản trước, chỉ cần chép tệp vá nhãn nhẹ `Zalo-Sticker-Tags.zip` (`151,6 KiB`, gồm `116` tệp `tags.json` với `"_mode": "replace"` cho toàn bộ `2.229/2.229` sticker thuộc 116 bộ chọn lọc) rồi chọn **Nhập tệp ZIP** để **thay sạch nhãn cũ lỗi thời** bằng bộ từ khóa mới chuẩn xác và phong phú hơn mà không cần chép lại toàn bộ tệp ảnh. Nếu cài mới hoàn toàn, dùng `Zalo-Sticker-Packs.zip` (`131,00 MiB`).
3. Mở **Sticker Keyboard**. Chọn **Bật bàn phím**, bật Sticker Keyboard trong phần cài đặt Android, rồi quay lại và nhấn **Chọn bàn phím**.
4. Tùy chỉnh trực tiếp ở mục **Giao diện bàn phím** (8 bảng màu sáng/tối đồng bộ màu thanh điều hướng Android) và **Cài đặt bộ gõ** (Telex/VNI, **Đặt dấu kiểu mới `hoà, khoẻ, thuý`**, chiều cao Gọn/Chuẩn/Cao, **Đệm đáy tránh thanh điều hướng** `Tự động / +32dp / +48dp`, hàng phím số `1–0`, viền phím, xem trước phím, rung, tự viết hoa đầu câu, chạm đúp Space thêm `. `, trượt Space dời con trỏ, vuốt `⌫` xóa từ) hoặc đổi nhanh chủ đề ngay trên thanh công cụ bàn phím (`🎨`, bộ nhớ tạm `📋`, bảng Emoji 5 nhóm `☺`).
5. Chạm **Nhập tin nhắn thử** và gõ tự do kiểu Gboard: hỗ trợ bỏ dấu cuối/giữa từ (`nguoiwf` → `người`, `duwocjd` → `được`), đặt dấu kiểu mới (`hoaf` → `hoà`), tự khôi phục từ tiếng Anh (`facebook`, `sorry`, `gboard`…), xóa từng chữ hiển thị (`đường` + `⌫` → `đườn`), giữ `⌫` tự tăng tốc xóa từng từ sau 12 ký tự và gõ nối sửa dấu lại từ đã viết sau khi bấm `⌫`. Giữ phím `q–p` để gõ nhanh số `1–0` hoặc giữ `.` để chọn dấu câu nhanh (`?`, `!`, `:`, `;`...); chạm vào ảnh gợi ý trên thanh tiêu đề để chèn hoặc chạm `‹` để quay lại thanh công cụ. Giữ ảnh gợi ý/thư viện để xem trước và đánh dấu yêu thích (`★`).
6. Nếu ô soạn không hỗ trợ định dạng đó, bàn phím hiện nút **Chia sẻ GIF**, **Chia sẻ WebP** hoặc **Chia sẻ ảnh**. Chọn ứng dụng đích trong bảng chia sẻ. Sticker Keyboard giữ bản nháp đang gõ.

## Thư viện, Bộ sticker, Nhập ZIP và Thư mục

1. Chép tệp `.zip` chứa các bộ sticker hoặc thư mục bộ sticker sang điện thoại (mỗi bộ nằm trong một thư mục con riêng).
2. Mở **Sticker Keyboard → Nhập tệp ZIP** (nên dùng cho kho lớn nhiều bộ) hoặc **Nhập thư mục** để nhập hàng loạt vào thư viện cùng hiển thị tiến độ trực tiếp.
3. Mở **Thư viện** trên bàn phím để duyệt nhanh theo các tab **Gần đây**, **Yêu thích**, **Tất cả**, từng bộ đã nhập và **22 bộ mặc định** (17 bộ nhân vật minh họa vẽ tay gốc + 4 bộ emoji động nguồn mở + bộ gốc Thỏ Bông). Giữ một ảnh để xem trước, đánh dấu **Thích** hoặc chạm vào ảnh để chèn.
4. Trong màn hình quản lý **Thư viện sticker**, danh sách phân trang hiển thị trước 30 mục và có nút **Xem thêm** (+50 mục mỗi lần). Dùng ô **Tìm bộ, tên sticker hoặc từ khóa…** (không phân biệt dấu tiếng Việt) để lọc nhanh; chạm vào tên bộ để **Đổi tên**, **Gắn từ khóa** hàng loạt cho cả bộ hoặc **Xóa bộ** (giữ nguyên các sticker đang dùng chung ở bộ khác).

Ứng dụng hỗ trợ đọc PNG, GIF và WebP trực tiếp từ luồng ZIP (`ZipStickerImporter`, giới hạn tối đa 20.000 mục và 1 GiB giải nén, bỏ qua `__MACOSX`/tệp ẩn và chặn đường dẫn vượt cấp) hoặc từ thư mục (`FolderStickerImporter`). Tên thư mục con trở thành tên bộ; nếu có `tags.json` cùng thư mục (dạng `{"ten_tep.webp": ["từ khóa", "😂"]}`, có thể kèm `"_mode": "replace"` để thay sạch nhãn cũ thay vì gộp thêm), ứng dụng đọc và cập nhật từ khóa kể cả khi `tags.json` nằm sau ảnh trong tệp ZIP, đồng thời hỗ trợ vá từ khóa bằng tệp ZIP/thư mục chỉ chứa `tags.json` thông qua `backfillPackTermsByName`. Ảnh trùng SHA-256 dùng chung một tệp lưu trữ.

Với mục đích cá nhân, có thể chạy `python tools/fetch_zalo_stickers.py` (cần Pillow 12+) để tải các bộ sticker công khai của Zalo ra thư mục cục bộ và tệp `.zip` trên máy tính rồi chép vào điện thoại nhập qua **Nhập tệp ZIP** (danh sách 116 bộ chọn lọc nằm ở `tools/curated_packs.txt`). APK không đóng gói sẵn dữ liệu Zalo bên trong. Các công cụ bổ trợ trong `tools/` gồm `render_pack_sheets.py` (xuất bảng ảnh đánh số từng bộ), `merge_vlm_tags.py` (gộp, chuẩn hóa và đóng gói `Zalo-Sticker-Tags.zip` + `Zalo-Sticker-Packs.zip`) và `tag_zalo_stickers_multimodal.py` (tùy chọn RapidOCR + SigLIP 2 offline).

Ngoài ra, có thể chạy `python tools/fetch_tiktok_stickers.py` (dùng Pillow 12+, `ffmpeg` và Edge/Chrome headless) để tải, chuyển đổi GIF89a động, gắn từ khóa tiếng Việt `100%` và xuất `TikTok-Sticker-Packs.zip` (`19` bộ, `958` sticker & GIF gồm `448` GIF động + `510` PNG, `146,33 MiB`) cùng `TikTok-Sticker-Tags.zip` (`44,4 KiB`) ra thư mục `Downloads` để nhập cá nhân qua **Nhập tệp ZIP** (không đóng gói sẵn trong APK).

## Gợi ý khi gõ và gắn từ khóa

- Bàn phím dùng bộ chỉ mục hậu tố từ đảo `O(1)` trên **mệnh đề hiện tại** (`SuggestionEngine`, cắt sau dấu câu/xuống dòng tối đa 72 ký tự để không rò rỉ gợi ý từ câu/vế trước), hiển thị tối đa **30 sticker** (đã lập chỉ mục đa dạng xoay vòng sẵn tối đa 120 mục mỗi từ khóa).
- Hỗ trợ gợi ý theo **câu ngắn 2–4 từ** có chuẩn hóa teencode trong cụm, cắt tiểu từ và đại từ xưng hô cuối câu (`Mặc kệ em`, `khum chịu đâu`, `iu anh nhìu lắm`, `chúc mừng sinh nhật`), đồng thời xử lý **đảo cực phủ định** (`Không đồng ý`, `không thích đâu nha`, `không ngủ được rồi`… chặn gợi ý khẳng định bên trong), tự bỏ hư từ cuối câu (`nha`, `nhé`, `quá`, `đi`, `đâu`, `rồi`…), thu gọn ký tự kéo dài (`huhuuu` → `huhu`, `okeee` → `oke`), hiểu từ lóng/emoticon chat tiếng Việt (`ko`, `tks`, `oke`, `huhu`, `iu`, `g9`, `pp`, `sr`, `dỗi`, `vch`, `ib`, `ot`, `dl`, `ts`, `hbd`, `<3`, `=))`…) và xếp hạng theo **3 tầng**: nhãn riêng từng sticker (ưu tiên số 1) → tên bộ/nhân vật → chủ đề chung của bộ chưa gắn nhãn (chỉ bật fallback khi tầng nhãn riêng dưới 4 kết quả), kết hợp tần suất sử dụng (`use_count`), yêu thích và dùng gần đây trong SQLite v4.
- Giao diện bàn phím nạp sẵn thư viện trên luồng nền và giữ bộ nhớ đệm `SuggestionEngine`, debounce `40ms` khi gõ, tái sử dụng cố định 30 ô gợi ý (`suggestionPool`), nạp trước các ô hiển thị ban đầu và nạp lười theo thao tác cuộn ngang qua Glide (`DiskCacheStrategy.RESOURCE`, `.dontAnimate()`, `120×120`). Thanh tiêu đề dùng khung cố định `58dp` (`headerSlot`) hoán đổi tại chỗ giữa thanh công cụ và hàng gợi ý kèm ngưỡng chống chạm nhầm `180ms` để bàn phím không nhảy chiều cao khi gõ nhanh.
- Khi nhập lại thư mục hoặc ZIP chứa `tags.json`, các ảnh đã tồn tại được bổ sung từ khóa mới (hoặc thay mới hoàn toàn khi có `"_mode": "replace"`), kể cả khi tệp ZIP/thư mục chỉ chứa `tags.json`.
- Trong ứng dụng nguồn, chọn **Chia sẻ → Lưu vào thư viện sticker** nếu nguồn cung cấp tệp PNG, GIF hoặc WebP. Hoặc lưu tệp về máy rồi chọn **Thêm ảnh lẻ (PNG, GIF, WebP)**. Giới hạn 15 MiB mỗi tệp.
- Trong **Thư viện sticker**, chạm ảnh đã lưu để xem trước, đổi tên, đánh dấu yêu thích, xóa hoặc thêm cụm từ và emoji. Sticker có từ khóa hoặc emoji sẽ xuất hiện trong gợi ý khi gõ nội dung khớp.

Bản APK hoạt động offline. Ứng dụng lưu bản sao ảnh đã chọn, thông tin bộ, trạng thái gần đây/yêu thích, tên và từ khóa đi kèm, cùng tùy chọn bàn phím. Nội dung đang gõ chỉ được dùng trong bộ nhớ tạm. Khi xóa dữ liệu hoặc gỡ ứng dụng, thư viện cục bộ sẽ bị xóa.

## Build và kiểm thử

Dùng Android Studio với JDK 17 trở lên (đã kiểm tra với OpenJDK 21), Android SDK Platform 36 và Build Tools 36.0.0. Nếu thư mục đồng bộ gặp lỗi khóa tệp khi Gradle ghi đầu ra, build từ một bản sao trên ổ cục bộ.

```powershell
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest :app:lintDebug
.\gradlew.bat :app:connectedDebugAndroidTest
```

Gradle tạo APK ở `app/build/outputs/apk/debug/app-debug.apk`. Có thể thử trên máy ảo hoặc thiết bị thử nghiệm qua `adb install -r <đường-dẫn-apk>`.

Các tệp PNG và GIF gốc nằm trong `app/src/main/assets/stickers`. Có thể tạo lại chúng bằng `python tools/make_stickers.py` với Pillow 12.

### Kết quả của bản 0.7.4

- **Nâng cấp bộ gõ tiếng Việt & xóa chữ chuẩn Gboard (`v0.7.4`, `versionCode = 13`):** Thay thế mô hình giải mã raw-key bằng `VietnameseBuffer` (xóa từng chữ hiển thị và giữ nguyên dấu thanh còn lại; bỏ dấu mũ/móc/trăng tự do trên toàn cụm nguyên âm; tự động móc `ưo → ươ` và đổi dấu hình `tơ ↔ tô` / `tă ↔ tâ`; mặc định đặt dấu kiểu mới `hoà, khoẻ, thuý` kèm tùy chọn chuyển kiểu cũ trong Cài đặt; tự khôi phục từ tiếng Anh khi phá cấu trúc âm tiết; gõ nối sửa dấu từ đã hoàn tất khi xóa lùi vào từ; xóa đúng cụm grapheme emoji/Unicode và giữ `⌫` tăng tốc xóa từng từ sau 12 ký tự).
- **Kiểm thử tự động:** `25/25` kiểm thử JVM (`TypingTest`, `1,092` giây — gồm 3 bộ kiểm thử Gboard mới cho bỏ dấu tự do Telex/VNI, xóa từng chữ hiển thị/gõ nối và tự khôi phục từ tiếng Anh), Android Lint `0` lỗi (`37` cảnh báo). Chưa chạy kiểm thử tương tác trực tiếp trên máy thật hoặc máy ảo cho bản `v0.7.4`.

### Kết quả của bản 0.7.3

- **Gợi ý theo câu ngắn 2–4 từ (`v0.7.3`, `versionCode = 12`):** Mở rộng `MAX_CONTEXT_WINDOW` lên `72`, bổ sung chuẩn hóa teencode theo từng từ bên trong cụm (`vietnameseTokenNorm`), cắt đại từ xưng hô & tiểu từ cuối câu (`vietnameseTrailingPronouns`, `vietnameseModalParticles`), và thêm bảng ánh xạ câu ngắn 2–4 từ (`vietnameseShortSentences`) có cơ chế **đảo cực phủ định** (`suppressInner`) cho các mẫu như `Không đồng ý`, `Mặc kệ em`, `khum chịu đâu`, `không thích đâu nha`, `chúc mừng sinh nhật`, `iu anh nhìu lắm`…
- **Kiểm thử tự động:** `20/20` kiểm thử JVM (`TypingTest`, `0,381` giây — gồm bài kiểm thử mới `shortVietnameseSentencesUpTo4WordsHandleNegationSlangAndTrailingPronouns` và mở rộng bài đo `4.000` sticker / `500` truy vấn `< 250ms`), Android Lint `0` lỗi (`35` cảnh báo). Chưa chạy kiểm thử trực tiếp trên máy thật hoặc máy ảo cho riêng bản `0.7.3`.

### Kết quả của bản 0.7.2

- **Tăng giới hạn gợi ý lên 30 sticker (`v0.7.2`, `versionCode = 11`):** Nâng `SuggestionEngine.DEFAULT_LIMIT` từ `16` lên `30` và `MAX_DIRECT_PER_TERM` từ `64` lên `120` để mở rộng số lượng sticker đa dạng bộ trên thanh gợi ý; đồng thời bổ sung nạp thumbnail theo vùng hiển thị khi cuộn ngang (`loadVisibleSuggestionThumbnails`) nhằm tránh giải mã toàn bộ 30 ảnh cùng lúc lúc gõ nhanh.
- **Kiểm thử tự động:** `19/19` kiểm thử JVM (`TypingTest`, `0,542` giây — cập nhật bài kiểm tra phân bổ xoay vòng `30` gợi ý trên `5` bộ và khẳng định truy vấn `"yêu"` trả đủ `30` mục trong bài đo `4.000` sticker / `500` truy vấn `< 250ms`), Android Lint `0` lỗi (`35` cảnh báo). Chưa chạy kiểm thử trực tiếp trên máy thật hoặc máy ảo trong phiên bản này.

### Kết quả của bản 0.7.1 trên máy ảo Android 14

- **Vá triệt để lỗi thanh điều hướng `⌄` / `⌨` đè hàng phím cuối trên Android 15/16 (`targetSdk = 36`) & HyperOS:** Theo mã nguồn `NavigationBarController` và `PhoneWindow` của AOSP Android 15/16, khi IME tự vẽ thanh điều hướng (`⌄`, `⌨`), hệ thống báo chiều cao qua `WindowInsetsCompat.Type.captionBar()` (nằm trong `systemBars()`) thay vì `navigationBars()` (= `0`), còn `v0.7.0` chỉ đọc `navigationBars()`. Bản `v0.7.1` xử lý kết hợp `systemBars()` + `captionBar()` + `tappableElement()`, cộng lớp đo đè hình học `InsetMath.computeDecorOverlap` với `NavigationBarFrame` trong `DecorView` và bổ sung tùy chọn **Đệm đáy tránh thanh điều hướng** (`Tự động / +32dp / +48dp`) trong `MainActivity`.
- **Kiểm thử tự động:** `19/19` kiểm thử JVM (`TypingTest`, `0,456` giây — bổ sung kiểm thử `InsetMath` cho Android 15 `captionBar`, chống đệm kép trên Android 14 và điểm bất động khi đè `NavigationBarFrame`), `12/12` kiểm thử Android (`StickerStoreTest`, `Sticker_Keyboard_QA`), Android Lint `0` lỗi (`35` cảnh báo).
- **Kiểm thử trực tiếp trên máy ảo Android 14 (`Sticker_Keyboard_QA`):** Xác minh không đệm kép ở chế độ cử chỉ (`Requested h = 890`, giữ nguyên chiều cao `890px` ngay cả khi bật `+48dp`), chế độ 3 nút ổn định `Requested h = 890` đầy đủ thanh công cụ lẫn `⌄ ● ■ ⌨`, chạm rìa trái phím `a` vẫn nhận `'A'`, `logcat` sạch `0` lỗi.
- **Lưu ý phạm vi chưa kiểm thử:** Chưa kiểm thử trực tiếp bản `0.7.1` trên máy thật HyperOS / Android 15+ (sẽ được xác minh khi Ngài cài đè APK `v0.7.1`).

### Kết quả của bản 0.7.0 trên máy ảo Android 14

- **Sửa triệt để lỗi đè thanh điều hướng & lệch màu:** Áp dụng edge-to-edge trên cửa sổ `InputMethodService` (`WindowCompat.setDecorFitsSystemWindows(w, false)`, `isNavigationBarContrastEnforced = false`, `isAppearanceLightNavigationBars = theme.isLight`) kết hợp đệm `navBarSpacer` theo `WindowInsetsCompat.Type.navigationBars()` trong `ImeKeyboardView`. Kiểm chứng trực tiếp ở cả hai chế độ 3 nút (`qa_v070_3btn_settled.png`) và điều hướng cử chỉ (`qa_v070_gesture_dark.png`, `qa_v070_gesture_light.png`, `qa_v070_numrow_ocean.png`): hàng phím cuối (`?123`–`↵`) nằm gọn phía trên thanh điều hướng hệ thống (`⌄` / `⌨`), không đè chéo và tự đổi sắc độ sáng/tối khớp bảng màu.
- **Sửa lỗi khựng phím và bấm hụt phím `a`:** Chuyển toàn bộ bàn phím sang vẽ Canvas trực tiếp (`KeyView`) kết hợp bộ điều phối chạm đa điểm `KeyPadContainer` và `KeyHitTest.findNearest` (triệt tiêu khoảng chết hai rìa hàng phím `a–l`, hỗ trợ rollover khi gõ hai ngón cái, nhấn giữ `⇧` kiểu hợp âm, cập nhật chữ hoa/thường tại chỗ không phá hủy cây View, chặn `showNotice(null)` dư thừa và giữ bộ nhớ đệm `KeyboardSettings`). Kiểm chứng bấm sát rìa trái màn hình tại hàng 2 (`x = 12`, `y = 1655`) vẫn nhận đúng `'a'` (`'A'` khi tự viết hoa).
- **Chủ đề bàn phím & bộ tính năng Gboard:** Bổ sung **8 chủ đề sáng/tối** (`Rừng Đêm`, `Gboard Tối`, `Gboard Sáng`, `AMOLED Đen`, `Biển Đêm`, `Anh Đào`, `Giấy Kem`, `Tím Đêm`), tùy chọn kiểu gõ **Telex** (hỗ trợ bỏ `d` muộn: `depjd → đẹp`, `did → đi`) và **VNI**, **hàng phím số `1–0` tùy chọn** kèm giữ phím `q–p` nhập số / giữ `.` chọn dấu câu, **bong bóng xem trước phím**, **trượt dấu cách di chuyển con trỏ**, **vuốt `⌫` xóa cả từ**, **tự viết hoa đầu câu**, **chạm đúp dấu cách thêm `. `**, **bảng Bộ nhớ tạm (`📋`)** tôn trọng cờ nhạy cảm, và **bảng Emoji 5 nhóm (`☺`)**.
- **Kiểm thử tự động:** `18/18` kiểm thử JVM (`TypingTest`, `0,455` giây — gồm Telex bỏ `d` muộn, VNI, `KeyHitTest` không vùng chết và độ tương phản WCAG ≥ 4.5 cho toàn bộ 8 giao diện), `12/12` kiểm thử Android (`StickerStoreTest`, `Sticker_Keyboard_QA`), Android Lint `0` lỗi (`34` cảnh báo nâng cấp thư viện/KTX).
- **Kiểm thử trực tiếp trên máy ảo Android 14 (`Sticker_Keyboard_QA`):** Gõ `depjd tks camr own` → `Đẹp tks cảm ơn` hiển thị gợi ý sticker tức thì; kiểm chứng trượt dấu cách dời con trỏ giữa từ, vuốt `⌫` xóa nguyên từ, chuyển nhanh giao diện `Gboard Sáng` / `Biển Đêm` và bật hàng phím số `1–0` qua UI `MainActivity`, `logcat` (`AndroidRuntime:E Glide:E`) `0` lỗi.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.7.0:** Chưa chạy kiểm thử trực tiếp trên máy thật HyperOS / Android 15 (lớp `WindowInsets` hệ thống trên thiết bị vật lý sẽ được xác minh khi Ngài cài trực tiếp bản `0.7.0`) cũng như trên Zalo, Messenger hay Chrome.

### Kết quả của bản 0.6.2 trên máy ảo Android 14

- **Tinh gọn 116 bộ & gắn nhãn thị giác cho `2.229/2.229` sticker (`100%`):** Loại bỏ 100 bộ không dùng khỏi `Zalo-Sticker-Packs`, xuất 116 bảng ảnh chi tiết (`tools/render_pack_sheets.py`) và gắn nhãn trực quan bằng AI đa phương thức đọc chữ + biểu cảm + tình huống trên từng sticker (`tools/merge_vlm_tags.py`: `4.289` từ khóa duy nhất, trung bình `9,90` từ khóa/sticker). Xuất bản vá `Zalo-Sticker-Tags.zip` (`151,6 KiB`, `116` tệp `tags.json` với `"_mode": "replace"`) và bản đầy đủ `Zalo-Sticker-Packs.zip` (`131,00 MiB`, `2.345` mục).
- **Cập nhật ứng dụng `v0.6.2`:** Hỗ trợ `"_mode": "replace"` trong `FolderStickerImporter`/`ZipStickerImporter`/`StickerStore` để thay sạch nhãn cũ lỗi thời nhưng vẫn giữ nguyên yêu thích và lịch sử sử dụng; tăng giới hạn gợi ý lên `16` sticker (`64` ứng viên/từ khóa) và mở rộng từ lóng chat tiếng Việt (`vch`, `ib`, `rep`, `ot`, `dl`, `ts`, `bb`, `hbd`…).
- **Kiểm thử tự động:** `14/14` kiểm thử JVM (`TypingTest`, `0,468` giây; bài đo 4.000 sticker / 200 bộ × 500 truy vấn `0,292` giây), `12/12` kiểm thử Android (`StickerStoreTest`, `3,632` giây trên `Sticker_Keyboard_QA`, kiểm tra chế độ thay thế `"_mode": "replace"` xóa sạch nhãn cũ và ổn định khi nhập lặp). Android Lint báo `0` lỗi (`26` cảnh báo).
- **Kiểm thử trực tiếp trên máy ảo Android 14 (`Sticker_Keyboard_QA`):** Nhập 4 bộ (`Neko Vô Tri`, `Pikalong và Đồng bọn`, `Kottu 1`, `Anh Em Zookiz`, `62` ảnh) gắn sẵn nhãn nhiễu `"rác cũ sai"`, sau đó nhập `Zalo-Sticker-Tags.zip` thật (`_mode: replace`) → thay sạch `62/62` sticker (`stale_left = 0`). Gõ trực tiếp `dinh chop`, `can loi`, `bo tay`, `yeeu`, `tks` giữ nguyên chiều cao `Requested h = 890` và hiển thị gợi ý đúng ngữ nghĩa (`header_diff` lần lượt `26,18`, `29,46`, `20,37`, `18,05`, `46,74`), `logcat` (`AndroidRuntime:E Glide:E`) trống.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.6.2:** Chưa chạy kiểm thử tương tác UI trực tiếp trên Zalo, TikTok, Chrome hoặc Google Messages.

### Kết quả của bản 0.6.1 trên máy ảo Android 14

- **Cải tiến vá nhãn `tags.json`:** Nâng cấp `backfillPackTermsByName` để **gộp** từ khóa mới vào ảnh đã có nhãn cũ thay vì bỏ qua toàn bộ ảnh khác `"[]"`, khớp linh hoạt tên bộ (kể cả khác dấu/Unicode), khớp tên ảnh linh hoạt (đủ đuôi, không số `0` đầu, hoặc theo vị trí trong bộ), hỗ trợ cả thư mục chỉ chứa `tags.json`, hiển thị số phiên bản ngay dưới tiêu đề `MainActivity` và báo rõ số bộ/ảnh đã có sẵn từ khóa thay vì báo nhầm `"Tệp ZIP chưa có ảnh PNG, GIF hoặc WebP."`.
- **Kiểm thử tự động:** `14/14` kiểm thử JVM (`TypingTest`, `0,298` giây), `12/12` kiểm thử Android (`StickerStoreTest`, `2,978` giây, mở rộng `importsTagsOnlyZipToBackfillExistingPacks` kiểm tra gộp nhãn cũ, tên bộ tiếng Việt có dấu, khớp `"2"` với `"02.gif"` và nhập lặp lần 2 trả `alreadyTagged = 2`). Android Lint báo `0` lỗi (`26` cảnh báo).
- **Kiểm thử trực tiếp tệp thật `Zalo-Sticker-Tags.zip` (`121,9 KiB`, `216` tệp `tags.json` phủ `4.006/4.006` sticker = `100%`) trên máy ảo Android 14 (`Sticker_Keyboard_QA`):** Nhập 4 bộ chưa gắn nhãn (`Angora Rabbit`, `Anh Em Zookiz`, `Anh Thỏ Ngọc`, `Yêu Quá Đi`) rồi chọn `Zalo-Sticker-Tags.zip` qua **Nhập tệp ZIP** → báo `Đã cập nhật từ khóa gợi ý cho 72 sticker (4 bộ).`, phủ đủ `72/72` (`100%`) sticker, nhập lặp lần 2 giữ nguyên dữ liệu, `logcat` (`AndroidRuntime:E Glide:E`) trống.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.6.1:** Chưa kiểm thử tương tác UI trực tiếp trên Zalo, TikTok, Chrome hoặc Google Messages.

### Kết quả của bản 0.6.0 trên máy ảo Android 14

- **Kiểm thử tự động:** `14/14` kiểm thử JVM (`TypingTest`, `0,51` giây; bài đo hiệu năng `4.000` sticker / `200` bộ × `500` truy vấn chạy trong `0,316` giây), `12/12` kiểm thử Android (`StickerStoreTest`, `25,879` giây trên `Sticker_Keyboard_QA`, gồm nâng cấp SQLite v1→v4, v2→v4, v3→v4 với `use_count` và vá nhãn qua tệp ZIP chỉ chứa `tags.json`). Android Lint báo `0` lỗi (`26` cảnh báo).
- **Kiểm thử giao diện trực tiếp với 216 bộ Zalo (`3.958` sticker, gắn nhãn theo từng ảnh cho `633/4.006` sticker thuộc `194/216` bộ) trên máy ảo Android 14 (`Sticker_Keyboard_QA`):**
  - Nhập mới `Zalo-Sticker-Packs.zip` (`222,03 MiB`, `4.200` mục = `4.006` ảnh + `194` `tags.json`) hoàn tất trong `72,1` giây (`3.958` tệp duy nhất, `0` lỗi).
  - Gõ trực tiếp bằng phím Telex trên `StickerIme` ở ô `DemoEditor` (`yeeu` → `yêu`, `tks`, `huhuuu`, `okeee`): chiều cao cửa sổ bàn phím giữ nguyên cố định (`Requested h: 890 → 890`), thanh tiêu đề hoán đổi tại chỗ sang dải sticker đúng ngữ nghĩa (`header_diff` lần lượt `42,17`, `35,40`, `36,46`, `49,85`), giữ đủ toàn bộ ký tự khi gõ nhanh (`huhuuu`, `okee`) không chạm nhầm sticker và chèn thành công khi chạm (`Đã nhận ảnh · 11`, `Đã nhận GIF · 06`).
  - Gõ `chaof banj, hoom nay ddocj sachs` → `chào bạn, hôm nay đọc sách` tự khôi phục thanh công cụ (`header_diff = 0,00`, `h = 890`), không rò rỉ gợi ý cũ trước dấu phẩy. `logcat` (`AndroidRuntime:E Glide:E`) trống, không lỗi `FATAL EXCEPTION`, `OutOfMemoryError` hay `Load failed`.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.6.0:** Chưa chạy kiểm thử tương tác UI trực tiếp trên Zalo, TikTok, Chrome hoặc Google Messages (chỉ chạy kiểm thử tự động + kiểm thử giao diện trên `DemoEditor` và máy ảo Android 14).

### Kết quả của bản 0.5.0 trên máy ảo Android 14

- **Kiểm thử tự động:** 12/12 kiểm thử JVM (`TypingTest`, bổ sung kiểm tra ưu tiên sticker cá nhân, gợi ý bộ chưa gắn nhãn qua tên bộ & chủ đề tiếng Việt, bộ lọc tránh khớp nhầm dấu như `Bé Hai`/`Ngày Không Vui`, xoay vòng 16 gợi ý qua nhiều bộ và thử tải 4.000 sticker / 200 bộ), 10/10 kiểm thử Android (`StickerStoreTest`, bổ sung `reimportingZipWithTagsJsonBackfillsExistingUntaggedStickers` xác minh nhập lại ZIP có `tags.json` cập nhật từ khóa cho ảnh cũ). Android Lint báo 0 lỗi (`24` cảnh báo).
- **Kiểm thử gợi ý trực tiếp với 216 bộ Zalo (`3.958` sticker) trên máy ảo Android 14 (`Sticker_Keyboard_QA`):**
  - Chạm trực tiếp phím Telex trên `StickerIme` ở ô `DemoEditor`: gõ `yeeu` → `yêu`, `ddi lamf` → `đi làm` và `betakkuma` đều mở thanh gợi ý (`Requested h: 873 → 1033`) chứa các sticker Zalo tương ứng, chạm chèn thành công (`Đã nhận GIF · 01`, `Đã nhận ảnh · 01`), `logcat` sạch không lỗi `FATAL EXCEPTION`, `OutOfMemoryError` hay `Glide`.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.5.0:** Chưa chạy kiểm thử tương tác UI trên Zalo, TikTok, Chrome hoặc Google Messages (chỉ mới chạy kiểm thử tự động + kiểm thử giao diện trên `DemoEditor` và máy ảo Android 14).

### Kết quả của bản 0.4.0 trên máy ảo Android 14

- **Kiểm thử tự động:** 7/7 kiểm thử JVM (`TypingTest`), 9/9 kiểm thử Android (`StickerStoreTest`, gồm kiểm thử mới `importsZipWithMultiplePacksAnimatedGifPngWebpAndTagsJson` cho nhập ZIP nhiều bộ, GIF động + PNG + WebP, bổ sung `tags.json`, bỏ qua `__MACOSX`/tệp ẩn, nhập lại trùng lặp và chặn đường dẫn `../escape.png`). Android Lint báo 0 lỗi.
- **Kiểm thử nhập quy mô lớn (216 bộ Zalo) trên máy ảo Android 14 (`Sticker_Keyboard_QA`):**
  - Nhập mới tệp `Zalo-Sticker-Packs.zip` (`221,94 MiB`, `4.006` tệp thuộc `216` bộ: `2.897` GIF động GIF89a + `1.109` PNG 360 px) hoàn tất trong `32,5` giây với `0` ảnh bị bỏ qua/lỗi; thư viện lưu đủ `3.958` tệp SHA-256 duy nhất và `216` bộ.
  - Xác minh hiển thị tiến độ nhập trực tiếp (`Đang nhập: ...`), phân trang `Xem thêm (còn 186 mục)`, tìm kiếm không dấu/theo tên bộ (`Betakkuma` đủ `25` sticker), mở tab bộ sticker động trên bàn phím (`Anh Tre Say Hi`) và chèn GIF động trực tiếp vào ô thử (`Đã nhận GIF · 01`) không phát sinh lỗi `FATAL EXCEPTION`, `OutOfMemoryError` hay lỗi `Glide` trong `logcat`.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.4.0:** Chưa chạy kiểm thử tương tác UI trên Zalo, TikTok, Chrome hoặc Google Messages (chỉ mới chạy kiểm thử tự động + kiểm thử giao diện trên `DemoEditor` và máy ảo Android 14).

### Kết quả của bản 0.3.0 trên máy ảo Android 14

- **Kiểm thử tự động:** 7/7 kiểm thử JVM (`TypingTest`), 8/8 kiểm thử Android (`StickerStoreTest`: PNG, GIF, WebP tĩnh và động kèm kiểm tra `AnimatedImageDrawable`, từ chối WebP hỏng, quản lý bộ đổi tên/gắn từ khóa/xóa bộ giữ ảnh dùng chung, theo dõi yêu thích và gần đây, nâng cấp database v1 → v3 và v2 → v3) đạt toàn bộ. Android Lint báo 0 lỗi.
- **Kiểm thử giao diện trực tiếp trên máy ảo Android 14 (`Sticker_Keyboard_QA`):**
  - Xác minh gõ Telex (`quowr tw cws` → `quở tư cứ`), giữ `⌫` xóa liên tục, nhấn đúp `⇧` bật Caps Lock `⇪` (`abc` → `ABC`) và biểu tượng đổi bàn phím đơn sắc mới.
  - Xác minh nhập thư mục chứa WebP tĩnh + WebP động + `tags.json` (`QA-WebP-Pack`), gắn từ khóa cả bộ, tìm kiếm không dấu (`vui xiu`), chèn WebP động qua thanh gợi ý vào ô thử (`Đã nhận WebP`), xem trước WebP động không còn lỗi biến đổi `AnimatedImageDrawable`, đánh dấu yêu thích (`★`) và tự cập nhật tab **Gần đây** / **Yêu thích** / **Mặc định**.
- **Lưu ý phạm vi chưa kiểm thử ở bản 0.3.0:** Chưa chạy kiểm thử tương tác UI trên Zalo, TikTok, Chrome hoặc Google Messages (chỉ mới chạy kiểm thử tự động + kiểm thử giao diện trên `DemoEditor` và máy ảo Android 14).

### Kết quả của bản 0.2.0 trên máy ảo Android 14

- Nhập thư mục cha `Zalo-Sticker-Packs` một lần và nhận đủ 146 PNG trong 8 bộ. Nhập lại riêng thư mục **Bộ Ba Gà Gật** giữ nguyên số ảnh và bộ trong thư viện.
- Chọn bộ ngay trên bàn phím và chèn thành công PNG đầu tiên của bộ vào ô thử. Tệp chèn có cùng SHA-256 với ảnh gốc.
- Cài đè 0.2.0 lên 0.1.0 giữ tệp GIF đã nhập và từ khóa của nó. GIF cũ vẫn xuất hiện trong gợi ý và chèn được vào ô thử.
- 5 kiểm thử JVM và 4 kiểm thử Android đạt. Android Lint không báo lỗi.

### Kết quả của bản 0.1.0 trên máy ảo Android 14

| Môi trường | Kết quả |
| --- | --- |
| Bộ kiểm thử | 5 kiểm thử JVM và 2 kiểm thử Android đạt. Android Lint không báo lỗi. |
| Ô thử tích hợp | Nhận PNG và hiển thị GIF chuyển động. Kiểm tra được gõ Telex và gợi ý tiếng Việt. |
| Chrome 113.0.5672.136 | Đã tải GIF từ trang thử, nhập qua trình chọn tệp và nhập qua menu Chia sẻ. Nhập lại cùng tệp giữ nguyên mục và từ khóa. Ô chỉ nhận chữ mở được bảng chia sẻ GIF và giữ bản nháp. Phím xóa, đổi con trỏ và chuyển sang ô mật khẩu cập nhật hàng gợi ý đúng. |
| Chế độ máy bay | GIF cá nhân vẫn xuất hiện trong gợi ý và chèn được sau khi xóa tệp gốc và khởi động lại ứng dụng. |
| Google Messages `messages.android_20230529_03_RC01_alldpi.x86_64.phone` | Cả PNG và GIF được đính kèm trực tiếp vào bản nháp MMS. Luồng chia sẻ mở được màn hình chọn cuộc trò chuyện. |
| Zalo và TikTok | Chưa kiểm thử trên hai ứng dụng này vì máy ảo không có chúng. |
