package io.lightknight.stickerkeyboard

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.TextUtils
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.AbsListView
import android.widget.BaseAdapter
import android.widget.FrameLayout
import android.widget.GridView
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import kotlin.math.abs
import kotlin.math.min

internal enum class KeyLayout { LETTERS, SYMBOLS, MORE_SYMBOLS, EMOJI, NUMBER }

internal class ImeKeyboardView(context: Context, private val actions: Actions) : FrameLayout(context) {
    interface Actions {
        fun type(text: String)
        fun delete()
        fun deleteWord()
        fun moveCursor(delta: Int)
        fun enter()
        fun language()
        fun toggleInputMode()
        fun library()
        fun nextKeyboard()
        fun openSettings()
        fun selectTheme(themeId: String)
        fun recentClips(): List<String>
        fun pasteClip(text: String)
        fun choose(sticker: Sticker)
        fun toggleFavorite(sticker: Sticker)
    }

    private enum class ShiftState { OFF, ONCE, LOCKED }
    private enum class ActivePanel { KEYS, LIBRARY, EMOJI, CLIPBOARD, THEMES, PREVIEW }
    private enum class KeyKind { CHARACTER, SPACE, BACKSPACE, SHIFT, ENTER, SYMBOLS, EMOJI, CYCLE_SYMBOLS, ABC }

    private data class KeySpec(
        val kind: KeyKind,
        val baseLabel: String,
        val value: String = baseLabel,
        val hint: String = "",
        val longPressValues: List<String> = emptyList(),
        val description: String = baseLabel,
        val functional: Boolean = false,
        val accent: Boolean = false,
        val textSizeSp: Int = 20,
    )

    private data class EmojiCategory(val icon: String, val label: String, val emojis: List<String>)
    private data class WeightedSpec(val weight: Float, val spec: KeySpec)

    private val store = StickerStore.get(context)
    private var settings = KeyboardSettings()
    private val theme: KeyboardTheme get() = settings.theme

    private val rootColumn = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.BOTTOM
    }
    private val headerSlot = FrameLayout(context)
    private val toolbar = horizontalRow()
    private val suggestions = horizontalRow()
    private val suggestionScroller = HorizontalScrollView(context).apply {
        isHorizontalScrollBarEnabled = false
        addView(suggestions, LinearLayout.LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.MATCH_PARENT))
    }
    private val suggestionRow = horizontalRow().apply { visibility = View.GONE }
    private lateinit var backToToolbarButton: TextView
    private val notice = horizontalRow().apply { visibility = View.GONE }
    private val body = FrameLayout(context)
    private val keyPad = KeyPadContainer(context)
    private val panelHost = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        visibility = View.GONE
    }
    private val navBarSpacer = View(context)

    private val overlayLayer = FrameLayout(context).apply {
        isClickable = false
        isFocusable = false
        clipChildren = false
        clipToPadding = false
    }
    private val keyPreviewBubble = TextView(context).apply {
        gravity = Gravity.CENTER
        textSize = 26f
        typeface = MediumTypeface
        elevation = context.dpf(6)
        visibility = View.INVISIBLE
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }
    private val longPressStrip = LinearLayout(context).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        elevation = context.dpf(8)
        visibility = View.GONE
        context.dp(4).let { setPadding(it, it, it, it) }
    }

    private val packTabs = horizontalRow()
    private val packScroller = HorizontalScrollView(context).apply {
        isHorizontalScrollBarEnabled = false
        addView(packTabs, LinearLayout.LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.MATCH_PARENT))
    }
    private val stickerGrid = GridView(context).apply {
        numColumns = GridView.AUTO_FIT
        columnWidth = context.dp(64)
        stretchMode = GridView.STRETCH_COLUMN_WIDTH
        horizontalSpacing = context.dp(4)
        verticalSpacing = context.dp(4)
        clipToPadding = false
        pad(2, 4, 2, 4)
    }
    private val libraryAdapter = LibraryAdapter()
    private val suggestionPool = List(SuggestionEngine.DEFAULT_LIMIT) { StickerTile(isSuggestion = true) }

    private var previewImage: ImageView? = null
    private var previewSticker: Sticker? = null
    private var previewFavoriteButton: TextView? = null
    private var displayedSuggestions: List<Sticker> = emptyList()
    private var suggestionsDismissed = false
    private var suggestionsShownAt = 0L

    private var activePanel = ActivePanel.KEYS
    private var shift = ShiftState.OFF
    private var lastShiftTapAt = 0L
    private var manualUnshifted = false
    private var layout = KeyLayout.LETTERS
    private var language = "VI"
    private var mediaAllowed = true
    private var actionLabel = "↵"
    private var actionDescription = "Xuống dòng"
    private var library = StickerLibrary()
    private var selectedPackId: String? = null
    private var libraryItems: List<Sticker> = emptyList()
    private var renderedTabs: List<Pair<String, String>> = emptyList()
    private var emojiCategoryIndex = 0

    private var insetLeftPx = 0
    private var insetRightPx = 0
    private var reportedInsetBottomPx = 0
    private var geometricNavOverlapPx = 0
    private var appliedSpacerBottomPx = -1
    private val tempImeLoc = IntArray(2)
    private val tempNavLoc = IntArray(2)
    private var renderedKeypadSignature: String? = null

    init {
        clipChildren = false
        clipToPadding = false
        setBackgroundColor(theme.background)
        rootColumn.pad(4, 4, 4, 4)

        backToToolbarButton = context.control("‹", theme.text, theme.functionalSurface, dark = !theme.isLight, size = 18) {
            suggestionsDismissed = true
            updateHeaderVisibility()
        }.apply {
            contentDescription = "Hiện thanh công cụ"
            setOnClickListener {
                tapHaptic(this)
                suggestionsDismissed = true
                updateHeaderVisibility()
            }
        }
        suggestionRow.addView(
            backToToolbarButton,
            LinearLayout.LayoutParams(context.dp(38), context.dp(48)).apply {
                setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
            },
        )
        suggestionRow.addView(suggestionScroller, LinearLayout.LayoutParams(0, LayoutParams.MATCH_PARENT, 1f))
        suggestionScroller.setOnScrollChangeListener { _, scrollX, _, _, _ ->
            loadVisibleSuggestionThumbnails(scrollX)
        }
        suggestionPool.forEach { tile ->
            tile.visibility = View.GONE
            suggestions.addView(
                tile,
                LinearLayout.LayoutParams(context.dp(62), context.dp(54)).apply {
                    setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
                },
            )
        }
        headerSlot.addView(toolbar, LayoutParams(LayoutParams.MATCH_PARENT, context.dp(52), Gravity.CENTER_VERTICAL))
        headerSlot.addView(suggestionRow, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
        rootColumn.addView(headerSlot, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(58)))
        rootColumn.addView(notice, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))

        body.addView(keyPad, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        body.addView(panelHost, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        rootColumn.addView(body, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        rootColumn.addView(navBarSpacer, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, 0))

        addView(rootColumn, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT, Gravity.BOTTOM))
        overlayLayer.addView(keyPreviewBubble, LayoutParams(context.dp(48), context.dp(56)))
        overlayLayer.addView(longPressStrip, LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT))
        addView(overlayLayer, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))

        ViewCompat.setOnApplyWindowInsetsListener(this) { _, windowInsets ->
            val bars = windowInsets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
            )
            val captionBottom = windowInsets.getInsets(WindowInsetsCompat.Type.captionBar()).bottom
            val tappableBottom = windowInsets.getInsets(WindowInsetsCompat.Type.tappableElement()).bottom
            val bottom = maxOf(bars.bottom, captionBottom, tappableBottom)
            applySystemInsets(bars.left, bars.right, bottom)
            windowInsets
        }

        stickerGrid.adapter = libraryAdapter
        applyThemeChrome()
        renderToolbar()
        rebuildKeypadIfNeeded(force = true)
        updateNavBarSpacer()
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        updateNavBarSpacer()
        ViewCompat.requestApplyInsets(this)
    }

    override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
        super.onLayout(changed, left, top, right, bottom)
        val overlap = measureDecorNavBarOverlap()
        if (overlap != geometricNavOverlapPx) {
            geometricNavOverlapPx = overlap
            post { updateNavBarSpacer() }
        }
    }

    fun configure(lang: String, allowMedia: Boolean, initial: KeyLayout, label: String, description: String) {
        val reuseCurrentView = renderedKeypadSignature != null && activePanel == ActivePanel.KEYS &&
            shift == ShiftState.OFF && previewSticker == null && language == lang &&
            mediaAllowed == allowMedia && layout == initial &&
            actionLabel == label && actionDescription == description
        language = lang
        mediaAllowed = allowMedia
        layout = initial
        actionLabel = label
        actionDescription = description
        shift = ShiftState.OFF
        lastShiftTapAt = 0L
        manualUnshifted = false
        selectedPackId = null
        activePanel = ActivePanel.KEYS
        showNotice(null)
        showSuggestions(emptyList())
        if (!reuseCurrentView) {
            renderToolbar()
            showPanel(ActivePanel.KEYS)
        }
        ViewCompat.requestApplyInsets(this)
    }

    fun applySettings(newSettings: KeyboardSettings) {
        val prev = settings
        settings = newSettings
        if (prev.themeId != newSettings.themeId) {
            applyThemeChrome()
        }
        updateNavBarSpacer()
        renderToolbar()
        when (activePanel) {
            ActivePanel.KEYS -> rebuildKeypadIfNeeded(force = prev.themeId != newSettings.themeId)
            ActivePanel.LIBRARY -> renderLibrary()
            ActivePanel.EMOJI -> renderEmojiPanel()
            ActivePanel.CLIPBOARD -> renderClipboardPanel()
            ActivePanel.THEMES -> renderThemesPanel()
            ActivePanel.PREVIEW -> {
                previewSticker?.let(::showPreview) ?: showPanel(ActivePanel.KEYS)
            }
        }
    }

    fun setAutoShift(enabled: Boolean, locked: Boolean) {
        if (layout != KeyLayout.LETTERS || activePanel != ActivePanel.KEYS) return
        if (locked) {
            if (shift != ShiftState.LOCKED) {
                shift = ShiftState.LOCKED
                manualUnshifted = false
                keyPad.updateShiftVisuals()
            }
            return
        }
        if (shift == ShiftState.LOCKED) return
        if (enabled && !manualUnshifted && shift == ShiftState.OFF) {
            shift = ShiftState.ONCE
            keyPad.updateShiftVisuals()
        } else if (!enabled && shift == ShiftState.ONCE && !keyPad.isShiftPointerHeld()) {
            shift = ShiftState.OFF
            manualUnshifted = false
            keyPad.updateShiftVisuals()
        }
    }

    fun showLanguage(lang: String) {
        language = lang
        renderToolbar()
        keyPad.updateSpaceLabel()
    }

    fun setLibrary(items: StickerLibrary) {
        if (library == items) return
        library = items
        val validIds = availableTabs().mapTo(HashSet()) { it.first }
        if (selectedPackId !in validIds) selectedPackId = null
        val activePreview = previewSticker
        if (activePreview != null) {
            val updated = items.allStickers().firstOrNull { it.id == activePreview.id }
            if (updated != null) {
                previewSticker = updated
                updatePreviewFavoriteButton(updated)
            } else if (activePanel == ActivePanel.LIBRARY) {
                renderLibrary()
            } else {
                showPanel(ActivePanel.KEYS)
            }
        } else if (activePanel == ActivePanel.LIBRARY) {
            renderLibrary()
        }
    }

    fun toggleLibrary() {
        val next = if (activePanel == ActivePanel.LIBRARY) ActivePanel.KEYS else ActivePanel.LIBRARY
        showPanel(next)
        renderToolbar()
        updateHeaderVisibility()
    }

    fun resetMedia() {
        showNotice(null)
        showSuggestions(emptyList())
        if (activePanel != ActivePanel.KEYS) {
            showPanel(ActivePanel.KEYS)
            renderToolbar()
        }
    }

    fun showSuggestions(items: List<Sticker>) {
        val clamped = if (items.size <= suggestionPool.size) items else items.take(suggestionPool.size)
        if (clamped == displayedSuggestions) return
        displayedSuggestions = clamped
        suggestionsDismissed = false
        val viewportWidth = suggestionScroller.width
        val initialCount = if (viewportWidth > 0) {
            maxOf(INITIAL_SUGGESTION_PREFETCH, viewportWidth / context.dp(66).coerceAtLeast(1) + 4)
        } else {
            INITIAL_SUGGESTION_PREFETCH
        }
        for (i in suggestionPool.indices) {
            val tile = suggestionPool[i]
            if (i < clamped.size) {
                tile.visibility = View.VISIBLE
                tile.bind(clamped[i], loadImage = i < initialCount)
            } else {
                tile.visibility = View.GONE
            }
        }
        suggestionScroller.scrollTo(0, 0)
        updateHeaderVisibility()
    }

    private fun loadVisibleSuggestionThumbnails(scrollX: Int) {
        if (displayedSuggestions.isEmpty()) return
        val tileStride = context.dp(66).coerceAtLeast(1)
        val viewport = suggestionScroller.width.takeIf { it > 0 } ?: context.dp(360)
        val lastIdx = ((scrollX + viewport) / tileStride + 4).coerceAtMost(displayedSuggestions.lastIndex)
        for (i in 0..lastIdx) {
            suggestionPool[i].ensureThumbnailLoaded()
        }
    }

    fun showNotice(message: String?, shareLabel: String? = null, share: (() -> Unit)? = null) {
        if (message == null && notice.visibility == View.GONE && notice.childCount == 0) return
        notice.removeAllViews()
        notice.visibility = if (message == null) View.GONE else View.VISIBLE
        if (message == null) return
        val label = context.copy(message, 12, theme.secondaryText).apply { pad(8, 6, 4, 6) }
        notice.addView(label, LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
        if (share != null && shareLabel != null) {
            notice.addView(
                context.control(shareLabel, theme.accentText, theme.accentSurface, dark = !theme.isLight, size = 12, action = share)
                    .apply { pad(9, 0, 9, 0) },
            )
        }
    }

    private fun applySystemInsets(left: Int, right: Int, bottom: Int) {
        if (insetLeftPx != left || insetRightPx != right) {
            insetLeftPx = left
            insetRightPx = right
            rootColumn.setPadding(
                context.dp(4) + left,
                context.dp(4),
                context.dp(4) + right,
                context.dp(4),
            )
        }
        reportedInsetBottomPx = bottom
        updateNavBarSpacer()
    }

    private fun updateNavBarSpacer() {
        val target = InsetMath.computeBottomSpacer(
            systemBarsBottom = reportedInsetBottomPx,
            captionBarBottom = 0,
            tappableBottom = 0,
            decorNavOverlap = geometricNavOverlapPx,
            manualMinPx = context.dp(settings.bottomPaddingMode.minDp),
            maxCapPx = context.dp(96),
        )
        if (appliedSpacerBottomPx != target) {
            appliedSpacerBottomPx = target
            navBarSpacer.layoutParams = LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, target)
        }
    }

    private fun measureDecorNavBarOverlap(): Int {
        val root = rootView as? ViewGroup ?: return 0
        if (!isShown || height <= 0) return 0
        getLocationOnScreen(tempImeLoc)
        val imeBottom = tempImeLoc[1] + height
        val tolerance = context.dp(8)
        var maxOverlap = 0
        for (i in 0 until root.childCount) {
            val child = root.getChildAt(i) ?: continue
            if (child.visibility != View.VISIBLE || child.height <= 0 || child === this) continue
            val name = child.javaClass.simpleName
            if (name.contains("NavigationBar", ignoreCase = true) ||
                name.contains("NavBar", ignoreCase = true) ||
                child.id == android.R.id.navigationBarBackground
            ) {
                child.getLocationOnScreen(tempNavLoc)
                val navTop = tempNavLoc[1]
                val overlap = InsetMath.computeDecorOverlap(
                    imeBottom = imeBottom,
                    navTop = navTop,
                    navBottom = navTop + child.height,
                    tolerancePx = tolerance,
                )
                if (overlap > maxOverlap) maxOverlap = overlap
            }
        }
        return maxOverlap
    }

    private fun applyThemeChrome() {
        setBackgroundColor(theme.background)
        keyPreviewBubble.setTextColor(theme.popupText)
        keyPreviewBubble.background = GradientDrawable().apply {
            setColor(theme.popupSurface)
            cornerRadius = context.dpf(12)
        }
        longPressStrip.background = GradientDrawable().apply {
            setColor(theme.popupSurface)
            cornerRadius = context.dpf(12)
        }
        backToToolbarButton.setTextColor(theme.text)
        backToToolbarButton.background = context.pressable(theme.functionalSurface, 12, dark = !theme.isLight)
        suggestionPool.forEach { it.applyTheme() }
    }

    private fun updateHeaderVisibility() {
        val showSuggestions = activePanel == ActivePanel.KEYS &&
            displayedSuggestions.isNotEmpty() && !suggestionsDismissed
        val wasVisible = suggestionRow.visibility == View.VISIBLE
        suggestionRow.visibility = if (showSuggestions) View.VISIBLE else View.GONE
        toolbar.visibility = if (showSuggestions) View.GONE else View.VISIBLE
        if (!wasVisible && showSuggestions) {
            suggestionsShownAt = SystemClock.uptimeMillis()
        }
    }

    private fun renderToolbar() {
        toolbar.removeAllViews()
        toolbarButton(
            label = language,
            weight = 1.15f,
            description = if (language == "EN") "Tiếng Anh. Chạm đổi tiếng Việt, giữ đổi Telex/VNI"
            else "Tiếng Việt (${settings.inputMode.label}). Chạm đổi EN, giữ đổi Telex/VNI",
            onTap = actions::language,
            onLongPress = actions::toggleInputMode,
        )
        if (mediaAllowed) {
            val open = activePanel == ActivePanel.LIBRARY
            toolbarButton(
                label = if (open) "Bàn phím" else "Thư viện",
                weight = 3.25f,
                active = open,
                description = if (open) "Trở về bàn phím" else "Thư viện sticker",
                onTap = actions::library,
            )
        } else {
            toolbar.addView(View(context), LinearLayout.LayoutParams(0, 1, 3.25f))
        }
        val clipOpen = activePanel == ActivePanel.CLIPBOARD
        toolbarButton(
            label = "📋",
            weight = 0.85f,
            active = clipOpen,
            size = 16,
            description = "Bộ nhớ tạm",
            onTap = {
                showNotice(null)
                showPanel(if (clipOpen) ActivePanel.KEYS else ActivePanel.CLIPBOARD)
                renderToolbar()
                updateHeaderVisibility()
            },
        )
        val themeOpen = activePanel == ActivePanel.THEMES
        toolbarButton(
            label = "🎨",
            weight = 0.85f,
            active = themeOpen,
            size = 16,
            description = "Giao diện bàn phím",
            onTap = {
                showNotice(null)
                showPanel(if (themeOpen) ActivePanel.KEYS else ActivePanel.THEMES)
                renderToolbar()
                updateHeaderVisibility()
            },
        )
        val globe = ImageView(context).apply {
            setImageResource(R.drawable.ic_globe)
            imageTintList = ColorStateList.valueOf(theme.text)
            scaleType = ImageView.ScaleType.CENTER_INSIDE
            background = context.pressable(theme.functionalSurface, 12, dark = !theme.isLight)
            contentDescription = "Đổi bàn phím Android"
            isFocusable = true
            setOnClickListener {
                tapHaptic(this)
                actions.nextKeyboard()
            }
            setOnLongClickListener {
                tapHaptic(this)
                actions.openSettings()
                true
            }
        }
        toolbar.addView(
            globe,
            LinearLayout.LayoutParams(0, context.dp(46), 0.9f).apply {
                setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
            },
        )
    }

    private fun toolbarButton(
        label: String,
        weight: Float,
        active: Boolean = false,
        size: Int = 14,
        description: String = label,
        onTap: () -> Unit,
        onLongPress: (() -> Unit)? = null,
    ) {
        val bg = if (active) theme.accentSurface else theme.functionalSurface
        val fg = if (active) theme.accentText else theme.text
        val view = context.control(label, fg, bg, dark = !theme.isLight, size = size, action = onTap).apply {
            minHeight = context.dp(46)
            contentDescription = description
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            setOnClickListener {
                tapHaptic(this)
                onTap()
            }
            if (onLongPress != null) {
                setOnLongClickListener {
                    tapHaptic(this)
                    onLongPress()
                    true
                }
            }
        }
        toolbar.addView(
            view,
            LinearLayout.LayoutParams(0, context.dp(46), weight).apply {
                setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
            },
        )
    }

    private fun showPanel(target: ActivePanel) {
        activePanel = target
        hideOverlays()
        clearPreview()
        if (target == ActivePanel.KEYS) {
            panelHost.visibility = View.GONE
            panelHost.removeAllViews()
            keyPad.visibility = View.VISIBLE
            rebuildKeypadIfNeeded(force = false)
            return
        }
        keyPad.visibility = View.GONE
        panelHost.visibility = View.VISIBLE
        when (target) {
            ActivePanel.LIBRARY -> renderLibrary()
            ActivePanel.EMOJI -> renderEmojiPanel()
            ActivePanel.CLIPBOARD -> renderClipboardPanel()
            ActivePanel.THEMES -> renderThemesPanel()
            ActivePanel.PREVIEW -> Unit
            ActivePanel.KEYS -> Unit
        }
    }

    private fun keypadHeightPx(): Int {
        val preset = settings.heightPreset
        return 4 * context.dp(preset.keyHeightDp + 4)
    }

    private fun rebuildKeypadIfNeeded(force: Boolean) {
        val signature = listOf(
            layout.name,
            settings.themeId,
            settings.heightPreset.id,
            settings.numberRowEnabled.toString(),
            settings.keyBordersEnabled.toString(),
            actionLabel,
            actionDescription,
            language,
        ).joinToString("|")
        if (!force && signature == renderedKeypadSignature && keyPad.childCount > 0) return
        renderedKeypadSignature = signature
        keyPad.render(layout)
    }

    private fun setLayout(value: KeyLayout) {
        if (value == KeyLayout.EMOJI) {
            showPanel(if (activePanel == ActivePanel.EMOJI) ActivePanel.KEYS else ActivePanel.EMOJI)
            renderToolbar()
            updateHeaderVisibility()
            return
        }
        shift = ShiftState.OFF
        lastShiftTapAt = 0L
        manualUnshifted = false
        layout = value
        activePanel = ActivePanel.KEYS
        panelHost.visibility = View.GONE
        keyPad.visibility = View.VISIBLE
        rebuildKeypadIfNeeded(force = true)
    }

    private fun handleKeySpecCommit(spec: KeySpec) {
        when (spec.kind) {
            KeyKind.CHARACTER -> {
                val out = if (layout == KeyLayout.LETTERS && shift != ShiftState.OFF && spec.value.length == 1) {
                    spec.value.uppercase()
                } else {
                    spec.value
                }
                actions.type(out)
                if (shift == ShiftState.ONCE && !keyPad.isShiftPointerHeld()) {
                    shift = ShiftState.OFF
                    manualUnshifted = false
                    keyPad.updateShiftVisuals()
                }
            }
            KeyKind.SPACE -> {
                actions.type(" ")
                if (shift == ShiftState.ONCE && !keyPad.isShiftPointerHeld()) {
                    shift = ShiftState.OFF
                    keyPad.updateShiftVisuals()
                }
            }
            KeyKind.BACKSPACE -> actions.delete()
            KeyKind.ENTER -> actions.enter()
            KeyKind.SYMBOLS -> setLayout(KeyLayout.SYMBOLS)
            KeyKind.ABC -> setLayout(KeyLayout.LETTERS)
            KeyKind.EMOJI -> setLayout(KeyLayout.EMOJI)
            KeyKind.CYCLE_SYMBOLS -> setLayout(if (layout == KeyLayout.SYMBOLS) KeyLayout.MORE_SYMBOLS else KeyLayout.SYMBOLS)
            KeyKind.SHIFT -> Unit
        }
    }

    private fun hideOverlays() {
        keyPreviewBubble.visibility = View.INVISIBLE
        longPressStrip.visibility = View.GONE
        longPressStrip.removeAllViews()
    }

    private fun tapHaptic(view: View) {
        if (settings.hapticEnabled) {
            view.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
        }
    }

    // --- Library, Emoji, Clipboard, Themes & Preview Panels ---

    private fun availableTabs(): List<Pair<String, String>> = buildList {
        if (library.recentStickers().isNotEmpty()) add(TAB_RECENT to "Gần đây")
        if (library.favoriteStickers().isNotEmpty()) add(TAB_FAVORITES to "Yêu thích")
        if (library.stickers.isNotEmpty()) add(TAB_ALL to "Tất cả")
        for (pack in library.packs) add(pack.id to pack.name)
        if (library.builtInPacks.isNotEmpty()) {
            for (pack in library.builtInPacks) add(pack.id to pack.name)
        } else {
            add(TAB_BUILTIN to "Mặc định")
        }
    }

    private fun resolveSelectedTab(tabs: List<Pair<String, String>>): String {
        val validIds = tabs.mapTo(HashSet()) { it.first }
        val current = selectedPackId
        if (current != null && current in validIds) return current
        if (library.stickers.isNotEmpty()) return TAB_ALL
        return library.builtInPacks.firstOrNull()?.id ?: TAB_BUILTIN
    }

    private fun itemsForTab(tabId: String): List<Sticker> = when (tabId) {
        TAB_RECENT -> library.recentStickers()
        TAB_FAVORITES -> library.favoriteStickers()
        TAB_ALL -> library.stickers
        TAB_BUILTIN -> library.builtIns
        else -> library.packs.firstOrNull { it.id == tabId }?.stickers
            ?: library.builtInPacks.firstOrNull { it.id == tabId }?.stickers.orEmpty()
    }

    private fun renderLibrary() {
        clearPreview()
        panelHost.removeAllViews()
        val tabs = availableTabs()
        val activeTab = resolveSelectedTab(tabs)
        selectedPackId = activeTab
        val next = itemsForTab(activeTab)
        if (libraryItems != next) {
            libraryItems = next
            libraryAdapter.notifyDataSetChanged()
            stickerGrid.setSelection(0)
        }
        renderPackTabs(tabs, activeTab)
        panelHost.addView(packScroller, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(48)))
        val gridHeight = (keypadHeightPx() - context.dp(48)).coerceAtLeast(context.dp(140))
        if (libraryItems.isEmpty()) {
            panelHost.addView(
                context.copy("Chưa có sticker trong mục này.", 14, theme.secondaryText).apply {
                    gravity = Gravity.CENTER
                    pad(22, 0, 22, 0)
                },
                LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, gridHeight),
            )
        } else {
            panelHost.addView(stickerGrid, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, gridHeight))
        }
    }

    private fun renderPackTabs(tabs: List<Pair<String, String>>, activeTab: String) {
        if (tabs == renderedTabs && packTabs.childCount == tabs.size) {
            for (index in tabs.indices) {
                val tab = packTabs.getChildAt(index) as? TextView ?: continue
                val selected = tabs[index].first == activeTab
                stylePackTab(tab, selected)
            }
            return
        }
        renderedTabs = tabs
        val start = packScroller.scrollX
        packTabs.removeAllViews()
        for ((id, name) in tabs) addPackTab(id, name, id == activeTab)
        packScroller.post { packScroller.scrollTo(start, 0) }
    }

    private fun stylePackTab(tab: TextView, selected: Boolean) {
        tab.isSelected = selected
        tab.setTextColor(if (selected) theme.accentText else theme.text)
        tab.background = context.pressable(
            if (selected) theme.accentSurface else theme.functionalSurface,
            12,
            dark = !theme.isLight,
        )
        tab.pad(11, 0, 11, 0)
    }

    private fun addPackTab(id: String, name: String, selected: Boolean) {
        val tab = context.control(
            name,
            if (selected) theme.accentText else theme.text,
            if (selected) theme.accentSurface else theme.functionalSurface,
            dark = !theme.isLight,
            size = 13,
        ) {
            if (id != selectedPackId) {
                selectedPackId = id
                renderLibrary()
            }
        }
        stylePackTab(tab, selected)
        packTabs.addView(
            tab,
            LinearLayout.LayoutParams(LayoutParams.WRAP_CONTENT, context.dp(44)).apply {
                marginEnd = context.dp(4)
            },
        )
    }

    private fun showPreview(sticker: Sticker) {
        activePanel = ActivePanel.PREVIEW
        keyPad.visibility = View.GONE
        panelHost.visibility = View.VISIBLE
        clearPreview()
        panelHost.removeAllViews()
        previewSticker = sticker
        val image = ImageView(context).apply {
            contentDescription = stickerLabel(sticker)
            pad(8, 6, 8, 4)
        }
        previewImage = image
        val previewH = (keypadHeightPx() - context.dp(54)).coerceAtLeast(context.dp(120))
        panelHost.addView(image, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, previewH))
        image.loadPreview(store, sticker)
        val buttons = horizontalRow()
        addPanelButton(buttons, "Quay lại", 1f, accent = false) {
            showPanel(if (selectedPackId != null) ActivePanel.LIBRARY else ActivePanel.KEYS)
            renderToolbar()
        }
        val favButton = context.control(
            favoriteLabel(sticker),
            theme.text,
            if (sticker.favorite) theme.keySurface else theme.functionalSurface,
            dark = !theme.isLight,
            size = 14,
        ) {
            val target = previewSticker ?: sticker
            actions.toggleFavorite(target)
        }.apply {
            setOnClickListener {
                tapHaptic(this)
                val target = previewSticker ?: sticker
                actions.toggleFavorite(target)
            }
        }
        previewFavoriteButton = favButton
        buttons.addView(
            favButton,
            LinearLayout.LayoutParams(0, context.dp(48), 1f).apply {
                setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
            },
        )
        addPanelButton(buttons, "Dùng sticker", 1f, accent = true) {
            actions.choose(previewSticker ?: sticker)
        }
        panelHost.addView(buttons)
    }

    private fun renderEmojiPanel() {
        panelHost.removeAllViews()
        val totalHeight = keypadHeightPx()
        val tabsRow = horizontalRow()
        EMOJI_CATEGORIES.forEachIndexed { idx, cat ->
            val selected = idx == emojiCategoryIndex
            val tab = context.control(
                cat.icon,
                if (selected) theme.accentText else theme.text,
                if (selected) theme.accentSurface else theme.functionalSurface,
                dark = !theme.isLight,
                size = 18,
            ) {
                emojiCategoryIndex = idx
                renderEmojiPanel()
            }.apply {
                minHeight = context.dp(40)
                contentDescription = cat.label
                setOnClickListener {
                    tapHaptic(this)
                    emojiCategoryIndex = idx
                    renderEmojiPanel()
                }
            }
            tabsRow.addView(
                tab,
                LinearLayout.LayoutParams(0, context.dp(40), 1f).apply {
                    setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
                },
            )
        }
        panelHost.addView(tabsRow, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(44)))

        val emojis = EMOJI_CATEGORIES[emojiCategoryIndex].emojis
        val emojiGrid = GridView(context).apply {
            numColumns = 7
            horizontalSpacing = context.dp(2)
            verticalSpacing = context.dp(2)
            adapter = object : BaseAdapter() {
                override fun getCount() = emojis.size
                override fun getItem(position: Int) = emojis[position]
                override fun getItemId(position: Int) = position.toLong()
                override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
                    val emoji = emojis[position]
                    val tv = (convertView as? TextView) ?: TextView(context).apply {
                        layoutParams = AbsListView.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(42))
                        gravity = Gravity.CENTER
                        textSize = 22f
                    }
                    tv.text = emoji
                    tv.contentDescription = emoji
                    tv.background = context.pressable(theme.keySurface, 8, dark = !theme.isLight)
                    tv.setOnClickListener {
                        tapHaptic(tv)
                        actions.type(emoji)
                    }
                    return tv
                }
            }
        }
        val gridH = (totalHeight - context.dp(92)).coerceAtLeast(context.dp(100))
        panelHost.addView(emojiGrid, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, gridH))

        val bottomBar = horizontalRow()
        addPanelButton(bottomBar, "ABC", 1.4f, accent = false) {
            showPanel(ActivePanel.KEYS)
            renderToolbar()
        }
        addPanelButton(bottomBar, "Dấu cách", 3.5f, accent = false, useKeySurface = true) {
            actions.type(" ")
        }
        addPanelButton(bottomBar, "⌫", 1.4f, accent = false) {
            actions.delete()
        }
        panelHost.addView(bottomBar, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(48)))
    }

    private fun renderClipboardPanel() {
        panelHost.removeAllViews()
        val totalHeight = keypadHeightPx()
        val clips = actions.recentClips()
        val listHeight = (totalHeight - context.dp(50)).coerceAtLeast(context.dp(120))
        if (clips.isEmpty()) {
            panelHost.addView(
                context.copy(
                    "Chưa có nội dung sao chép.\nHãy sao chép văn bản bất kỳ để dán nhanh tại đây.",
                    13,
                    theme.secondaryText,
                ).apply {
                    gravity = Gravity.CENTER
                    pad(20, 8, 20, 8)
                },
                LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, listHeight),
            )
        } else {
            val container = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                pad(2, 2, 2, 2)
            }
            for (clip in clips) {
                val item = context.copy(clip, 14, theme.text).apply {
                    maxLines = 2
                    ellipsize = TextUtils.TruncateAt.END
                    gravity = Gravity.CENTER_VERTICAL
                    minHeight = context.dp(46)
                    background = context.pressable(theme.keySurface, 10, dark = !theme.isLight)
                    pad(12, 8, 12, 8)
                    isFocusable = true
                    setOnClickListener {
                        tapHaptic(this)
                        actions.pasteClip(clip)
                        showPanel(ActivePanel.KEYS)
                        renderToolbar()
                    }
                }
                container.addView(
                    item,
                    LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                        setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(4))
                    },
                )
            }
            val scroller = ScrollView(context).apply { addView(container) }
            panelHost.addView(scroller, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, listHeight))
        }
        val footer = horizontalRow()
        addPanelButton(footer, "Quay lại bàn phím", 1f, accent = false) {
            showPanel(ActivePanel.KEYS)
            renderToolbar()
        }
        panelHost.addView(footer, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(50)))
    }

    private fun renderThemesPanel() {
        panelHost.removeAllViews()
        val totalHeight = keypadHeightPx()
        val listHeight = (totalHeight - context.dp(50)).coerceAtLeast(context.dp(120))
        val container = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            pad(2, 2, 2, 2)
        }
        val pairs = KeyboardThemes.all.chunked(2)
        for (pair in pairs) {
            val row = horizontalRow()
            for (candidate in pair) {
                val selected = candidate.id == settings.themeId
                val card = LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    pad(8, 8, 8, 8)
                    background = GradientDrawable().apply {
                        setColor(candidate.background)
                        cornerRadius = context.dpf(12)
                        if (selected) {
                            setStroke(context.dp(2), candidate.accentSurface)
                        } else {
                            setStroke(context.dp(1), candidate.keyBorder)
                        }
                    }
                    isFocusable = true
                    setOnClickListener {
                        tapHaptic(this)
                        actions.selectTheme(candidate.id)
                    }
                    val swatch = horizontalRow()
                    listOf(candidate.keySurface, candidate.functionalSurface, candidate.accentSurface).forEach { color ->
                        swatch.addView(
                            View(context).apply {
                                background = GradientDrawable().apply {
                                    setColor(color)
                                    cornerRadius = context.dpf(4)
                                }
                            },
                            LinearLayout.LayoutParams(0, context.dp(12), 1f).apply { marginEnd = context.dp(4) },
                        )
                    }
                    addView(swatch, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(12)))
                    val title = if (selected) "✓ ${candidate.name}" else candidate.name
                    addView(
                        context.copy(title, 12, candidate.text, bold = true).apply {
                            maxLines = 1
                            ellipsize = TextUtils.TruncateAt.END
                        },
                        LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                            topMargin = context.dp(6)
                        },
                    )
                }
                row.addView(
                    card,
                    LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f).apply {
                        setMargins(context.dp(3), context.dp(3), context.dp(3), context.dp(3))
                    },
                )
            }
            if (pair.size == 1) {
                row.addView(View(context), LinearLayout.LayoutParams(0, 1, 1f))
            }
            container.addView(row)
        }
        val scroller = ScrollView(context).apply { addView(container) }
        panelHost.addView(scroller, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, listHeight))

        val footer = horizontalRow()
        addPanelButton(footer, "Quay lại", 1f, accent = false) {
            showPanel(ActivePanel.KEYS)
            renderToolbar()
        }
        addPanelButton(footer, "Cài đặt bộ gõ ⚙", 1.2f, accent = true) {
            actions.openSettings()
        }
        panelHost.addView(footer, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(50)))
    }

    private fun addPanelButton(
        line: LinearLayout,
        label: String,
        weight: Float,
        accent: Boolean,
        useKeySurface: Boolean = false,
        onTap: () -> Unit,
    ) {
        val bg = when {
            accent -> theme.accentSurface
            useKeySurface -> theme.keySurface
            else -> theme.functionalSurface
        }
        val fg = if (accent) theme.accentText else theme.text
        val view = context.control(label, fg, bg, dark = !theme.isLight, size = 14, action = onTap).apply {
            setOnClickListener {
                tapHaptic(this)
                onTap()
            }
        }
        line.addView(
            view,
            LinearLayout.LayoutParams(0, context.dp(46), weight).apply {
                setMargins(context.dp(2), context.dp(2), context.dp(2), context.dp(2))
            },
        )
    }

    private fun favoriteLabel(sticker: Sticker) =
        if (sticker.favorite) "★ Đã thích" else "☆ Thích"

    private fun updatePreviewFavoriteButton(sticker: Sticker) {
        val button = previewFavoriteButton ?: return
        button.text = favoriteLabel(sticker)
        button.background = context.pressable(
            if (sticker.favorite) theme.keySurface else theme.functionalSurface,
            12,
            dark = !theme.isLight,
        )
    }

    private fun clearPreview() {
        previewImage?.clearMedia()
        previewImage = null
        previewSticker = null
        previewFavoriteButton = null
    }

    private fun horizontalRow() = LinearLayout(context).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        isBaselineAligned = false
    }

    // --- Custom Canvas KeyView ---

    private inner class KeyView(context: Context, var spec: KeySpec) : View(context) {
        var label: String = spec.baseLabel
        var hint: String = spec.hint
        var isKeyPressed: Boolean = false
        var shiftVisual: ShiftState = ShiftState.OFF
        private val rect = RectF()
        private val shadowRect = RectF()
        private val bgPaint = Paint(Paint.ANTI_ALIAS_FLAG)
        private val borderPaint = Paint(Paint.ANTI_ALIAS_FLAG)
        private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            textAlign = Paint.Align.CENTER
        }
        private val hintPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            textAlign = Paint.Align.RIGHT
            typeface = MediumTypeface
        }
        private val accentPaint = Paint(Paint.ANTI_ALIAS_FLAG)

        init {
            isFocusable = true
            isClickable = true
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_YES
            contentDescription = spec.description
            setOnClickListener {
                tapHaptic(this)
                if (spec.kind == KeyKind.SHIFT) {
                    toggleShiftByTap()
                } else {
                    handleKeySpecCommit(spec)
                }
            }
        }

        override fun onDraw(canvas: Canvas) {
            val w = width.toFloat()
            val h = height.toFloat()
            if (w <= 0f || h <= 0f) return
            val radius = context.dpf(8)
            val bevel = if (settings.keyBordersEnabled) context.dpf(1.5f) else 0f

            val surface = when {
                spec.accent -> if (isKeyPressed) blendColor(theme.accentSurface, theme.accentText, 0.22f) else theme.accentSurface
                spec.kind == KeyKind.SHIFT && shiftVisual == ShiftState.LOCKED -> theme.accentSurface
                spec.functional -> if (isKeyPressed) theme.functionalPressed else theme.functionalSurface
                else -> if (isKeyPressed) theme.keyPressed else theme.keySurface
            }
            if (bevel > 0f) {
                borderPaint.color = theme.keyBorder
                shadowRect.set(0f, bevel, w, h)
                canvas.drawRoundRect(shadowRect, radius, radius, borderPaint)
            }
            bgPaint.color = surface
            rect.set(0f, 0f, w, h - bevel)
            canvas.drawRoundRect(rect, radius, radius, bgPaint)

            val fgColor = when {
                spec.accent -> theme.accentText
                spec.kind == KeyKind.SHIFT && shiftVisual == ShiftState.LOCKED -> theme.accentText
                spec.kind == KeyKind.SPACE -> theme.secondaryText
                else -> theme.text
            }
            textPaint.color = fgColor
            textPaint.typeface = if (spec.kind == KeyKind.CHARACTER && !spec.functional) RegularTypeface else MediumTypeface
            val basePx = context.dpf(spec.textSizeSp)
            textPaint.textSize = basePx
            val maxTextW = (w - context.dpf(8)).coerceAtLeast(8f)
            val measured = textPaint.measureText(label)
            if (measured > maxTextW) {
                textPaint.textSize = (basePx * (maxTextW / measured)).coerceAtLeast(context.dpf(11))
            }
            val fm = textPaint.fontMetrics
            val centerY = rect.centerY() - (fm.ascent + fm.descent) * 0.5f
            canvas.drawText(label, rect.centerX(), centerY, textPaint)

            if (hint.isNotEmpty()) {
                hintPaint.color = theme.secondaryText
                hintPaint.textSize = context.dpf(9)
                canvas.drawText(hint, w - context.dpf(5), context.dpf(12), hintPaint)
            }

            if (spec.kind == KeyKind.SHIFT && shiftVisual == ShiftState.ONCE) {
                accentPaint.color = theme.accentSurface
                val barW = min(w * 0.38f, context.dpf(16))
                val barH = context.dpf(2)
                val barTop = rect.bottom - context.dpf(6)
                canvas.drawRoundRect(
                    rect.centerX() - barW * 0.5f,
                    barTop,
                    rect.centerX() + barW * 0.5f,
                    barTop + barH,
                    barH * 0.5f,
                    barH * 0.5f,
                    accentPaint,
                )
            }
        }
    }

    private fun toggleShiftByTap() {
        val now = SystemClock.uptimeMillis()
        shift = when (shift) {
            ShiftState.OFF -> {
                lastShiftTapAt = now
                manualUnshifted = false
                ShiftState.ONCE
            }
            ShiftState.ONCE -> if (now - lastShiftTapAt <= CAPS_LOCK_WINDOW_MS) {
                manualUnshifted = false
                ShiftState.LOCKED
            } else {
                manualUnshifted = true
                ShiftState.OFF
            }
            ShiftState.LOCKED -> {
                manualUnshifted = true
                ShiftState.OFF
            }
        }
        keyPad.updateShiftVisuals()
    }

    // --- Multi-Touch Rollover KeyPad Container ---

    private inner class ActivePointer(
        val pointerId: Int,
        var keyIndex: Int,
        var keyView: KeyView,
        val startX: Float,
        val startY: Float,
        var lastStepX: Float,
        val downAt: Long,
        var committedByRollover: Boolean = false,
        var spaceSwiping: Boolean = false,
        var backspaceSwiping: Boolean = false,
        var backspaceRepeated: Boolean = false,
        var longPressActive: Boolean = false,
        var longPressSelection: Int = 0,
        var typedDuringShiftHold: Boolean = false,
        var shiftStateBeforeHold: ShiftState = ShiftState.OFF,
        var longPressTask: Runnable? = null,
        var repeatDeleteTask: Runnable? = null,
    )

    private inner class KeyPadContainer(context: Context) : LinearLayout(context) {
        private val touchHandler = Handler(Looper.getMainLooper())
        private val allKeys = ArrayList<KeyView>(48)
        private val letterKeys = ArrayList<KeyView>(28)
        private var shiftKeyView: KeyView? = null
        private var spaceKeyView: KeyView? = null
        private val rowMeta = ArrayList<Pair<LinearLayout, List<KeyView>>>(5)
        private val cachedRows = ArrayList<KeyHitTest.RowBox>(5)
        private var cachedRowsDirty = true
        private val activePointers = ArrayList<ActivePointer>(4)

        init {
            orientation = VERTICAL
        }

        override fun performClick(): Boolean = super.performClick()

        override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
            super.onLayout(changed, l, t, r, b)
            cachedRowsDirty = true
        }

        override fun onDetachedFromWindow() {
            cancelAllPointers()
            super.onDetachedFromWindow()
        }

        override fun onInterceptTouchEvent(ev: MotionEvent): Boolean = true

        override fun onTouchEvent(event: MotionEvent): Boolean {
            if (allKeys.isEmpty()) return false
            val actionIndex = event.actionIndex
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    cancelAllPointers()
                    handlePointerDown(event.getPointerId(actionIndex), event.getX(actionIndex), event.getY(actionIndex))
                    return true
                }
                MotionEvent.ACTION_POINTER_DOWN -> {
                    handlePointerDown(event.getPointerId(actionIndex), event.getX(actionIndex), event.getY(actionIndex))
                    return true
                }
                MotionEvent.ACTION_MOVE -> {
                    for (i in 0 until event.pointerCount) {
                        val pid = event.getPointerId(i)
                        val pointer = activePointers.firstOrNull { it.pointerId == pid } ?: continue
                        handlePointerMove(pointer, event.getX(i), event.getY(i))
                    }
                    return true
                }
                MotionEvent.ACTION_POINTER_UP -> {
                    handlePointerUp(event.getPointerId(actionIndex), cancel = false)
                    return true
                }
                MotionEvent.ACTION_UP -> {
                    handlePointerUp(event.getPointerId(actionIndex), cancel = false)
                    performClick()
                    return true
                }
                MotionEvent.ACTION_CANCEL -> {
                    cancelAllPointers()
                    return true
                }
            }
            return super.onTouchEvent(event)
        }

        fun isShiftPointerHeld(): Boolean = activePointers.any { it.keyView.spec.kind == KeyKind.SHIFT }

        fun render(activeLayout: KeyLayout) {
            cancelAllPointers()
            allKeys.clear()
            letterKeys.clear()
            shiftKeyView = null
            spaceKeyView = null
            rowMeta.clear()
            removeAllViews()
            cachedRowsDirty = true

            val keyH = settings.heightPreset.keyHeightDp
            val numH = settings.heightPreset.numberRowHeightDp

            when (activeLayout) {
                KeyLayout.LETTERS -> {
                    if (settings.numberRowEnabled) {
                        addRow(
                            "1234567890".map { d ->
                                KeySpec(
                                    kind = KeyKind.CHARACTER,
                                    baseLabel = d.toString(),
                                    value = d.toString(),
                                    description = d.toString(),
                                    textSizeSp = 17,
                                )
                            },
                            rowHeightDp = numH,
                            sideSpacerWeight = 0f,
                        )
                    }
                    val showHints = !settings.numberRowEnabled
                    addRow(
                        "qwertyuiop".map { ch ->
                            val extras = TOP_ROW_LONG_PRESS[ch].orEmpty()
                            KeySpec(
                                kind = KeyKind.CHARACTER,
                                baseLabel = ch.toString(),
                                value = ch.toString(),
                                hint = if (showHints) extras.firstOrNull().orEmpty() else "",
                                longPressValues = extras,
                                description = ch.toString(),
                                textSizeSp = 20,
                            )
                        },
                        rowHeightDp = keyH,
                        sideSpacerWeight = 0f,
                        trackLetters = true,
                    )
                    addRow(
                        "asdfghjkl".map { ch ->
                            val extras = CHAR_LONG_PRESS[ch].orEmpty()
                            KeySpec(
                                kind = KeyKind.CHARACTER,
                                baseLabel = ch.toString(),
                                value = ch.toString(),
                                longPressValues = extras,
                                description = ch.toString(),
                                textSizeSp = 20,
                            )
                        },
                        rowHeightDp = keyH,
                        sideSpacerWeight = 0.5f,
                        trackLetters = true,
                    )
                    val row3 = buildList {
                        add(
                            WeightedSpec(
                                1.45f,
                                KeySpec(KeyKind.SHIFT, "⇧", functional = true, description = "Viết hoa", textSizeSp = 18),
                            ),
                        )
                        "zxcvbnm".forEach { ch ->
                            add(
                                WeightedSpec(
                                    1f,
                                    KeySpec(
                                        kind = KeyKind.CHARACTER,
                                        baseLabel = ch.toString(),
                                        value = ch.toString(),
                                        longPressValues = CHAR_LONG_PRESS[ch].orEmpty(),
                                        description = ch.toString(),
                                        textSizeSp = 20,
                                    ),
                                ),
                            )
                        }
                        add(
                            WeightedSpec(
                                1.45f,
                                KeySpec(KeyKind.BACKSPACE, "⌫", functional = true, description = "Xóa", textSizeSp = 17),
                            ),
                        )
                    }
                    addWeightedRow(row3, rowHeightDp = keyH, trackLetters = true)
                    addBottomRow(keyH, lettersLayout = true)
                }
                KeyLayout.SYMBOLS -> {
                    addRow("1234567890".map { ch -> KeySpec(KeyKind.CHARACTER, ch.toString(), textSizeSp = 19) }, keyH, 0f)
                    addRow(
                        listOf("@", "#", "₫", "%", "&", "-", "+", "(", ")", "/").map { s ->
                            KeySpec(
                                kind = KeyKind.CHARACTER,
                                baseLabel = s,
                                longPressValues = SYMBOL_LONG_PRESS[s].orEmpty(),
                                textSizeSp = 19,
                            )
                        },
                        keyH,
                        0f,
                    )
                    addWeightedRow(
                        buildList {
                            add(WeightedSpec(1.45f, KeySpec(KeyKind.CYCLE_SYMBOLS, "=\\<", functional = true, description = "Đổi nhóm ký hiệu", textSizeSp = 14)))
                            listOf("*", "'", "\"", ":", ";", "!", "?").forEach { s ->
                                add(WeightedSpec(1f, KeySpec(KeyKind.CHARACTER, s, longPressValues = SYMBOL_LONG_PRESS[s].orEmpty(), textSizeSp = 19)))
                            }
                            add(WeightedSpec(1.45f, KeySpec(KeyKind.BACKSPACE, "⌫", functional = true, description = "Xóa", textSizeSp = 17)))
                        },
                        keyH,
                    )
                    addBottomRow(keyH, lettersLayout = false)
                }
                KeyLayout.MORE_SYMBOLS -> {
                    addRow(listOf("~", "`", "|", "•", "√", "π", "÷", "×", "¶", "∆").map { KeySpec(KeyKind.CHARACTER, it, textSizeSp = 19) }, keyH, 0f)
                    addRow(listOf("£", "€", "$", "¥", "^", "°", "=", "{", "}", "\\").map { KeySpec(KeyKind.CHARACTER, it, textSizeSp = 19) }, keyH, 0f)
                    addWeightedRow(
                        buildList {
                            add(WeightedSpec(1.45f, KeySpec(KeyKind.CYCLE_SYMBOLS, "123", functional = true, description = "Ký hiệu cơ bản", textSizeSp = 14)))
                            listOf("_", "©", "®", "[", "]", "<", ">").forEach { s ->
                                add(WeightedSpec(1f, KeySpec(KeyKind.CHARACTER, s, textSizeSp = 19)))
                            }
                            add(WeightedSpec(1.45f, KeySpec(KeyKind.BACKSPACE, "⌫", functional = true, description = "Xóa", textSizeSp = 17)))
                        },
                        keyH,
                    )
                    addBottomRow(keyH, lettersLayout = false)
                }
                KeyLayout.NUMBER -> {
                    addRow(listOf("1", "2", "3", "+").map { KeySpec(KeyKind.CHARACTER, it, textSizeSp = 21) }, keyH, 0f)
                    addRow(listOf("4", "5", "6", "-").map { KeySpec(KeyKind.CHARACTER, it, textSizeSp = 21) }, keyH, 0f)
                    addRow(listOf("7", "8", "9", ".").map { KeySpec(KeyKind.CHARACTER, it, textSizeSp = 21) }, keyH, 0f)
                    addWeightedRow(
                        listOf(
                            WeightedSpec(1f, KeySpec(KeyKind.ABC, "ABC", functional = true, description = "Chữ cái", textSizeSp = 15)),
                            WeightedSpec(1f, KeySpec(KeyKind.CHARACTER, "0", longPressValues = listOf("+"), textSizeSp = 21)),
                            WeightedSpec(1f, KeySpec(KeyKind.BACKSPACE, "⌫", functional = true, description = "Xóa", textSizeSp = 17)),
                            WeightedSpec(1f, KeySpec(KeyKind.ENTER, actionLabel, functional = true, accent = true, description = actionDescription, textSizeSp = 15)),
                        ),
                        keyH,
                    )
                }
                KeyLayout.EMOJI -> Unit
            }
            updateShiftVisuals()
            updateSpaceLabel()
        }

        private fun addRow(
            specs: List<KeySpec>,
            rowHeightDp: Int,
            sideSpacerWeight: Float,
            trackLetters: Boolean = false,
        ) {
            val weighted = specs.map { WeightedSpec(1f, it) }
            addWeightedRow(weighted, rowHeightDp, sideSpacerWeight, trackLetters)
        }

        private fun addBottomRow(keyH: Int, lettersLayout: Boolean) {
            val leftSwitch = if (lettersLayout) {
                KeySpec(KeyKind.SYMBOLS, "?123", functional = true, description = "Số và ký hiệu", textSizeSp = 14)
            } else {
                KeySpec(KeyKind.ABC, "ABC", functional = true, description = "Chữ cái", textSizeSp = 14)
            }
            addWeightedRow(
                listOf(
                    WeightedSpec(1.35f, leftSwitch),
                    WeightedSpec(1.05f, KeySpec(KeyKind.EMOJI, "☺", functional = true, description = "Emoji", textSizeSp = 18)),
                    WeightedSpec(0.95f, KeySpec(KeyKind.CHARACTER, ",", longPressValues = listOf(";", ":", "₫", "_"), textSizeSp = 20)),
                    WeightedSpec(
                        3.7f,
                        KeySpec(KeyKind.SPACE, spaceLabelText(), value = " ", functional = false, description = "Dấu cách", textSizeSp = 13),
                    ),
                    WeightedSpec(
                        0.95f,
                        KeySpec(KeyKind.CHARACTER, ".", hint = "?", longPressValues = listOf("?", "!", ",", ";", ":", "'", "\"", "-", "(", ")"), textSizeSp = 20),
                    ),
                    WeightedSpec(
                        1.5f,
                        KeySpec(KeyKind.ENTER, actionLabel, functional = true, accent = true, description = actionDescription, textSizeSp = 15),
                    ),
                ),
                keyH,
            )
        }

        private fun addWeightedRow(
            items: List<WeightedSpec>,
            rowHeightDp: Int,
            sideSpacerWeight: Float = 0f,
            trackLetters: Boolean = false,
        ) {
            val line = LinearLayout(context).apply {
                orientation = HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
            }
            val rowKeys = ArrayList<KeyView>(items.size)
            if (sideSpacerWeight > 0f) {
                line.addView(View(context), LayoutParams(0, 1, sideSpacerWeight))
            }
            val mh = context.dp(2)
            val mv = context.dp(2)
            val hPx = context.dp(rowHeightDp)
            for (entry in items) {
                val kv = KeyView(context, entry.spec)
                when (entry.spec.kind) {
                    KeyKind.SHIFT -> shiftKeyView = kv
                    KeyKind.SPACE -> spaceKeyView = kv
                    KeyKind.CHARACTER -> if (trackLetters) letterKeys.add(kv)
                    else -> Unit
                }
                allKeys.add(kv)
                rowKeys.add(kv)
                line.addView(
                    kv,
                    LayoutParams(0, hPx, entry.weight).apply {
                        setMargins(mh, mv, mh, mv)
                    },
                )
            }
            if (sideSpacerWeight > 0f) {
                line.addView(View(context), LayoutParams(0, 1, sideSpacerWeight))
            }
            rowMeta.add(line to rowKeys)
            addView(line, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        }

        fun updateShiftVisuals() {
            val upper = layout == KeyLayout.LETTERS && shift != ShiftState.OFF
            for (kv in letterKeys) {
                val nextLabel = if (upper) kv.spec.baseLabel.uppercase() else kv.spec.baseLabel
                if (kv.label != nextLabel) {
                    kv.label = nextLabel
                    kv.contentDescription = nextLabel
                    kv.invalidate()
                }
            }
            shiftKeyView?.let { sv ->
                val (glyph, desc) = when (shift) {
                    ShiftState.OFF -> "⇧" to "Viết hoa"
                    ShiftState.ONCE -> "⬆" to "Đang viết hoa một chữ"
                    ShiftState.LOCKED -> "⇪" to "Khóa viết hoa"
                }
                sv.label = glyph
                sv.shiftVisual = shift
                sv.contentDescription = desc
                sv.invalidate()
            }
        }

        fun updateSpaceLabel(gliding: Boolean = false) {
            val sv = spaceKeyView ?: return
            val label = if (gliding) "‹   ›" else spaceLabelText()
            if (sv.label != label) {
                sv.label = label
                sv.invalidate()
            }
        }

        private fun spaceLabelText(): String = when {
            language == "EN" -> "English"
            settings.inputMode == InputMethodMode.VNI -> "Tiếng Việt · VNI"
            else -> "Tiếng Việt"
        }

        private fun ensureRowBoxes(): List<KeyHitTest.RowBox> {
            if (!cachedRowsDirty && cachedRows.isNotEmpty()) return cachedRows
            cachedRows.clear()
            for ((line, keys) in rowMeta) {
                val boxes = keys.mapNotNull { kv ->
                    val index = allKeys.indexOf(kv)
                    if (index < 0 || kv.width <= 0) null
                    else KeyHitTest.KeyBox(
                        index = index,
                        left = line.left + kv.left.toFloat(),
                        top = line.top + kv.top.toFloat(),
                        right = line.left + kv.right.toFloat(),
                        bottom = line.top + kv.bottom.toFloat(),
                    )
                }
                if (boxes.isNotEmpty()) {
                    cachedRows.add(KeyHitTest.RowBox(line.top.toFloat(), line.bottom.toFloat(), boxes))
                }
            }
            cachedRowsDirty = false
            return cachedRows
        }

        private fun handlePointerDown(pointerId: Int, x: Float, y: Float) {
            val keyIndex = KeyHitTest.findNearest(x, y, ensureRowBoxes())
            if (keyIndex < 0 || keyIndex >= allKeys.size) return

            // Rollover commit: any earlier CHARACTER pointer commits cleanly in exact touch order.
            val shiftHeld = isShiftPointerHeld()
            for (existing in activePointers.toList()) {
                val existingSpec = existing.keyView.spec
                if (existingSpec.kind == KeyKind.SHIFT) {
                    existing.typedDuringShiftHold = true
                    continue
                }
                if (existingSpec.kind == KeyKind.CHARACTER && !existing.committedByRollover && !existing.longPressActive) {
                    existing.longPressTask?.let(touchHandler::removeCallbacks)
                    existing.longPressTask = null
                    existing.committedByRollover = true
                    existing.keyView.isKeyPressed = false
                    existing.keyView.invalidate()
                    handleKeySpecCommit(existingSpec)
                }
            }

            val kv = allKeys[keyIndex]
            val now = SystemClock.uptimeMillis()
            val pointer = ActivePointer(
                pointerId = pointerId,
                keyIndex = keyIndex,
                keyView = kv,
                startX = x,
                startY = y,
                lastStepX = x,
                downAt = now,
            )
            activePointers.add(pointer)
            kv.isKeyPressed = true
            kv.invalidate()
            tapHaptic(kv)

            when (kv.spec.kind) {
                KeyKind.SHIFT -> {
                    pointer.shiftStateBeforeHold = shift
                    if (!shiftHeld) {
                        if (shift == ShiftState.OFF) {
                            shift = ShiftState.ONCE
                            lastShiftTapAt = now
                            manualUnshifted = false
                        } else if (shift == ShiftState.ONCE) {
                            if (now - lastShiftTapAt <= CAPS_LOCK_WINDOW_MS) {
                                shift = ShiftState.LOCKED
                                manualUnshifted = false
                            } else {
                                shift = ShiftState.OFF
                                manualUnshifted = true
                            }
                        } else {
                            shift = ShiftState.OFF
                            manualUnshifted = true
                        }
                        updateShiftVisuals()
                    }
                    hideOverlays()
                }
                KeyKind.CHARACTER -> {
                    showKeyPreview(kv)
                    scheduleLongPress(pointer)
                }
                KeyKind.BACKSPACE -> {
                    hideOverlays()
                    scheduleRepeatDelete(pointer)
                }
                else -> hideOverlays()
            }
        }

        private fun handlePointerMove(pointer: ActivePointer, x: Float, y: Float) {
            val kind = pointer.keyView.spec.kind
            if (pointer.longPressActive) {
                updateLongPressSelection(pointer, x)
                return
            }
            if (kind == KeyKind.SPACE) {
                if (!pointer.spaceSwiping && settings.spacebarCursorEnabled && abs(x - pointer.startX) >= context.dpf(16)) {
                    pointer.spaceSwiping = true
                    pointer.lastStepX = x
                    updateSpaceLabel(gliding = true)
                }
                if (pointer.spaceSwiping) {
                    val stepPx = context.dpf(12)
                    val deltaSteps = ((x - pointer.lastStepX) / stepPx).toInt()
                    if (deltaSteps != 0) {
                        pointer.lastStepX += deltaSteps * stepPx
                        tapHaptic(pointer.keyView)
                        actions.moveCursor(deltaSteps)
                    }
                }
                return
            }
            if (kind == KeyKind.BACKSPACE) {
                if (!pointer.backspaceSwiping && settings.backspaceSwipeEnabled && (pointer.startX - x) >= context.dpf(24)) {
                    pointer.repeatDeleteTask?.let(touchHandler::removeCallbacks)
                    pointer.repeatDeleteTask = null
                    pointer.backspaceSwiping = true
                    pointer.lastStepX = x
                    tapHaptic(pointer.keyView)
                    actions.deleteWord()
                } else if (pointer.backspaceSwiping) {
                    val stepPx = context.dpf(32)
                    while (pointer.lastStepX - x >= stepPx) {
                        pointer.lastStepX -= stepPx
                        tapHaptic(pointer.keyView)
                        actions.deleteWord()
                    }
                }
                return
            }
            if (kind == KeyKind.CHARACTER && !pointer.committedByRollover && activePointers.size == 1) {
                val resolved = KeyHitTest.findNearest(x, y, ensureRowBoxes())
                if (resolved >= 0 && resolved != pointer.keyIndex && allKeys[resolved].spec.kind == KeyKind.CHARACTER) {
                    pointer.longPressTask?.let(touchHandler::removeCallbacks)
                    pointer.keyView.isKeyPressed = false
                    pointer.keyView.invalidate()

                    val nextKv = allKeys[resolved]
                    pointer.keyIndex = resolved
                    pointer.keyView = nextKv
                    nextKv.isKeyPressed = true
                    nextKv.invalidate()
                    showKeyPreview(nextKv)
                    scheduleLongPress(pointer)
                }
            }
        }

        private fun handlePointerUp(pointerId: Int, cancel: Boolean) {
            val pointer = activePointers.firstOrNull { it.pointerId == pointerId } ?: return
            activePointers.remove(pointer)
            pointer.longPressTask?.let(touchHandler::removeCallbacks)
            pointer.repeatDeleteTask?.let(touchHandler::removeCallbacks)
            pointer.keyView.isKeyPressed = false
            pointer.keyView.invalidate()

            val spec = pointer.keyView.spec
            if (cancel) {
                if (spec.kind == KeyKind.SPACE && pointer.spaceSwiping) updateSpaceLabel(gliding = false)
                hideOverlays()
                return
            }

            when (spec.kind) {
                KeyKind.SHIFT -> {
                    if (pointer.typedDuringShiftHold && pointer.shiftStateBeforeHold == ShiftState.OFF) {
                        shift = ShiftState.OFF
                        updateShiftVisuals()
                    }
                }
                KeyKind.SPACE -> {
                    if (pointer.spaceSwiping) {
                        updateSpaceLabel(gliding = false)
                    } else {
                        handleKeySpecCommit(spec)
                    }
                }
                KeyKind.BACKSPACE -> {
                    if (!pointer.backspaceSwiping && !pointer.backspaceRepeated) {
                        handleKeySpecCommit(spec)
                    }
                }
                KeyKind.CHARACTER -> {
                    if (pointer.longPressActive) {
                        val choices = spec.longPressValues
                        val chosen = choices.getOrNull(pointer.longPressSelection)
                        hideOverlays()
                        if (chosen != null) {
                            val out = if (layout == KeyLayout.LETTERS && shift != ShiftState.OFF && chosen.length == 1 && chosen[0].isLetter()) {
                                chosen.uppercase()
                            } else {
                                chosen
                            }
                            actions.type(out)
                            if (shift == ShiftState.ONCE && !isShiftPointerHeld()) {
                                shift = ShiftState.OFF
                                manualUnshifted = false
                                updateShiftVisuals()
                            }
                        }
                    } else if (!pointer.committedByRollover) {
                        hideOverlays()
                        handleKeySpecCommit(spec)
                    } else {
                        hideOverlays()
                    }
                }
                else -> {
                    hideOverlays()
                    handleKeySpecCommit(spec)
                }
            }
        }

        private fun cancelAllPointers() {
            for (pointer in activePointers) {
                pointer.longPressTask?.let(touchHandler::removeCallbacks)
                pointer.repeatDeleteTask?.let(touchHandler::removeCallbacks)
                pointer.keyView.isKeyPressed = false
                pointer.keyView.invalidate()
            }
            activePointers.clear()
            updateSpaceLabel(gliding = false)
            hideOverlays()
        }

        private fun scheduleLongPress(pointer: ActivePointer) {
            val options = pointer.keyView.spec.longPressValues
            if (options.isEmpty()) return
            val task = Runnable {
                if (pointer !in activePointers || pointer.committedByRollover) return@Runnable
                pointer.longPressActive = true
                pointer.longPressSelection = 0
                tapHaptic(pointer.keyView)
                keyPreviewBubble.visibility = View.INVISIBLE
                showLongPressStrip(pointer.keyView, options, selectedIdx = 0)
            }
            pointer.longPressTask = task
            touchHandler.postDelayed(task, LONG_PRESS_DELAY_MS)
        }

        private fun scheduleRepeatDelete(pointer: ActivePointer) {
            var ticks = 0
            val task = object : Runnable {
                override fun run() {
                    if (pointer !in activePointers || pointer.backspaceSwiping) return
                    pointer.backspaceRepeated = true
                    tapHaptic(pointer.keyView)
                    ticks++
                    if (ticks <= 12) {
                        actions.delete()
                        touchHandler.postDelayed(this, DELETE_REPEAT_INTERVAL_MS)
                    } else {
                        actions.deleteWord()
                        touchHandler.postDelayed(this, DELETE_WORD_REPEAT_INTERVAL_MS)
                    }
                }
            }
            pointer.repeatDeleteTask = task
            touchHandler.postDelayed(task, DELETE_REPEAT_DELAY_MS)
        }

        private fun showKeyPreview(kv: KeyView) {
            if (!settings.keyPopupEnabled || activePanel != ActivePanel.KEYS) return
            val overlayW = this@ImeKeyboardView.width
            if (overlayW <= 0) return
            val (keyLeft, keyTop) = relativeToOverlay(kv)
            val bubbleW = context.dp(48)
            val bubbleH = context.dp(56)
            val bx = (keyLeft + kv.width * 0.5f - bubbleW * 0.5f)
                .coerceIn(context.dpf(4), (overlayW - bubbleW - context.dp(4)).coerceAtLeast(4).toFloat())
            val by = (keyTop - context.dp(60)).coerceAtLeast(context.dpf(2))
            keyPreviewBubble.text = kv.label
            keyPreviewBubble.translationX = bx
            keyPreviewBubble.translationY = by
            keyPreviewBubble.visibility = View.VISIBLE
        }

        private fun showLongPressStrip(kv: KeyView, options: List<String>, selectedIdx: Int) {
            longPressStrip.removeAllViews()
            val itemW = context.dp(34)
            val itemH = context.dp(40)
            options.forEachIndexed { idx, value ->
                val pill = TextView(context).apply {
                    text = value
                    gravity = Gravity.CENTER
                    textSize = 18f
                    typeface = MediumTypeface
                    val selected = idx == selectedIdx
                    setTextColor(if (selected) theme.accentText else theme.popupText)
                    background = if (selected) context.shape(theme.accentSurface, 8) else null
                }
                longPressStrip.addView(pill, LayoutParams(itemW, itemH))
            }
            longPressStrip.measure(
                MeasureSpec.makeMeasureSpec(this@ImeKeyboardView.width, MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(context.dp(56), MeasureSpec.AT_MOST),
            )
            val stripW = longPressStrip.measuredWidth
            val stripH = longPressStrip.measuredHeight
            val (keyLeft, keyTop) = relativeToOverlay(kv)
            val overlayW = this@ImeKeyboardView.width
            val sx = (keyLeft + kv.width * 0.5f - stripW * 0.5f)
                .coerceIn(context.dpf(6), (overlayW - stripW - context.dp(6)).coerceAtLeast(6).toFloat())
            val sy = (keyTop - stripH - context.dp(6)).coerceAtLeast(context.dpf(2))
            longPressStrip.translationX = sx
            longPressStrip.translationY = sy
            longPressStrip.visibility = View.VISIBLE
        }

        private fun updateLongPressSelection(pointer: ActivePointer, xInKeypad: Float) {
            val options = pointer.keyView.spec.longPressValues
            if (options.isEmpty() || longPressStrip.childCount == 0) return
            val xInOverlay = xInKeypad + left
            val localX = xInOverlay - longPressStrip.translationX - longPressStrip.paddingLeft
            val itemW = context.dpf(34).coerceAtLeast(1f)
            val nextIdx = (localX / itemW).toInt().coerceIn(0, options.lastIndex)
            if (nextIdx == pointer.longPressSelection) return
            pointer.longPressSelection = nextIdx
            for (i in 0 until longPressStrip.childCount) {
                val pill = longPressStrip.getChildAt(i) as? TextView ?: continue
                val selected = i == nextIdx
                pill.setTextColor(if (selected) theme.accentText else theme.popupText)
                pill.background = if (selected) context.shape(theme.accentSurface, 8) else null
            }
        }

        private fun relativeToOverlay(view: View): Pair<Float, Float> {
            var x = 0f
            var y = 0f
            var current: View? = view
            while (current != null && current !== this@ImeKeyboardView) {
                x += current.left.toFloat()
                y += current.top.toFloat()
                current = current.parent as? View
            }
            return x to y
        }
    }

    // --- Sticker Tile & Library Adapter ---

    private inner class StickerTile(private val isSuggestion: Boolean = false) : FrameLayout(context) {
        val image = ImageView(context).apply { pad(3, 3, 3, 3) }
        private var boundId: String? = null
        private var loadedImageId: String? = null
        private var boundFavorite = false
        private var boundSticker: Sticker? = null
        private val badge: TextView = context.copy("GIF", 8, theme.text, bold = true).apply {
            pad(3, 1, 3, 1)
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        private val favoriteBadge: TextView = context.copy("★", 9, theme.accentSurface, bold = true).apply {
            pad(3, 1, 3, 1)
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }

        init {
            isFocusable = true
            addView(image, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
            addView(
                badge,
                LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT, Gravity.BOTTOM or Gravity.END).apply {
                    setMargins(0, 0, context.dp(3), context.dp(3))
                },
            )
            addView(
                favoriteBadge,
                LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT, Gravity.TOP or Gravity.END).apply {
                    setMargins(0, context.dp(3), context.dp(3), 0)
                },
            )
            applyTheme()
            setOnClickListener {
                if (isSuggestion && SystemClock.uptimeMillis() - suggestionsShownAt < SUGGESTION_TAP_GUARD_MS) {
                    return@setOnClickListener
                }
                boundSticker?.let(actions::choose)
            }
            setOnLongClickListener {
                boundSticker?.let(::showPreview)
                true
            }
        }

        fun applyTheme() {
            background = context.pressable(theme.keySurface, 12, dark = !theme.isLight)
            badge.setTextColor(theme.text)
            badge.background = context.shape(theme.functionalSurface, 3)
            favoriteBadge.setTextColor(theme.accentSurface)
            favoriteBadge.background = context.shape(theme.functionalSurface, 3)
        }

        fun bind(sticker: Sticker, loadImage: Boolean = true) {
            boundSticker = sticker
            val stickerChanged = boundId != sticker.id
            if (stickerChanged || boundFavorite != sticker.favorite) {
                contentDescription = stickerLabel(sticker)
                favoriteBadge.visibility = if (sticker.favorite) View.VISIBLE else View.GONE
                if (stickerChanged) {
                    badge.visibility = if (sticker.mime == GIF_MIME) View.VISIBLE else View.GONE
                    boundId = sticker.id
                }
                boundFavorite = sticker.favorite
            }
            if (loadImage) {
                if (loadedImageId != sticker.id) {
                    image.loadThumbnail(store, sticker)
                    loadedImageId = sticker.id
                }
            } else if (loadedImageId != sticker.id && loadedImageId != null) {
                image.clearMedia()
                image.setImageDrawable(null)
                loadedImageId = null
            }
        }

        fun ensureThumbnailLoaded() {
            val sticker = boundSticker ?: return
            if (loadedImageId != sticker.id) {
                image.loadThumbnail(store, sticker)
                loadedImageId = sticker.id
            }
        }
    }

    private inner class LibraryAdapter : BaseAdapter() {
        override fun getCount() = libraryItems.size
        override fun getItem(position: Int) = libraryItems[position]
        override fun getItemId(position: Int) = position.toLong()

        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View =
            ((convertView as? StickerTile) ?: StickerTile()).apply {
                layoutParams = AbsListView.LayoutParams(LayoutParams.MATCH_PARENT, context.dp(64))
                applyTheme()
                bind(getItem(position))
            }
    }

    private companion object {
        const val TAB_RECENT = "@recent"
        const val TAB_FAVORITES = "@favorites"
        const val TAB_ALL = "@all"
        const val TAB_BUILTIN = "@builtin"
        const val CAPS_LOCK_WINDOW_MS = 350L
        const val DELETE_REPEAT_DELAY_MS = 380L
        const val DELETE_REPEAT_INTERVAL_MS = 55L
        const val DELETE_WORD_REPEAT_INTERVAL_MS = 110L
        const val LONG_PRESS_DELAY_MS = 280L
        const val SUGGESTION_TAP_GUARD_MS = 180L
        const val INITIAL_SUGGESTION_PREFETCH = 10

        val TOP_ROW_LONG_PRESS = mapOf(
            'q' to listOf("1"),
            'w' to listOf("2", "ư"),
            'e' to listOf("3", "ê"),
            'r' to listOf("4"),
            't' to listOf("5"),
            'y' to listOf("6"),
            'u' to listOf("7", "ư"),
            'i' to listOf("8"),
            'o' to listOf("9", "ô", "ơ"),
            'p' to listOf("0"),
        )
        val CHAR_LONG_PRESS = mapOf(
            'a' to listOf("â", "ă", "@"),
            's' to listOf("$"),
            'd' to listOf("đ"),
        )
        val SYMBOL_LONG_PRESS = mapOf(
            "₫" to listOf("$", "€", "£", "¥"),
            "-" to listOf("_", "–", "—"),
            "(" to listOf("[", "{", "<"),
            ")" to listOf("]", "}", ">"),
            "/" to listOf("\\"),
            "%" to listOf("‰"),
            "*" to listOf("★", "†"),
            "?" to listOf("¿"),
            "!" to listOf("¡"),
        )

        val EMOJI_CATEGORIES = listOf(
            EmojiCategory(
                "😀", "Biểu cảm",
                listOf(
                    "😀", "😃", "😄", "😁", "😆", "😅", "🤣", "😂", "🙂", "🙃", "😉", "😊", "😇", "🥰",
                    "😍", "🤩", "😘", "😗", "😋", "😛", "😜", "🤪", "😝", "🤑", "🤗", "🤭", "🤫", "🤔",
                    "🤐", "🤨", "😐", "😑", "😶", "😏", "😒", "🙄", "😬", "😌", "😔", "😪", "😴", "😷",
                    "🤒", "😵", "🤯", "🤠", "🥳", "😎", "🤓", "🧐", "😕", "😟", "🙁", "😮", "😯", "😲",
                    "😳", "🥺", "😢", "😭", "😱", "😖", "😣", "😞", "😓", "😩", "😫", "🥱", "😤", "😡",
                    "😠", "🤬", "💀", "💩", "🤡", "👻", "👽", "🤖",
                ),
            ),
            EmojiCategory(
                "👋", "Cử chỉ",
                listOf(
                    "👋", "🤚", "🖐", "✋", "🖖", "👌", "🤌", "🤏", "✌️", "🤞", "🤟", "🤘", "🤙", "👈",
                    "👉", "👆", "👇", "☝️", "👍", "👎", "✊", "👊", "🤛", "🤜", "👏", "🙌", "👐", "🤲",
                    "🤝", "🙏", "✍️", "💅", "💪", "🙇", "🙋", "🤦", "🤷", "💃", "🕺", "🫂", "👀", "🫶",
                ),
            ),
            EmojiCategory(
                "❤️", "Biểu tượng",
                listOf(
                    "❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "🤎", "💔", "❣️", "💕", "💞", "💓",
                    "💗", "💖", "💘", "💝", "💟", "✨", "⭐", "🌟", "💫", "🔥", "💥", "💢", "💦", "💨",
                    "💤", "🎵", "🎶", "💯", "✅", "❌", "❓", "❗", "⚠️", "♻️", "🔔", "💌", "💐", "🫶",
                ),
            ),
            EmojiCategory(
                "🍜", "Ăn uống",
                listOf(
                    "🍜", "🍲", "🍚", "🍙", "🍣", "🥟", "🍤", "🍗", "🍖", "🍔", "🍟", "🍕", "🌭", "🥪",
                    "🌮", "🥗", "🍿", "🥐", "🍞", "🥖", "🧀", "🍳", "🥓", "🥞", "🍰", "🎂", "🧁", "🍩",
                    "🍪", "🍫", "🍬", "🍭", "🍨", "🍦", "☕", "🍵", "🧋", "🥤", "🍺", "🍻", "🥂", "🍷",
                ),
            ),
            EmojiCategory(
                "🎉", "Vui chơi",
                listOf(
                    "🎉", "🎊", "🎈", "🎁", "🎆", "🎇", "🧧", "🏮", "🏆", "🥇", "⚽", "🏀", "🎮", "🎲",
                    "🎧", "🎤", "📸", "✈️", "🚗", "🛵", "🚀", "🌙", "☀️", "⛅", "🌧", "🌈", "🌸", "🌹",
                    "🌺", "🌻", "🍀", "🐱", "🐶", "🐰", "🐻", "🐼", "🐸", "🦆", "🦊", "🐧", "🐣", "🦋",
                ),
            ),
        )

        fun blendColor(base: Int, overlay: Int, ratio: Float): Int {
            val inv = 1f - ratio
            val r = (Color.red(base) * inv + Color.red(overlay) * ratio).toInt().coerceIn(0, 255)
            val g = (Color.green(base) * inv + Color.green(overlay) * ratio).toInt().coerceIn(0, 255)
            val b = (Color.blue(base) * inv + Color.blue(overlay) * ratio).toInt().coerceIn(0, 255)
            return Color.rgb(r, g, b)
        }
    }
}
