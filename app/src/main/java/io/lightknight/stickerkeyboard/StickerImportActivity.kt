package io.lightknight.stickerkeyboard

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.widget.Toast

internal class StickerImportActivity : Activity() {
    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val uri = runCatching {
            val stream = if (Build.VERSION.SDK_INT >= 33) {
                intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
            } else {
                intent.getParcelableExtra(Intent.EXTRA_STREAM) as? Uri
            }
            stream ?: intent.clipData?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.uri
        }.getOrNull()
        if (intent.action != Intent.ACTION_SEND || uri?.scheme != "content") {
            finishWithMessage("Hãy chia sẻ tệp PNG, GIF hoặc WebP từ ứng dụng nguồn.")
            return
        }
        setContentView(copy("Đang lưu vào thư viện sticker…", 18, 0xFF1B2D25.toInt(), bold = true).apply {
            gravity = android.view.Gravity.CENTER
            pad(24, 24, 24, 24)
        })
        importStickerInBackground(this, uri, autoTagFromName = true) { result ->
            result.onSuccess { id ->
                startActivity(Intent(this, MainActivity::class.java).apply {
                    action = MainActivity.ACTION_SHOW_STICKER
                    putExtra(MainActivity.EXTRA_STICKER_ID, id)
                    addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                })
                finish()
            }.onFailure { finishWithMessage(it.importMessage()) }
        }
    }

    private fun finishWithMessage(message: String) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show()
        finish()
    }
}

internal fun importStickerInBackground(
    activity: Activity,
    uri: Uri,
    autoTagFromName: Boolean = false,
    callback: (Result<String>) -> Unit,
) {
    val store = StickerStore.get(activity)
    StickerStore.io.execute {
        val result = runCatching { store.importSticker(uri, autoTagFromName = autoTagFromName) }
        activity.runOnUiThread {
            if (!activity.isFinishing && !activity.isDestroyed) callback(result)
        }
    }
}

internal fun Throwable.importMessage() =
    if (this is StickerImportException) message ?: "Tệp ảnh không hợp lệ."
    else "Không nhập được sticker. Hãy kiểm tra quyền đọc rồi chọn lại."
