package io.lightknight.stickerkeyboard

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.widget.ImageView
import android.widget.TextView
import com.bumptech.glide.Glide
import com.bumptech.glide.load.engine.DiskCacheStrategy
import kotlin.math.roundToInt

internal val RegularTypeface: Typeface = Typeface.create("sans-serif", Typeface.NORMAL)
internal val MediumTypeface: Typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)

internal fun Context.dp(value: Int): Int = (resources.displayMetrics.density * value).roundToInt()

internal fun Context.dpf(value: Int): Float = resources.displayMetrics.density * value

internal fun Context.dpf(value: Float): Float = resources.displayMetrics.density * value

internal fun Context.shape(color: Int, radius: Int): GradientDrawable = GradientDrawable().apply {
    setColor(color)
    cornerRadius = dp(radius).toFloat()
}

internal fun Context.pressable(color: Int, radius: Int, dark: Boolean = false): RippleDrawable =
    RippleDrawable(
        ColorStateList.valueOf(if (dark) 0x45FFFFFF else 0x2836574B),
        shape(color, radius),
        shape(Color.WHITE, radius),
    )

internal fun Context.copy(text: String, size: Int, color: Int, bold: Boolean = false): TextView =
    TextView(this).apply {
        this.text = text
        textSize = size.toFloat()
        setTextColor(color)
        if (bold) typeface = MediumTypeface
    }

internal fun Context.control(
    title: String,
    foreground: Int,
    surface: Int,
    dark: Boolean = false,
    size: Int = 14,
    action: () -> Unit,
): TextView = copy(title, size, foreground, bold = true).apply {
    gravity = Gravity.CENTER
    minHeight = dp(48)
    background = context.pressable(surface, 12, dark)
    isFocusable = true
    setOnClickListener { action() }
}

internal fun ImageView.loadThumbnail(store: StickerStore, sticker: Sticker) {
    scaleType = ImageView.ScaleType.FIT_CENTER
    Glide.with(this).asBitmap().load(store.mediaModel(sticker))
        .diskCacheStrategy(DiskCacheStrategy.RESOURCE)
        .dontAnimate()
        .override(120, 120).fitCenter().into(this)
}

internal fun ImageView.loadPreview(store: StickerStore, sticker: Sticker) {
    scaleType = ImageView.ScaleType.FIT_CENTER
    val request = Glide.with(this).load(store.mediaModel(sticker))
    if (sticker.mime == WEBP_MIME) request.dontTransform().into(this)
    else request.fitCenter().into(this)
}

internal fun ImageView.clearMedia() {
    Glide.with(context.applicationContext).clear(this)
}

internal fun stickerLabel(sticker: Sticker): String {
    val format = when (sticker.mime) {
        GIF_MIME -> "GIF"
        WEBP_MIME -> "WebP"
        else -> "ảnh"
    }
    return "${sticker.name}, $format"
}

internal fun View.pad(left: Int, top: Int, right: Int, bottom: Int) =
    setPadding(context.dp(left), context.dp(top), context.dp(right), context.dp(bottom))
