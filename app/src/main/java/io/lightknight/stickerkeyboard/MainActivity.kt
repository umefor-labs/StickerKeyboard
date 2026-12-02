package io.lightknight.stickerkeyboard

import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.Editable
import android.text.InputFilter
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputConnectionWrapper
import android.view.inputmethod.InputContentInfo
import android.view.inputmethod.InputMethodManager
import android.widget.AbsListView
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.GridView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import com.bumptech.glide.Glide

internal class MainActivity : ComponentActivity() {
    private val store by lazy { StickerStore.get(this) }
    private val inputMethods by lazy { getSystemService(InputMethodManager::class.java) }
    private val preferences by lazy { getSharedPreferences(PREFERENCES, MODE_PRIVATE) }
    private lateinit var libraryRows: LinearLayout
    private lateinit var libraryCount: TextView
    private lateinit var searchInput: EditText
    private lateinit var zipButton: View
    private lateinit var folderButton: View
    private lateinit var builtInButton: TextView
    private lateinit var installationStatus: TextView
    private lateinit var attachment: ImageView
    private lateinit var attachmentLabel: TextView
    private lateinit var themeGridContainer: LinearLayout
    private lateinit var settingsContainer: LinearLayout
    private var attachedContent: InputContentInfo? = null
    private var importingBatch = false
    private var currentLibrary = StickerLibrary()
    private var searchQuery = ""
    private var visibleLimit = INITIAL_VISIBLE_ROWS

    private val selectSticker = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) addSticker(uri)
    }

    private val selectZip = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) addZip(uri)
    }

    private val selectFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) addFolder(uri)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = true
            isAppearanceLightNavigationBars = true
        }
        val page = column().apply {
            pad(20, 18, 20, 20)
            isFocusableInTouchMode = true
            addView(header())
            addView(setupCard(), spaced(20))
            addView(demoCard(), spaced(12))
            addView(themeCard(), spaced(12))
            addView(settingsCard(), spaced(12))
            addView(libraryCard(), spaced(12))
        }
        val scroll = ScrollView(this).apply {
            setBackgroundColor(Paper)
            isFillViewport = true
            clipToPadding = false
            addView(page)
        }
        ViewCompat.setOnApplyWindowInsetsListener(scroll) { view, info ->
            val insets = info.getInsets(WindowInsetsCompat.Type.systemBars() or
                WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(insets.left, insets.top, insets.right, insets.bottom)
            info
        }
        setContentView(scroll)
        page.requestFocus()
        showImportedIntent(intent)
    }

    override fun onResume() {
        super.onResume()
        installationStatus.text = when {
            Settings.Secure.getString(contentResolver, Settings.Secure.DEFAULT_INPUT_METHOD)
                ?.startsWith("$packageName/") == true -> "Sticker Keyboard đang được chọn"
            inputMethods.enabledInputMethodList.any { it.packageName == packageName } ->
                "Đã bật. Hãy chọn Sticker Keyboard để bắt đầu."
            else -> "Bật bàn phím trong cài đặt Android trước khi chọn."
        }
        refreshThemeGrid()
        refreshSettingsCard()
        refreshLibrary()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        showImportedIntent(intent)
    }

    override fun onDestroy() {
        if (::attachment.isInitialized) attachment.clearMedia()
        attachedContent?.releasePermission()
        super.onDestroy()
    }

    private fun header(): View = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        val icon = ImageView(this@MainActivity).apply {
            setImageResource(R.drawable.ic_sticker_keyboard)
            background = shape(Forest, 16)
            clipToOutline = true
        }
        addView(icon, LinearLayout.LayoutParams(dp(53), dp(53)).apply { marginEnd = dp(13) })
        addView(column().apply {
            addView(copy("Sticker Keyboard", 29, Ink, bold = true).apply {
                typeface = Typeface.create("sans-serif-black", Typeface.NORMAL)
                letterSpacing = -0.035f
            })
            val version = runCatching {
                packageManager.getPackageInfo(packageName, 0).versionName
            }.getOrNull().orEmpty()
            val subtitle = if (version.isNotEmpty()) {
                "Bàn phím tiếng Việt · Sticker, GIF và WebP · v$version"
            } else {
                "Bàn phím tiếng Việt · Sticker, GIF và WebP"
            }
            addView(copy(subtitle, 13, Muted))
        }, LinearLayout.LayoutParams(0, WRAP, 1f))
    }

    private fun setupCard(): View = column().apply {
        background = shape(Forest, 22)
        pad(16, 14, 16, 14)
        addView(copy("Thiết lập bàn phím", 19, White, bold = true))
        installationStatus = copy("", 13, Sage)
        addView(installationStatus, spaced(4))
        val actions = LinearLayout(this@MainActivity).apply {
            addView(control("Bật bàn phím", Ink, Sage) {
                startActivity(Intent(Settings.ACTION_INPUT_METHOD_SETTINGS))
            }, LinearLayout.LayoutParams(0, WRAP, 1f).apply { marginEnd = dp(8) })
            addView(control("Chọn bàn phím", White, 0xFF4D6B5D.toInt(), dark = true) {
                inputMethods.showInputMethodPicker()
            }, LinearLayout.LayoutParams(0, WRAP, 1f))
        }
        addView(actions, spaced(12))
    }

    private fun demoCard(): View = card().apply {
        addView(copy("Thử bàn phím", 19, Ink, bold = true))
        addView(copy("Gõ “cảm ơn” hoặc thử emoji 😂.", 13, Muted), spaced(3))
        val editor = DemoEditor().apply {
            hint = "Nhập tin nhắn thử"
            inputType = InputType.TYPE_CLASS_TEXT or
                InputType.TYPE_TEXT_FLAG_MULTI_LINE or
                InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            imeOptions = EditorInfo.IME_FLAG_NO_ENTER_ACTION
            minLines = 2
            maxLines = 4
            gravity = Gravity.TOP
            isSaveEnabled = false
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            setTextColor(Ink)
            setHintTextColor(Muted)
            setTextSize(16f)
            background = shape(Paper, 12)
            pad(13, 10, 13, 10)
        }
        addView(editor, spaced(8))
        attachmentLabel = copy("", 13, Muted).apply { visibility = View.GONE }
        attachment = ImageView(this@MainActivity).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            visibility = View.GONE
        }
        addView(attachmentLabel, spaced(8))
        addView(attachment, LinearLayout.LayoutParams(FILL, dp(126)))
    }

    private fun libraryCard(): View = card().apply {
        addView(copy("Thư viện sticker", 19, Ink, bold = true))
        libraryCount = copy("", 13, Muted)
        addView(libraryCount, spaced(3))
        addView(LinearLayout(this@MainActivity).apply {
            zipButton = control("Nhập tệp ZIP", Ink, Sage) {
                selectZip.launch(arrayOf("application/zip", "application/x-zip-compressed", "application/octet-stream"))
            }
            addView(zipButton, LinearLayout.LayoutParams(0, WRAP, 1f).apply { marginEnd = dp(8) })
            folderButton = control("Nhập thư mục", Ink, Paper) { selectFolder.launch(null) }
            addView(folderButton, LinearLayout.LayoutParams(0, WRAP, 1f))
        }, spaced(9))
        addView(control("Thêm ảnh lẻ (PNG, GIF, WebP)", Ink, Paper) {
            selectSticker.launch(arrayOf(PNG_MIME, GIF_MIME, WEBP_MIME))
        }, spaced(6))
        builtInButton = control("Xem bộ mặc định", Ink, Paper) {
            showBuiltInPacksDialog(currentLibrary.builtInPacks)
        }
        addView(builtInButton, spaced(6))
        addView(control("Bản quyền & Ghi công sticker", Ink, Paper) {
            showLicensesDialog()
        }, spaced(6))
        searchInput = formEdit("Tìm bộ, tên sticker hoặc từ khóa…", "", 80).apply {
            visibility = View.GONE
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
                override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
                override fun afterTextChanged(s: Editable?) {
                    val nextQuery = s?.toString().orEmpty()
                    if (nextQuery != searchQuery) {
                        searchQuery = nextQuery
                        visibleLimit = INITIAL_VISIBLE_ROWS
                        renderLibrary(currentLibrary)
                    }
                }
            })
        }
        addView(searchInput, spaced(8))
        libraryRows = column()
        addView(libraryRows, spaced(8))
    }

    private fun themeCard(): View = card().apply {
        addView(copy("Giao diện bàn phím", 19, Ink, bold = true))
        addView(copy("Chọn bảng màu (đổi trực tiếp cả thanh điều hướng).", 13, Muted), spaced(3))
        themeGridContainer = column()
        addView(themeGridContainer, spaced(10))
        refreshThemeGrid()
    }

    private fun refreshThemeGrid() {
        if (!::themeGridContainer.isInitialized) return
        themeGridContainer.removeAllViews()
        val currentId = KeyboardThemes.byId(preferences.getString(PREF_THEME, KeyboardThemes.DEFAULT_ID)).id
        val pairs = KeyboardThemes.all.chunked(2)
        for (pair in pairs) {
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            for (theme in pair) {
                val selected = theme.id == currentId
                val item = column().apply {
                    pad(10, 10, 10, 10)
                    background = GradientDrawable().apply {
                        setColor(theme.background)
                        cornerRadius = dpf(14)
                        if (selected) setStroke(dp(2), if (theme.isLight) Forest else theme.accentSurface)
                        else setStroke(dp(1), theme.keyBorder)
                    }
                    isFocusable = true
                    contentDescription = "Giao diện ${theme.name}"
                    setOnClickListener {
                        preferences.edit().putString(PREF_THEME, theme.id).apply()
                        refreshThemeGrid()
                    }
                    // Mini keyboard preview
                    val keyRow = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.HORIZONTAL }
                    repeat(3) {
                        keyRow.addView(
                            View(this@MainActivity).apply {
                                background = GradientDrawable().apply {
                                    setColor(theme.keySurface)
                                    cornerRadius = dpf(4)
                                }
                            },
                            LinearLayout.LayoutParams(0, dp(12), 1f).apply { marginEnd = dp(3) },
                        )
                    }
                    keyRow.addView(
                        View(this@MainActivity).apply {
                            background = GradientDrawable().apply {
                                setColor(theme.accentSurface)
                                cornerRadius = dpf(4)
                            }
                        },
                        LinearLayout.LayoutParams(0, dp(12), 1.3f),
                    )
                    addView(keyRow, LinearLayout.LayoutParams(FILL, dp(12)))
                    val badge = if (selected) "✓ ${theme.name}" else theme.name
                    addView(
                        copy(badge, 13, theme.text, bold = true).apply { maxLines = 1 },
                        spaced(7),
                    )
                    addView(copy(if (theme.isLight) "Nền sáng" else "Nền tối", 11, theme.secondaryText))
                }
                row.addView(
                    item,
                    LinearLayout.LayoutParams(0, WRAP, 1f).apply {
                        setMargins(dp(3), dp(3), dp(3), dp(3))
                    },
                )
            }
            if (pair.size == 1) row.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
            themeGridContainer.addView(row)
        }
    }

    private fun settingsCard(): View = card().apply {
        addView(copy("Cài đặt bộ gõ", 19, Ink, bold = true))
        addView(copy("Tinh chỉnh kiểu gõ tiếng Việt, hàng phím và thao tác Gboard.", 13, Muted), spaced(3))
        settingsContainer = column()
        addView(settingsContainer, spaced(8))
        refreshSettingsCard()
        addView(copy("Gợi ý và bộ nhớ tạm hoạt động cục bộ trên thiết bị, không lưu nội dung gõ.", 13, Muted), spaced(6))
    }

    private fun refreshSettingsCard() {
        if (!::settingsContainer.isInitialized) return
        settingsContainer.removeAllViews()
        val current = KeyboardSettings.load(preferences)

        settingsContainer.addView(copy("Kiểu gõ tiếng Việt", 13, Muted), spaced(6))
        settingsContainer.addView(
            segmentedRow(
                InputMethodMode.entries.map { it.id to it.label },
                current.inputMode.id,
            ) { id ->
                preferences.edit().putString(PREF_INPUT_MODE, id).apply()
                refreshSettingsCard()
            },
            spaced(4),
        )

        settingsContainer.addView(copy("Chiều cao bàn phím", 13, Muted), spaced(10))
        settingsContainer.addView(
            segmentedRow(
                KeyboardHeightPreset.entries.map { it.id to it.label },
                current.heightPreset.id,
            ) { id ->
                preferences.edit().putString(PREF_HEIGHT, id).apply()
                refreshSettingsCard()
            },
            spaced(4),
        )

        settingsContainer.addView(copy("Đệm đáy tránh thanh điều hướng", 13, Muted), spaced(10))
        settingsContainer.addView(
            segmentedRow(
                BottomPaddingMode.entries.map { it.id to it.label },
                current.bottomPaddingMode.id,
            ) { id ->
                preferences.edit().putString(PREF_BOTTOM_PADDING, id).apply()
                refreshSettingsCard()
            },
            spaced(4),
        )

        val toggles = listOf(
            Triple(PREF_SUGGESTIONS, "Gợi ý sticker khi gõ", current.suggestionsEnabled),
            Triple(PREF_MODERN_TONE, "Đặt dấu kiểu mới (hoà, khoẻ, thuý)", current.modernTonePlacement),
            Triple(PREF_NUMBER_ROW, "Hiển thị hàng phím số (1–0)", current.numberRowEnabled),
            Triple(PREF_KEY_BORDERS, "Hiển thị viền phím", current.keyBordersEnabled),
            Triple(PREF_KEY_POPUP, "Xem trước phím khi bấm", current.keyPopupEnabled),
            Triple(PREF_HAPTIC, "Rung nhẹ khi bấm phím", current.hapticEnabled),
            Triple(PREF_AUTO_CAP, "Tự viết hoa đầu câu", current.autoCapEnabled),
            Triple(PREF_DOUBLE_SPACE_PERIOD, "Chạm đúp dấu cách thêm dấu chấm (. )", current.doubleSpacePeriodEnabled),
            Triple(PREF_SPACEBAR_CURSOR, "Trượt dấu cách di chuyển con trỏ", current.spacebarCursorEnabled),
            Triple(PREF_BACKSPACE_SWIPE, "Vuốt phím Xóa để xóa cả từ", current.backspaceSwipeEnabled),
        )
        for ((prefKey, title, value) in toggles) {
            settingsContainer.addView(
                Switch(this).apply {
                    text = title
                    textSize = 14f
                    setTextColor(Ink)
                    minHeight = dp(48)
                    isChecked = value
                    setOnCheckedChangeListener { _, checked ->
                        preferences.edit().putBoolean(prefKey, checked).apply()
                    }
                },
                LinearLayout.LayoutParams(FILL, WRAP),
            )
        }
    }

    private fun segmentedRow(
        options: List<Pair<String, String>>,
        selectedId: String,
        onSelect: (String) -> Unit,
    ): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        options.forEachIndexed { idx, (id, label) ->
            val selected = id == selectedId
            val button = control(
                label,
                if (selected) White else Ink,
                if (selected) Forest else Paper,
                dark = selected,
                size = 13,
            ) { onSelect(id) }.apply {
                minHeight = dp(48)
            }
            addView(
                button,
                LinearLayout.LayoutParams(0, WRAP, 1f).apply {
                    if (idx < options.lastIndex) marginEnd = dp(6)
                },
            )
        }
    }

    private fun addSticker(uri: Uri) {
        libraryCount.text = "Đang đọc ảnh…"
        importStickerInBackground(this, uri, autoTagFromName = true) { result ->
            result.onSuccess { refreshLibrary(it) }.onFailure {
                toast(it.importMessage())
                refreshLibrary()
            }
        }
    }

    private fun addZip(uri: Uri) = runBatchImport(
        startLabel = "Đang đọc tệp ZIP…",
        emptyMessage = "Tệp ZIP chưa có ảnh PNG, GIF hoặc WebP.",
    ) { onProgress ->
        ZipStickerImporter(contentResolver, store).importZip(uri, onProgress)
    }

    private fun addFolder(uri: Uri) = runBatchImport(
        startLabel = "Đang nhập sticker từ thư mục…",
        emptyMessage = "Thư mục chưa có ảnh PNG, GIF hoặc WebP.",
    ) { onProgress ->
        FolderStickerImporter(contentResolver, store).importTree(uri, onProgress)
    }

    private fun runBatchImport(
        startLabel: String,
        emptyMessage: String,
        task: ((ImportProgress) -> Unit) -> FolderImportResult,
    ) {
        if (importingBatch) return
        importingBatch = true
        setBatchButtonsEnabled(false)
        libraryCount.text = startLabel
        StickerStore.io.execute {
            val result = runCatching {
                task { progress ->
                    runOnUiThread {
                        if (isDestroyed || isFinishing || !importingBatch) return@runOnUiThread
                        val packPart = if (progress.currentPack.isNotEmpty()) "${progress.currentPack} · " else ""
                        libraryCount.text = "Đang nhập: $packPart${progress.packs} bộ · ${progress.processed} ảnh…"
                    }
                }
            }
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                importingBatch = false
                setBatchButtonsEnabled(true)
                result.onSuccess { summary ->
                    val message = when {
                        summary.added > 0 && summary.updatedTerms > 0 ->
                            "Đã thêm ${summary.added} sticker vào ${summary.packs} bộ (cập nhật từ khóa ${summary.updatedTerms} ảnh)."
                        summary.added > 0 -> "Đã thêm ${summary.added} sticker vào ${summary.packs} bộ."
                        summary.updatedTerms > 0 -> {
                            val packPart = if (summary.tagPacksMatched > 0) " (${summary.tagPacksMatched} bộ)" else ""
                            "Đã cập nhật từ khóa gợi ý cho ${summary.updatedTerms} sticker$packPart."
                        }
                        summary.tagPacksRead > 0 && summary.alreadyTagged > 0 ->
                            "Các sticker khớp đã có đủ từ khóa gợi ý (${summary.alreadyTagged} ảnh / ${summary.tagPacksMatched} bộ)."
                        summary.tagPacksRead > 0 && summary.tagPacksMatched == 0 ->
                            "Đã đọc ${summary.tagPacksRead} tệp tags.json nhưng chưa có bộ nào trùng tên trong thư viện."
                        summary.tagPacksRead > 0 ->
                            "Khớp ${summary.tagPacksMatched}/${summary.tagPacksRead} bộ từ tags.json nhưng tên ảnh không khớp."
                        summary.duplicates > 0 -> "Các sticker đã có trong thư viện."
                        summary.skipped > 0 -> "Không đọc được ảnh."
                        else -> emptyMessage
                    }
                    val skipped = if (summary.added + summary.duplicates > 0 && summary.skipped > 0)
                        " Bỏ qua ${summary.skipped} ảnh lỗi." else ""
                    toast(message + skipped)
                }.onFailure { toast(it.importMessage()) }
                refreshLibrary()
            }
        }
    }

    private fun setBatchButtonsEnabled(enabled: Boolean) {
        val alpha = if (enabled) 1f else .6f
        zipButton.isEnabled = enabled
        zipButton.alpha = alpha
        folderButton.isEnabled = enabled
        folderButton.alpha = alpha
    }

    private fun refreshLibrary(openId: String? = null) {
        StickerStore.io.execute {
            val result = runCatching { store.library() }
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                result.onSuccess { library ->
                    renderLibrary(library)
                    if (openId != null) library.stickers.firstOrNull { it.id == openId }?.let(::showDetail)
                }.onFailure {
                    libraryCount.text = "Không đọc được thư viện."
                }
            }
        }
    }

    private fun renderLibrary(library: StickerLibrary) {
        currentLibrary = library
        if (::builtInButton.isInitialized) {
            builtInButton.text = "Xem ${library.builtInPacks.size} bộ sticker mặc định (${library.builtIns.size} ảnh)"
        }
        if (!importingBatch) {
            libraryCount.text = if (library.stickers.isEmpty()) {
                "Sẵn sàng ${library.builtIns.size} sticker mặc định (${library.builtInPacks.size} bộ) · Có thể nhập thêm ZIP hoặc thư mục"
            } else {
                "${library.stickers.size} sticker tự nhập (${library.packs.size} bộ) · ${library.builtIns.size} mặc định (${library.builtInPacks.size} bộ)"
            }
        }
        for (index in 0 until libraryRows.childCount) {
            (libraryRows.getChildAt(index) as? LinearLayout)?.let { row ->
                (row.getChildAt(0) as? ImageView)?.clearMedia()
            }
        }
        libraryRows.removeAllViews()
        if (library.stickers.isEmpty()) {
            searchInput.visibility = View.GONE
            visibleLimit = INITIAL_VISIBLE_ROWS
            if (searchQuery.isNotEmpty()) {
                searchQuery = ""
                searchInput.setText("")
            }
            libraryRows.addView(copy("Nhập tệp ZIP, chọn thư mục bộ ảnh hoặc thêm từng PNG, GIF, WebP.", 13, Muted).apply {
                pad(0, 2, 0, 3)
            })
            return
        }
        searchInput.visibility = View.VISIBLE
        val items: List<Any> = if (searchQuery.isBlank()) {
            library.packs + library.looseStickers()
        } else {
            val matches = library.search(searchQuery)
            matches.packs + matches.stickers
        }
        if (searchQuery.isNotBlank() && items.isEmpty()) {
            libraryRows.addView(copy("Không tìm thấy sticker khớp “${searchQuery.trim()}”.", 13, Muted).apply {
                pad(0, 2, 0, 3)
            })
            return
        }
        val shown = items.take(visibleLimit)
        for (item in shown) {
            when (item) {
                is StickerPack -> libraryRows.addView(
                    libraryRow(item.stickers.first(), item.name, "${item.stickers.size} sticker") {
                        showPack(item)
                    },
                    spaced(5),
                )
                is Sticker -> addStickerListRow(item)
            }
        }
        val remaining = items.size - shown.size
        if (remaining > 0) {
            libraryRows.addView(control("Xem thêm (còn $remaining mục)", Ink, Paper) {
                visibleLimit += VISIBLE_INCREMENT
                renderLibrary(currentLibrary)
            }, spaced(8))
        }
    }

    private fun addStickerListRow(sticker: Sticker) {
        val title = if (sticker.favorite) "★ ${sticker.name}" else sticker.name
        val terms = sticker.terms.joinToString(" · ").ifEmpty { "Chưa gắn từ khóa" }
        libraryRows.addView(libraryRow(sticker, title, terms) { showDetail(sticker) }, spaced(5))
    }

    private fun libraryRow(sticker: Sticker, name: String, subtitle: String, action: () -> Unit): View =
        LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            background = pressable(Paper, 12)
            isFocusable = true
            pad(8, 3, 10, 3)
            setOnClickListener { action() }
            val thumbnail = ImageView(this@MainActivity).apply { loadThumbnail(store, sticker) }
            addView(thumbnail, LinearLayout.LayoutParams(dp(48), dp(48)).apply { marginEnd = dp(10) })
            addView(column().apply {
                addView(copy(name, 15, Ink, bold = true).apply { maxLines = 1 })
                addView(copy(subtitle, 12, Muted).apply { maxLines = 1 })
            }, LinearLayout.LayoutParams(0, WRAP, 1f))
            addView(copy("›", 23, Muted))
        }

    private fun showBuiltInPacksDialog(packs: List<StickerPack>) {
        if (packs.isEmpty()) {
            toast("Chưa có bộ mặc định.")
            return
        }
        val listColumn = column().apply { pad(12, 8, 12, 8) }
        val scroll = ScrollView(this).apply { addView(listColumn) }
        val dialog = AlertDialog.Builder(this)
            .setTitle("Bộ sticker mặc định (${packs.size} bộ)")
            .setView(scroll)
            .setNegativeButton("Đóng", null)
            .create()
        for (pack in packs) {
            val cover = pack.stickers.firstOrNull() ?: continue
            listColumn.addView(
                libraryRow(cover, pack.name, "${pack.stickers.size} sticker") {
                    dialog.dismiss()
                    showPack(pack, editable = false)
                },
                spaced(5),
            )
        }
        dialog.setOnDismissListener {
            for (i in 0 until listColumn.childCount) {
                (listColumn.getChildAt(i) as? LinearLayout)?.let { row ->
                    (row.getChildAt(0) as? ImageView)?.clearMedia()
                }
            }
        }
        dialog.show()
    }

    private fun showLicensesDialog() {
        val body = copy(store.licensesText(), 13, Ink).apply {
            pad(16, 12, 16, 12)
            setTextIsSelectable(true)
        }
        val scroll = ScrollView(this).apply { addView(body) }
        AlertDialog.Builder(this)
            .setTitle("Bản quyền & Ghi công")
            .setView(scroll)
            .setNegativeButton("Đóng", null)
            .show()
    }

    private fun showPack(pack: StickerPack, editable: Boolean = true) {
        val cells = object : ArrayAdapter<Sticker>(this, 0, pack.stickers) {
            override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
                val sticker = checkNotNull(getItem(position))
                return ((convertView as? ImageView) ?: ImageView(context).apply {
                    layoutParams = AbsListView.LayoutParams(FILL, dp(74))
                    background = shape(Paper, 10)
                    pad(5, 5, 5, 5)
                }).apply {
                    contentDescription = stickerLabel(sticker)
                    loadThumbnail(store, sticker)
                }
            }
        }
        val grid = GridView(this).apply {
            numColumns = GridView.AUTO_FIT
            columnWidth = dp(64)
            horizontalSpacing = dp(4)
            verticalSpacing = dp(4)
            stretchMode = GridView.STRETCH_COLUMN_WIDTH
            pad(12, 4, 12, 4)
            adapter = cells
        }
        var dialog: AlertDialog? = null
        val sheet = column().apply {
            if (editable) {
                val packActions = LinearLayout(this@MainActivity).apply {
                    orientation = LinearLayout.HORIZONTAL
                    pad(12, 4, 12, 8)
                    addView(control("Đổi tên", Ink, Paper, size = 12) {
                        dialog?.dismiss()
                        promptRenamePack(pack)
                    }.apply { pad(4, 0, 4, 0) }, LinearLayout.LayoutParams(0, WRAP, 1f).apply { marginEnd = dp(6) })
                    addView(control("Gắn từ khóa", Ink, Sage, size = 12) {
                        dialog?.dismiss()
                        promptTagPack(pack)
                    }.apply { pad(4, 0, 4, 0) }, LinearLayout.LayoutParams(0, WRAP, 1.2f).apply { marginEnd = dp(6) })
                    addView(control("Xóa bộ", Ink, Paper, size = 12) {
                        dialog?.dismiss()
                        confirmDeletePack(pack)
                    }.apply { pad(4, 0, 4, 0) }, LinearLayout.LayoutParams(0, WRAP, 1f))
                }
                addView(packActions)
            }
            val height = minOf(320, (resources.configuration.screenHeightDp / 2).coerceAtLeast(120))
            addView(grid, LinearLayout.LayoutParams(FILL, dp(height)))
        }
        dialog = AlertDialog.Builder(this).setTitle(pack.name).setView(sheet)
            .setNegativeButton("Đóng", null).create()
        grid.setOnItemClickListener { _, _, position, _ ->
            dialog.dismiss()
            showDetail(pack.stickers[position], editable = editable)
        }
        dialog.setOnDismissListener {
            for (i in 0 until grid.childCount) (grid.getChildAt(i) as? ImageView)?.clearMedia()
        }
        dialog.show()
    }

    private fun promptRenamePack(pack: StickerPack) {
        val input = formEdit("Tên bộ sticker", pack.name, 80)
        val container = column().apply {
            pad(16, 8, 16, 4)
            addView(input)
        }
        AlertDialog.Builder(this)
            .setTitle("Đổi tên bộ")
            .setView(container)
            .setNegativeButton("Hủy", null)
            .setPositiveButton("Lưu") { _, _ ->
                changeLibrary { store.renamePack(pack.id, input.text.toString()) }
            }
            .show()
    }

    private fun promptTagPack(pack: StickerPack) {
        val input = formEdit("Ví dụ: văn phòng, đi làm, 😂", "", 480)
        val container = column().apply {
            pad(16, 8, 16, 4)
            addView(copy("Thêm từ khóa hoặc emoji (cách nhau bằng dấu phẩy) cho toàn bộ ${pack.stickers.size} sticker trong bộ:", 13, Muted))
            addView(input, spaced(8))
        }
        AlertDialog.Builder(this)
            .setTitle("Gắn từ khóa cho bộ")
            .setView(container)
            .setNegativeButton("Hủy", null)
            .setPositiveButton("Thêm") { _, _ ->
                val terms = parseTermsInput(input.text.toString())
                if (terms.isEmpty()) return@setPositiveButton
                StickerStore.io.execute {
                    val count = runCatching { store.addTermsToPack(pack.id, terms) }.getOrNull()
                    runOnUiThread {
                        if (isDestroyed || isFinishing) return@runOnUiThread
                        if (count == null) toast("Không cập nhật được thư viện.")
                        else toast("Đã gắn từ khóa cho $count sticker.")
                        refreshLibrary()
                    }
                }
            }
            .show()
    }

    private fun confirmDeletePack(pack: StickerPack) {
        AlertDialog.Builder(this)
            .setTitle("Xóa bộ “${pack.name}”?")
            .setMessage("Sẽ xóa bộ và các sticker chỉ thuộc bộ này. Ảnh đang nằm trong bộ khác sẽ được giữ lại.")
            .setNegativeButton("Hủy", null)
            .setPositiveButton("Xóa") { _, _ -> changeLibrary { store.deletePack(pack.id) } }
            .show()
    }

    private fun showDetail(sticker: Sticker, editable: Boolean = !sticker.asset) {
        val image = ImageView(this).apply {
            contentDescription = stickerLabel(sticker)
            background = shape(Paper, 12)
            pad(6, 6, 6, 6)
        }
        val title = formEdit("Tên sticker", sticker.name, 80).apply {
            isEnabled = editable
        }
        val keywords = formEdit("Ví dụ: cảm ơn, 🙏", sticker.terms.joinToString(", "), 480).apply {
            isEnabled = editable
        }
        val favoriteSwitch = Switch(this).apply {
            text = "Đánh dấu yêu thích"
            textSize = 15f
            setTextColor(Ink)
            minHeight = dp(48)
            isChecked = sticker.favorite
        }
        val form = column().apply {
            pad(16, 4, 16, 4)
            isFocusableInTouchMode = true
            addView(image, LinearLayout.LayoutParams(FILL, dp(152)))
            addView(copy("Tên sticker", 13, Muted), spaced(10))
            addView(title, spaced(2))
            addView(copy("Từ khóa hoặc emoji, cách nhau bằng dấu phẩy", 13, Muted), spaced(10))
            addView(keywords, spaced(2))
            addView(favoriteSwitch, spaced(8))
        }
        val scroll = ScrollView(this).apply { addView(form) }
        val builder = AlertDialog.Builder(this)
            .setTitle(if (editable) "Chỉnh sticker" else "Sticker mặc định")
            .setView(scroll)
            .setPositiveButton("Lưu") { _, _ ->
                val favorite = favoriteSwitch.isChecked
                if (editable) {
                    val terms = parseTermsInput(keywords.text.toString())
                    changeLibrary {
                        store.update(sticker, title.text.toString(), terms)
                        store.setFavorite(sticker.id, favorite)
                    }
                } else {
                    changeLibrary { store.setFavorite(sticker.id, favorite) }
                }
            }
            .setNegativeButton("Đóng", null)
        if (editable) {
            builder.setNeutralButton("Xóa") { _, _ -> confirmDelete(sticker) }
        }
        val dialog = builder.create()
        dialog.setOnDismissListener { image.clearMedia() }
        dialog.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN)
        dialog.show()
        form.requestFocus()
        image.loadPreview(store, sticker)
    }

    private fun showImportedIntent(intent: Intent) {
        if (intent.action != ACTION_SHOW_STICKER) return
        val id = intent.getStringExtra(EXTRA_STICKER_ID)
        intent.removeExtra(EXTRA_STICKER_ID)
        if (id != null && id.matches(Regex("[a-f0-9]{64}"))) refreshLibrary(id)
    }

    private fun confirmDelete(sticker: Sticker) {
        AlertDialog.Builder(this).setTitle("Xóa sticker khỏi thư viện?")
            .setMessage(sticker.name)
            .setNegativeButton("Hủy", null)
            .setPositiveButton("Xóa") { _, _ -> changeLibrary { store.delete(sticker) } }
            .show()
    }

    private fun changeLibrary(change: () -> Unit) {
        StickerStore.io.execute {
            val result = runCatching(change)
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                if (result.isFailure) toast("Không cập nhật được thư viện.")
                refreshLibrary()
            }
        }
    }

    private fun onAttachment(info: InputContentInfo, flags: Int): Boolean {
        val gif = info.description.hasMimeType(GIF_MIME)
        val webp = info.description.hasMimeType(WEBP_MIME)
        if (!gif && !webp && !info.description.hasMimeType(PNG_MIME)) return false
        if (flags and InputConnection.INPUT_CONTENT_GRANT_READ_URI_PERMISSION != 0) {
            if (runCatching { info.requestPermission() }.isFailure) return false
        }
        attachment.clearMedia()
        attachedContent?.releasePermission()
        attachedContent = info
        attachment.visibility = View.VISIBLE
        attachmentLabel.text = when {
            gif -> "Đã nhận GIF · ${info.description.label}"
            webp -> "Đã nhận WebP · ${info.description.label}"
            else -> "Đã nhận ảnh · ${info.description.label}"
        }
        attachmentLabel.visibility = View.VISIBLE
        val request = Glide.with(attachment).load(info.contentUri)
        if (webp) request.dontTransform().into(attachment) else request.fitCenter().into(attachment)
        return true
    }

    private inner class DemoEditor : EditText(this@MainActivity) {
        override fun onCreateInputConnection(outAttrs: EditorInfo): InputConnection? {
            val connection = super.onCreateInputConnection(outAttrs) ?: return null
            outAttrs.contentMimeTypes = arrayOf(PNG_MIME, GIF_MIME, WEBP_MIME)
            return object : InputConnectionWrapper(connection, false) {
                override fun commitContent(inputContentInfo: InputContentInfo, flags: Int, opts: Bundle?): Boolean =
                    onAttachment(inputContentInfo, flags)
            }
        }
    }

    private fun formEdit(hint: String, value: String, limit: Int) = EditText(this).apply {
        this.hint = hint
        setText(value)
        setTextColor(Ink)
        setHintTextColor(Muted)
        setTextSize(15f)
        setSingleLine(true)
        minHeight = dp(48)
        filters = arrayOf(InputFilter.LengthFilter(limit))
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        background = shape(Paper, 9)
        pad(10, 6, 10, 6)
    }

    private fun card() = column().apply {
        background = shape(White, 20)
        pad(14, 12, 14, 12)
    }

    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

    private fun spaced(top: Int) =
        LinearLayout.LayoutParams(FILL, WRAP).apply { topMargin = dp(top) }

    private fun toast(message: String) = Toast.makeText(this, message, Toast.LENGTH_LONG).show()

    companion object {
        const val ACTION_SHOW_STICKER = "io.lightknight.stickerkeyboard.SHOW_STICKER"
        const val EXTRA_STICKER_ID = "sticker-id"
        private const val INITIAL_VISIBLE_ROWS = 30
        private const val VISIBLE_INCREMENT = 50
        private const val FILL = LinearLayout.LayoutParams.MATCH_PARENT
        private const val WRAP = LinearLayout.LayoutParams.WRAP_CONTENT
        private val Paper = Color.rgb(245, 241, 233)
        private val White = Color.rgb(255, 253, 247)
        private val Ink = Color.rgb(27, 45, 37)
        private val Muted = Color.rgb(74, 96, 84)
        private val Forest = Color.rgb(45, 75, 62)
        private val Sage = Color.rgb(211, 235, 198)
    }
}
