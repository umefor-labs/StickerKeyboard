package io.lightknight.stickerkeyboard

import android.content.SharedPreferences
import kotlin.math.abs

internal enum class InputMethodMode(val id: String, val label: String) {
    TELEX("telex", "Telex"),
    VNI("vni", "VNI");

    companion object {
        fun fromId(id: String?): InputMethodMode =
            entries.firstOrNull { it.id == id } ?: TELEX
    }
}

internal enum class KeyboardHeightPreset(
    val id: String,
    val label: String,
    val keyHeightDp: Int,
    val numberRowHeightDp: Int,
) {
    COMPACT("compact", "Gọn", 42, 34),
    NORMAL("normal", "Chuẩn", 48, 38),
    TALL("tall", "Cao", 54, 42);

    companion object {
        fun fromId(id: String?): KeyboardHeightPreset =
            entries.firstOrNull { it.id == id } ?: NORMAL
    }
}

internal enum class BottomPaddingMode(val id: String, val label: String, val minDp: Int) {
    AUTO("auto", "Tự động", 0),
    MEDIUM("dp32", "+32dp", 32),
    TALL("dp48", "+48dp", 48);

    companion object {
        fun fromId(id: String?): BottomPaddingMode =
            entries.firstOrNull { it.id == id } ?: AUTO
    }
}

internal data class KeyboardTheme(
    val id: String,
    val name: String,
    val isLight: Boolean,
    val background: Int,
    val keySurface: Int,
    val keyPressed: Int,
    val functionalSurface: Int,
    val functionalPressed: Int,
    val accentSurface: Int,
    val accentText: Int,
    val text: Int,
    val secondaryText: Int,
    val popupSurface: Int,
    val popupText: Int,
    val keyBorder: Int,
)

internal object KeyboardThemes {
    const val DEFAULT_ID = "forest_dark"

    val all: List<KeyboardTheme> = listOf(
        KeyboardTheme(
            id = "forest_dark",
            name = "Rừng Đêm",
            isLight = false,
            background = 0xFF19221F.toInt(),
            keySurface = 0xFF33403A.toInt(),
            keyPressed = 0xFF495B52.toInt(),
            functionalSurface = 0xFF28332E.toInt(),
            functionalPressed = 0xFF3B4B44.toInt(),
            accentSurface = 0xFF366D52.toInt(),
            accentText = 0xFFFFFFFF.toInt(),
            text = 0xFFF3F7ED.toInt(),
            secondaryText = 0xFFB8C9B8.toInt(),
            popupSurface = 0xFF465950.toInt(),
            popupText = 0xFFFFFFFF.toInt(),
            keyBorder = 0xFF101714.toInt(),
        ),
        KeyboardTheme(
            id = "gboard_dark",
            name = "Gboard Tối",
            isLight = false,
            background = 0xFF1B1C1E.toInt(),
            keySurface = 0xFF323539.toInt(),
            keyPressed = 0xFF494D53.toInt(),
            functionalSurface = 0xFF272A2E.toInt(),
            functionalPressed = 0xFF3A3E44.toInt(),
            accentSurface = 0xFF8AB4F8.toInt(),
            accentText = 0xFF102033.toInt(),
            text = 0xFFE8EAED.toInt(),
            secondaryText = 0xFFAAB0B7.toInt(),
            popupSurface = 0xFF4B4F56.toInt(),
            popupText = 0xFFFFFFFF.toInt(),
            keyBorder = 0xFF121315.toInt(),
        ),
        KeyboardTheme(
            id = "gboard_light",
            name = "Gboard Sáng",
            isLight = true,
            background = 0xFFECEFF4.toInt(),
            keySurface = 0xFFFFFFFF.toInt(),
            keyPressed = 0xFFD8DEE9.toInt(),
            functionalSurface = 0xFFD8E0EA.toInt(),
            functionalPressed = 0xFFC5D0DF.toInt(),
            accentSurface = 0xFF1967D2.toInt(),
            accentText = 0xFFFFFFFF.toInt(),
            text = 0xFF1F2328.toInt(),
            secondaryText = 0xFF5F6368.toInt(),
            popupSurface = 0xFFFFFFFF.toInt(),
            popupText = 0xFF1F2328.toInt(),
            keyBorder = 0xFFC8CFD8.toInt(),
        ),
        KeyboardTheme(
            id = "amoled_black",
            name = "AMOLED Đen",
            isLight = false,
            background = 0xFF000000.toInt(),
            keySurface = 0xFF1C1C20.toInt(),
            keyPressed = 0xFF33333A.toInt(),
            functionalSurface = 0xFF121215.toInt(),
            functionalPressed = 0xFF26262C.toInt(),
            accentSurface = 0xFF1F6FEB.toInt(),
            accentText = 0xFFFFFFFF.toInt(),
            text = 0xFFF2F4F8.toInt(),
            secondaryText = 0xFF9EA5B0.toInt(),
            popupSurface = 0xFF2D2D34.toInt(),
            popupText = 0xFFFFFFFF.toInt(),
            keyBorder = 0xFF2A2A30.toInt(),
        ),
        KeyboardTheme(
            id = "ocean_night",
            name = "Biển Đêm",
            isLight = false,
            background = 0xFF0F1B2B.toInt(),
            keySurface = 0xFF1E324A.toInt(),
            keyPressed = 0xFF2E496B.toInt(),
            functionalSurface = 0xFF17273C.toInt(),
            functionalPressed = 0xFF253C59.toInt(),
            accentSurface = 0xFF38BDF8.toInt(),
            accentText = 0xFF092130.toInt(),
            text = 0xFFEAF4FF.toInt(),
            secondaryText = 0xFF9CB6D1.toInt(),
            popupSurface = 0xFF2B4666.toInt(),
            popupText = 0xFFFFFFFF.toInt(),
            keyBorder = 0xFF0A131E.toInt(),
        ),
        KeyboardTheme(
            id = "sakura_light",
            name = "Anh Đào",
            isLight = true,
            background = 0xFFFCEEF2.toInt(),
            keySurface = 0xFFFFFFFF.toInt(),
            keyPressed = 0xFFF7D6E0.toInt(),
            functionalSurface = 0xFFF5DCE4.toInt(),
            functionalPressed = 0xFFEBC3D0.toInt(),
            accentSurface = 0xFFC23668.toInt(),
            accentText = 0xFFFFFFFF.toInt(),
            text = 0xFF3D222D.toInt(),
            secondaryText = 0xFF7D4F62.toInt(),
            popupSurface = 0xFFFFFFFF.toInt(),
            popupText = 0xFF3D222D.toInt(),
            keyBorder = 0xFFE8C4D0.toInt(),
        ),
        KeyboardTheme(
            id = "warm_paper",
            name = "Giấy Kem",
            isLight = true,
            background = 0xFFF2ECE1.toInt(),
            keySurface = 0xFFFFFDF8.toInt(),
            keyPressed = 0xFFE2D8C8.toInt(),
            functionalSurface = 0xFFE3DACB.toInt(),
            functionalPressed = 0xFFD4C8B4.toInt(),
            accentSurface = 0xFF36574B.toInt(),
            accentText = 0xFFFFFFFF.toInt(),
            text = 0xFF222925.toInt(),
            secondaryText = 0xFF636862.toInt(),
            popupSurface = 0xFFFFFDF8.toInt(),
            popupText = 0xFF222925.toInt(),
            keyBorder = 0xFFD5CBBA.toInt(),
        ),
        KeyboardTheme(
            id = "midnight_violet",
            name = "Tím Đêm",
            isLight = false,
            background = 0xFF1A1526.toInt(),
            keySurface = 0xFF2D2540.toInt(),
            keyPressed = 0xFF42375D.toInt(),
            functionalSurface = 0xFF241D34.toInt(),
            functionalPressed = 0xFF352C4C.toInt(),
            accentSurface = 0xFFA78BFA.toInt(),
            accentText = 0xFF1A102E.toInt(),
            text = 0xFFF3EEFF.toInt(),
            secondaryText = 0xFFB2A6D0.toInt(),
            popupSurface = 0xFF40355B.toInt(),
            popupText = 0xFFFFFFFF.toInt(),
            keyBorder = 0xFF120E1B.toInt(),
        ),
    )

    fun byId(id: String?): KeyboardTheme =
        all.firstOrNull { it.id == id } ?: all.first()
}

internal const val PREFERENCES = "keyboard_settings"
internal const val PREF_SUGGESTIONS = "suggestions"
internal const val PREF_VIETNAMESE = "vietnamese"
internal const val PREF_THEME = "theme"
internal const val PREF_INPUT_MODE = "input_mode"
internal const val PREF_HEIGHT = "height_preset"
internal const val PREF_NUMBER_ROW = "number_row"
internal const val PREF_KEY_BORDERS = "key_borders"
internal const val PREF_KEY_POPUP = "key_popup"
internal const val PREF_HAPTIC = "haptic"
internal const val PREF_AUTO_CAP = "auto_cap"
internal const val PREF_DOUBLE_SPACE_PERIOD = "double_space_period"
internal const val PREF_SPACEBAR_CURSOR = "spacebar_cursor"
internal const val PREF_BACKSPACE_SWIPE = "backspace_swipe"
internal const val PREF_BOTTOM_PADDING = "bottom_padding"
internal const val PREF_MODERN_TONE = "modern_tone"

internal data class KeyboardSettings(
    val vietnamese: Boolean = true,
    val suggestionsEnabled: Boolean = true,
    val modernTonePlacement: Boolean = true,
    val themeId: String = KeyboardThemes.DEFAULT_ID,
    val inputMode: InputMethodMode = InputMethodMode.TELEX,
    val heightPreset: KeyboardHeightPreset = KeyboardHeightPreset.NORMAL,
    val bottomPaddingMode: BottomPaddingMode = BottomPaddingMode.AUTO,
    val numberRowEnabled: Boolean = false,
    val keyBordersEnabled: Boolean = true,
    val keyPopupEnabled: Boolean = true,
    val hapticEnabled: Boolean = true,
    val autoCapEnabled: Boolean = true,
    val doubleSpacePeriodEnabled: Boolean = true,
    val spacebarCursorEnabled: Boolean = true,
    val backspaceSwipeEnabled: Boolean = true,
) {
    val theme: KeyboardTheme get() = KeyboardThemes.byId(themeId)

    companion object {
        fun load(prefs: SharedPreferences): KeyboardSettings = KeyboardSettings(
            vietnamese = prefs.getBoolean(PREF_VIETNAMESE, true),
            suggestionsEnabled = prefs.getBoolean(PREF_SUGGESTIONS, true),
            modernTonePlacement = prefs.getBoolean(PREF_MODERN_TONE, true),
            themeId = KeyboardThemes.byId(prefs.getString(PREF_THEME, KeyboardThemes.DEFAULT_ID)).id,
            inputMode = InputMethodMode.fromId(prefs.getString(PREF_INPUT_MODE, InputMethodMode.TELEX.id)),
            heightPreset = KeyboardHeightPreset.fromId(prefs.getString(PREF_HEIGHT, KeyboardHeightPreset.NORMAL.id)),
            bottomPaddingMode = BottomPaddingMode.fromId(prefs.getString(PREF_BOTTOM_PADDING, BottomPaddingMode.AUTO.id)),
            numberRowEnabled = prefs.getBoolean(PREF_NUMBER_ROW, false),
            keyBordersEnabled = prefs.getBoolean(PREF_KEY_BORDERS, true),
            keyPopupEnabled = prefs.getBoolean(PREF_KEY_POPUP, true),
            hapticEnabled = prefs.getBoolean(PREF_HAPTIC, true),
            autoCapEnabled = prefs.getBoolean(PREF_AUTO_CAP, true),
            doubleSpacePeriodEnabled = prefs.getBoolean(PREF_DOUBLE_SPACE_PERIOD, true),
            spacebarCursorEnabled = prefs.getBoolean(PREF_SPACEBAR_CURSOR, true),
            backspaceSwipeEnabled = prefs.getBoolean(PREF_BACKSPACE_SWIPE, true),
        )
    }
}

internal object InsetMath {
    fun computeBottomSpacer(
        systemBarsBottom: Int,
        captionBarBottom: Int,
        tappableBottom: Int,
        decorNavOverlap: Int,
        manualMinPx: Int,
        maxCapPx: Int,
    ): Int = maxOf(
        0,
        systemBarsBottom,
        captionBarBottom,
        tappableBottom,
        decorNavOverlap,
        manualMinPx,
    ).coerceAtMost(maxCapPx)

    fun computeDecorOverlap(
        imeBottom: Int,
        navTop: Int,
        navBottom: Int,
        tolerancePx: Int,
    ): Int = if (imeBottom > navTop && abs(imeBottom - navBottom) <= tolerancePx) {
        (imeBottom - navTop).coerceAtLeast(0)
    } else {
        0
    }
}

internal object KeyHitTest {
    data class KeyBox(val index: Int, val left: Float, val top: Float, val right: Float, val bottom: Float)
    data class RowBox(val top: Float, val bottom: Float, val keys: List<KeyBox>)

    /**
     * Resolves a touch coordinate to the exact or nearest key in [rows], extending edge keys
     * all the way to horizontal row boundaries and snapping across inter-key gaps so fast
     * thumb typing (especially edge keys like 'a' and 'l') never falls into dead zones.
     */
    fun findNearest(x: Float, y: Float, rows: List<RowBox>): Int {
        if (rows.isEmpty()) return -1
        var targetRow: RowBox? = null
        var bestRowDistance = Float.MAX_VALUE
        for (row in rows) {
            if (row.keys.isEmpty()) continue
            val dy = when {
                y < row.top -> row.top - y
                y > row.bottom -> y - row.bottom
                else -> 0f
            }
            if (dy == 0f) {
                targetRow = row
                break
            }
            if (dy < bestRowDistance) {
                bestRowDistance = dy
                targetRow = row
            }
        }
        val row = targetRow ?: return -1
        var bestIndex = -1
        var bestDx = Float.MAX_VALUE
        for (key in row.keys) {
            val dx = when {
                x < key.left -> key.left - x
                x > key.right -> x - key.right
                else -> 0f
            }
            if (dx == 0f) return key.index
            if (dx < bestDx) {
                bestDx = dx
                bestIndex = key.index
            } else if (dx == bestDx && bestIndex >= 0) {
                val center = (key.left + key.right) * 0.5f
                val prevKey = row.keys.first { it.index == bestIndex }
                val prevCenter = (prevKey.left + prevKey.right) * 0.5f
                if (abs(x - center) < abs(x - prevCenter)) bestIndex = key.index
            }
        }
        return bestIndex
    }
}
