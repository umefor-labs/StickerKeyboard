package io.lightknight.stickerkeyboard

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.graphics.Color
import android.icu.text.BreakIterator
import android.inputmethodservice.InputMethodService
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.text.InputType
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputContentInfo
import android.view.inputmethod.InputMethodManager
import androidx.core.view.WindowCompat

internal class StickerIme : InputMethodService(), ImeKeyboardView.Actions {
    private val main = Handler(Looper.getMainLooper())
    private val store by lazy { StickerStore.get(this) }
    private val prefs by lazy { getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE) }
    private val clipboard by lazy { getSystemService(ClipboardManager::class.java) }
    private val graphemes by lazy { BreakIterator.getCharacterInstance() }
    private val clipHistory = ArrayDeque<String>(MAX_CLIPS)
    private var settings = KeyboardSettings()
    private var keyboard: ImeKeyboardView? = null
    private var input: EditorInfo? = null
    private var policy = FieldPolicy()
    private var index = SuggestionEngine(StickerCatalog.originals)
    private var library = StickerLibrary()
    private var lastPreparedLibrary: StickerLibrary? = null
    private var lastPreparedEngine: SuggestionEngine? = null
    private var viewActive = false
    private var editorSession = 0
    private var mediaRequest = 0
    private var draftTail = ""
    private val composer = VietnameseBuffer()
    private var word = ""
    private var lastSpaceCommittedAt = 0L
    private var lastSpaceAllowed = false
    private val caret = CaretTracker()
    private val pendingSuggestions = Runnable { renderSuggestionsNow() }

    private val prefListener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ ->
        val updated = KeyboardSettings.load(prefs)
        val themeChanged = updated.themeId != settings.themeId
        settings = updated
        composer.configure(updated.inputMode, updated.modernTonePlacement)
        if (themeChanged) applyWindowTheme(updated.theme)
        keyboard?.applySettings(updated)
        updateSuggestions()
    }

    private val clipListener = ClipboardManager.OnPrimaryClipChangedListener {
        capturePrimaryClip()
    }

    override fun onCreate() {
        setTheme(R.style.Theme_StickerKeyboard_Ime)
        super.onCreate()
        settings = KeyboardSettings.load(prefs)
        composer.configure(settings.inputMode, settings.modernTonePlacement)
        prefs.registerOnSharedPreferenceChangeListener(prefListener)
        runCatching { clipboard?.addPrimaryClipChangedListener(clipListener) }
        capturePrimaryClip()
        refreshLibrary()
    }

    override fun onDestroy() {
        prefs.unregisterOnSharedPreferenceChangeListener(prefListener)
        runCatching { clipboard?.removePrimaryClipChangedListener(clipListener) }
        main.removeCallbacks(pendingSuggestions)
        super.onDestroy()
    }

    override fun onCreateInputView(): View = ImeKeyboardView(this, this).also { view ->
        keyboard = view
        applyWindowTheme(settings.theme)
        view.applySettings(settings)
        view.setLibrary(library)
    }

    override fun onStartInput(attribute: EditorInfo, restarting: Boolean) {
        super.onStartInput(attribute, restarting)
        editorSession++
        clearContext()
        input = attribute
        policy = FieldPolicy.from(attribute)
        caret.reset(attribute.initialSelStart, attribute.initialSelEnd)
    }

    override fun onStartInputView(info: EditorInfo, restarting: Boolean) {
        super.onStartInputView(info, restarting)
        viewActive = true
        settings = KeyboardSettings.load(prefs)
        composer.configure(settings.inputMode, settings.modernTonePlacement)
        applyWindowTheme(settings.theme)
        val (key, description) = enterKey(info)
        keyboard?.applySettings(settings)
        keyboard?.configure(
            lang = languageBadge(),
            allowMedia = policy.media,
            initial = policy.layout,
            label = key,
            description = description,
        )
        syncAutoCapitalization(info)
        refreshLibrary()
        updateSuggestions()
    }

    override fun onFinishInputView(finishingInput: Boolean) {
        finishComposition(currentInputConnection)
        main.removeCallbacks(pendingSuggestions)
        viewActive = false
        editorSession++
        clearContext()
        keyboard?.resetMedia()
        super.onFinishInputView(finishingInput)
    }

    override fun onFinishInput() {
        main.removeCallbacks(pendingSuggestions)
        viewActive = false
        editorSession++
        clearContext()
        input = null
        keyboard?.resetMedia()
        super.onFinishInput()
    }

    override fun onEvaluateFullscreenMode(): Boolean = false

    override fun onUpdateSelection(
        oldSelStart: Int, oldSelEnd: Int, newSelStart: Int, newSelEnd: Int,
        candidatesStart: Int, candidatesEnd: Int,
    ) {
        super.onUpdateSelection(oldSelStart, oldSelEnd, newSelStart, newSelEnd, candidatesStart, candidatesEnd)
        if (!caret.tracksChange(newSelStart, newSelEnd, candidatesStart, candidatesEnd, word.length,
                SystemClock.uptimeMillis())) {
            if (composer.isNotEmpty) currentInputConnection?.finishComposingText()
            clearContext()
            lastSpaceAllowed = false
            mediaRequest++
            keyboard?.showNotice(null)
            syncAutoCapitalization(input)
            updateSuggestions()
        }
    }

    override fun type(text: String) {
        val connection = currentInputConnection ?: return
        keyboard?.showNotice(null)
        val single = text.singleOrNull()
        val hadComposition = composer.isNotEmpty
        if (settings.vietnamese && policy.telex && single != null) {
            if (composer.isEmpty) {
                val before = connection.getTextBeforeCursor(24, 0)?.toString().orEmpty()
                val after = connection.getTextAfterCursor(1, 0)?.toString().orEmpty()
                val prevWord = extractTrailingVietnameseWord(before)
                if (prevWord.isNotEmpty() && (after.isEmpty() || !after[0].isLetter()) &&
                    VietnameseComposer.acceptsChar(settings.inputMode, hasWord = true, ch = single)
                ) {
                    lastSpaceAllowed = false
                    composer.configure(settings.inputMode, settings.modernTonePlacement)
                    composer.loadExistingWord(prevWord)
                    val nextWord = composer.append(single)
                    connection.beginBatchEdit()
                    val deleted = connection.deleteSurroundingText(prevWord.length, 0)
                    val composed = deleted && connection.setComposingText(nextWord, 1)
                    connection.endBatchEdit()
                    if (composed) {
                        trackInsert(nextWord.length - prevWord.length, nextWord.length)
                        if (draftTail.endsWith(prevWord)) {
                            draftTail = draftTail.dropLast(prevWord.length)
                        }
                        word = nextWord
                        trimContext()
                        scheduleSuggestions(immediate = false)
                        return
                    }
                    composer.reset()
                }
            }
            if (VietnameseComposer.acceptsChar(settings.inputMode, composer.isNotEmpty, single)) {
                lastSpaceAllowed = false
                if (composer.rawLength >= MAX_RAW_WORD) finishComposition(connection)
                composer.configure(settings.inputMode, settings.modernTonePlacement)
                val oldLength = word.length
                val nextWord = composer.append(single)
                if (connection.setComposingText(nextWord, 1)) {
                    trackInsert(nextWord.length - oldLength, nextWord.length)
                    word = nextWord
                    trimContext()
                    scheduleSuggestions(immediate = false)
                    return
                }
                finishComposition(connection)
            }
        }
        val prevBeforeSpace = if (text == " ") resolveLastCharBeforeSpace(connection) else null
        finishComposition(connection)
        if (text == " " && !hadComposition && settings.doubleSpacePeriodEnabled &&
            lastSpaceAllowed && SystemClock.uptimeMillis() - lastSpaceCommittedAt <= DOUBLE_SPACE_WINDOW_MS
        ) {
            val tailIsSpace = draftTail.endsWith(" ") ||
                connection.getTextBeforeCursor(1, 0)?.toString() == " "
            if (tailIsSpace && connection.deleteSurroundingText(1, 0)) {
                if (connection.commitText(". ", 1)) {
                    trackInsert(1)
                    draftTail = boundedTail(draftTail.dropLast(if (draftTail.endsWith(" ")) 1 else 0) + ". ", MAX_CONTEXT)
                    lastSpaceAllowed = false
                    syncAutoCapitalization(input)
                    scheduleSuggestions(immediate = true)
                    return
                }
            }
        }
        if (text == " ") {
            lastSpaceAllowed = prevBeforeSpace?.let {
                it.isLetterOrDigit() || it == ')' || it == '\'' || it == '"'
            } ?: false
            lastSpaceCommittedAt = SystemClock.uptimeMillis()
        } else {
            lastSpaceAllowed = false
        }
        if (connection.commitText(text, 1)) {
            trackInsert(text.length)
            appendContext(text)
        } else if (text.length == 1) {
            sendKeyChar(text[0])
        }
        if (single == null || text.isBlank() || single in ".!?\n") {
            syncAutoCapitalization(input)
        }
        val immediate = single == null || text.isBlank()
        scheduleSuggestions(immediate = immediate)
    }

    override fun delete() {
        val connection = currentInputConnection ?: return
        keyboard?.showNotice(null)
        lastSpaceAllowed = false
        if (composer.isNotEmpty) {
            val oldLength = word.length
            val nextWord = composer.backspace()
            if (connection.setComposingText(nextWord, 1)) {
                trackInsert(nextWord.length - oldLength, nextWord.length)
                word = nextWord
                if (composer.isEmpty) connection.finishComposingText()
            } else {
                clearContext()
            }
        } else if (caret.hasSelection) {
            if (connection.commitText("", 1)) trackInsert(0)
            clearContext()
        } else if (draftTail.isNotEmpty()) {
            val length = lastGraphemeLength(draftTail)
            if (connection.deleteSurroundingText(length, 0)) {
                trackInsert(-length)
                draftTail = draftTail.dropLast(length)
            } else {
                clearContext()
            }
        } else {
            caret.reset()
            val before = connection.getTextBeforeCursor(16, 0)?.toString().orEmpty()
            if (before.isNotEmpty()) {
                val length = lastGraphemeLength(before)
                if (!connection.deleteSurroundingText(length, 0)) {
                    sendDownUpKeyEvents(KeyEvent.KEYCODE_DEL)
                }
            } else if (!connection.deleteSurroundingTextInCodePoints(1, 0)) {
                sendDownUpKeyEvents(KeyEvent.KEYCODE_DEL)
            }
        }
        if (composer.isEmpty) syncAutoCapitalization(input)
        scheduleSuggestions(immediate = (draftTail.isEmpty() && word.isEmpty()))
    }

    override fun deleteWord() {
        val connection = currentInputConnection ?: return
        keyboard?.showNotice(null)
        lastSpaceAllowed = false
        if (composer.isNotEmpty) {
            val oldLength = word.length
            if (connection.setComposingText("", 1)) {
                trackInsert(-oldLength, 0)
                connection.finishComposingText()
            } else {
                connection.finishComposingText()
            }
            composer.reset()
            word = ""
            syncAutoCapitalization(input)
            scheduleSuggestions(immediate = draftTail.isEmpty())
            return
        }
        if (caret.hasSelection) {
            if (connection.commitText("", 1)) trackInsert(0)
            clearContext()
            syncAutoCapitalization(input)
            scheduleSuggestions(immediate = true)
            return
        }
        val before = connection.getTextBeforeCursor(64, 0)?.toString().orEmpty()
        if (before.isEmpty()) return
        var idx = before.length
        while (idx > 0 && (before[idx - 1] == ' ' || before[idx - 1] == '\t')) idx--
        if (idx == before.length && idx > 0 && before[idx - 1] == '\n') {
            idx--
        } else {
            while (idx > 0 && !before[idx - 1].isWhitespace()) idx--
        }
        if (idx > 0 && idx < before.length && before[idx].isLowSurrogate() && before[idx - 1].isHighSurrogate()) {
            idx--
        }
        val deleteLen = (before.length - idx).coerceAtLeast(1)
        if (connection.deleteSurroundingText(deleteLen, 0)) {
            trackInsert(-deleteLen)
            draftTail = if (draftTail.length > deleteLen) draftTail.dropLast(deleteLen) else ""
        } else {
            clearContext()
        }
        syncAutoCapitalization(input)
        scheduleSuggestions(immediate = (draftTail.isEmpty() && word.isEmpty()))
    }

    override fun moveCursor(delta: Int) {
        if (delta == 0) return
        val connection = currentInputConnection ?: return
        finishComposition(connection)
        lastSpaceAllowed = false
        val code = if (delta < 0) KeyEvent.KEYCODE_DPAD_LEFT else KeyEvent.KEYCODE_DPAD_RIGHT
        repeat(kotlin.math.abs(delta).coerceAtMost(8)) {
            sendDownUpKeyEvents(code)
        }
    }

    override fun enter() {
        val connection = currentInputConnection ?: return
        finishComposition(connection)
        lastSpaceAllowed = false
        if (sendDefaultEditorAction(true)) {
            clearContext()
            updateSuggestions()
        } else if (input?.inputType == InputType.TYPE_NULL) {
            sendDownUpKeyEvents(KeyEvent.KEYCODE_ENTER)
        } else {
            type("\n")
        }
    }

    override fun language() {
        finishComposition(currentInputConnection)
        val next = !settings.vietnamese
        prefs.edit().putBoolean(PREF_VIETNAMESE, next).apply()
        settings = settings.copy(vietnamese = next)
        keyboard?.showLanguage(languageBadge())
        updateSuggestions()
    }

    override fun toggleInputMode() {
        finishComposition(currentInputConnection)
        val nextMode = if (settings.inputMode == InputMethodMode.TELEX) InputMethodMode.VNI else InputMethodMode.TELEX
        prefs.edit().putString(PREF_INPUT_MODE, nextMode.id).apply()
        settings = settings.copy(inputMode = nextMode)
        composer.configure(nextMode, settings.modernTonePlacement)
        keyboard?.showLanguage(languageBadge())
        keyboard?.showNotice("Kiểu gõ tiếng Việt: ${nextMode.label}")
    }

    override fun library() {
        keyboard?.showNotice(null)
        keyboard?.toggleLibrary()
        refreshLibrary()
    }

    override fun nextKeyboard() {
        getSystemService(InputMethodManager::class.java).showInputMethodPicker()
    }

    override fun openSettings() {
        val intent = Intent(this, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        runCatching { startActivity(intent) }
    }

    override fun selectTheme(themeId: String) {
        val resolved = KeyboardThemes.byId(themeId)
        prefs.edit().putString(PREF_THEME, resolved.id).apply()
        settings = settings.copy(themeId = resolved.id)
        applyWindowTheme(resolved)
        keyboard?.applySettings(settings)
    }

    override fun recentClips(): List<String> {
        capturePrimaryClip()
        return clipHistory.toList()
    }

    override fun pasteClip(text: String) {
        if (text.isEmpty()) return
        val connection = currentInputConnection ?: return
        keyboard?.showNotice(null)
        finishComposition(connection)
        lastSpaceAllowed = false
        if (connection.commitText(text, 1)) {
            trackInsert(text.length)
            appendContext(text)
        }
        syncAutoCapitalization(input)
        updateSuggestions()
    }

    override fun toggleFavorite(sticker: Sticker) {
        StickerStore.io.execute {
            runCatching { store.setFavorite(sticker.id, !sticker.favorite) }
            val items = runCatching { store.library() }.getOrNull() ?: return@execute
            applyLibraryOnMain(items)
        }
    }

    override fun choose(sticker: Sticker) {
        val editor = input ?: return
        if (!policy.media || !viewActive) return
        val accepted = editor.contentMimeTypes.orEmpty().any { acceptedType ->
            ClipDescription.compareMimeTypes(sticker.mime, acceptedType)
        }
        if (!accepted) {
            offerShare(sticker, "Ô soạn này chưa nhận định dạng này từ bàn phím.")
            return
        }
        withStickerUri(sticker) { uri ->
            val connection = currentInputConnection ?: return@withStickerUri
            finishComposition(connection)
            val content = InputContentInfo(uri, ClipDescription(sticker.name, arrayOf(sticker.mime)), null)
            val sent = runCatching {
                connection.commitContent(content, InputConnection.INPUT_CONTENT_GRANT_READ_URI_PERMISSION, null)
            }.getOrDefault(false)
            if (sent) {
                clearContext()
                updateSuggestions()
                keyboard?.showNotice(null)
                recordStickerUse(sticker)
            } else {
                offerShare(sticker, "Ứng dụng chưa nhận sticker qua ô soạn.")
            }
        }
    }

    private fun applyWindowTheme(theme: KeyboardTheme) {
        val w = window?.window ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowCompat.setDecorFitsSystemWindows(w, false)
            @Suppress("DEPRECATION")
            w.navigationBarColor = Color.TRANSPARENT
            w.isNavigationBarContrastEnforced = false
        } else {
            @Suppress("DEPRECATION")
            w.navigationBarColor = theme.background
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                w.isNavigationBarContrastEnforced = false
            }
        }
        WindowCompat.getInsetsController(w, w.decorView).isAppearanceLightNavigationBars = theme.isLight
    }

    private fun languageBadge(): String = when {
        !settings.vietnamese -> "EN"
        settings.inputMode == InputMethodMode.VNI -> "VI·V"
        else -> "VI"
    }

    private fun resolveLastCharBeforeSpace(connection: InputConnection): Char? {
        if (word.isNotEmpty()) return word.last()
        if (draftTail.isNotEmpty()) return draftTail.last()
        return connection.getTextBeforeCursor(1, 0)?.lastOrNull()
    }

    private fun syncAutoCapitalization(editor: EditorInfo?) {
        val info = editor ?: return
        val view = keyboard ?: return
        if (!settings.autoCapEnabled || !policy.telex || composer.isNotEmpty) return
        val mask = InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS or
            InputType.TYPE_TEXT_FLAG_CAP_WORDS or
            InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        if (info.inputType and mask == 0) return
        val connection = currentInputConnection ?: return
        val caps = connection.getCursorCapsMode(info.inputType)
        val locked = info.inputType and InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS != 0
        view.setAutoShift(enabled = caps != 0, locked = locked)
    }

    private fun capturePrimaryClip() {
        val mgr = clipboard ?: return
        val clip = runCatching { mgr.primaryClip }.getOrNull() ?: return
        if (clip.itemCount <= 0) return
        val desc = clip.description
        val sensitive = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            desc.extras?.getBoolean(ClipDescription.EXTRA_IS_SENSITIVE, false) == true
        } else {
            desc.extras?.getBoolean("android.content.extra.IS_SENSITIVE", false) == true
        }
        if (sensitive) return
        val raw = runCatching { clip.getItemAt(0).coerceToText(this)?.toString() }.getOrNull()?.trim().orEmpty()
        if (raw.isEmpty() || raw.length > MAX_CLIP_CHARS) return
        clipHistory.remove(raw)
        clipHistory.addFirst(raw)
        while (clipHistory.size > MAX_CLIPS) clipHistory.removeLast()
    }

    private fun offerShare(sticker: Sticker, message: String) {
        val label = when (sticker.mime) {
            GIF_MIME -> "Chia sẻ GIF"
            WEBP_MIME -> "Chia sẻ WebP"
            else -> "Chia sẻ ảnh"
        }
        keyboard?.showNotice(message, label) {
            withStickerUri(sticker) { uri ->
                finishComposition(currentInputConnection)
                val send = Intent(Intent.ACTION_SEND).apply {
                    type = sticker.mime
                    putExtra(Intent.EXTRA_STREAM, uri)
                    clipData = ClipData.newUri(contentResolver, sticker.name, uri)
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
                try {
                    startActivity(Intent.createChooser(send, label).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    keyboard?.showNotice(null)
                    recordStickerUse(sticker)
                } catch (_: ActivityNotFoundException) {
                    keyboard?.showNotice("Không tìm thấy ứng dụng để chia sẻ.")
                } catch (_: SecurityException) {
                    keyboard?.showNotice("Không mở được màn hình chia sẻ.")
                }
            }
        }
    }

    private fun withStickerUri(sticker: Sticker, use: (android.net.Uri) -> Unit) {
        val session = editorSession
        val request = ++mediaRequest
        keyboard?.showNotice("Đang chuẩn bị sticker…")
        StickerStore.io.execute {
            val result = runCatching { store.outbound(sticker) }
            main.post {
                if (viewActive && session == editorSession && request == mediaRequest) {
                    result.onSuccess(use).onFailure {
                        keyboard?.showNotice("Không đọc được sticker. Hãy thử lại.")
                    }
                }
            }
        }
    }

    private fun recordStickerUse(sticker: Sticker) {
        StickerStore.io.execute {
            runCatching { store.recordUsage(sticker.id) }
            val items = runCatching { store.library() }.getOrNull() ?: return@execute
            applyLibraryOnMain(items)
        }
    }

    private fun refreshLibrary() {
        StickerStore.io.execute {
            val items = runCatching { store.library() }.getOrNull() ?: return@execute
            applyLibraryOnMain(items)
        }
    }

    private fun applyLibraryOnMain(items: StickerLibrary) {
        val nextIndex = if (items === lastPreparedLibrary && lastPreparedEngine != null) {
            checkNotNull(lastPreparedEngine)
        } else {
            SuggestionEngine(items).also {
                lastPreparedLibrary = items
                lastPreparedEngine = it
            }
        }
        main.post {
            if (index !== nextIndex) {
                library = items
                index = nextIndex
            }
            if (viewActive) {
                keyboard?.setLibrary(items)
                renderSuggestionsNow()
            }
        }
    }

    private fun finishComposition(connection: InputConnection?) {
        if (composer.isEmpty) return
        if (connection?.finishComposingText() == true) {
            trackInsert(0)
            appendContext(word)
        }
        composer.reset()
        word = ""
    }

    private fun trackInsert(delta: Int, composingLength: Int = 0) {
        if (caret.hasSelection) draftTail = ""
        caret.edited(delta, composingLength, SystemClock.uptimeMillis())
    }

    private fun clearContext() {
        draftTail = ""
        composer.reset()
        word = ""
    }

    private fun lastGraphemeLength(text: String): Int {
        if (text.isEmpty()) return 0
        graphemes.setText(text)
        val boundary = graphemes.preceding(text.length).coerceAtLeast(0)
        graphemes.setText("")
        return (text.length - boundary).coerceAtLeast(1)
    }

    private fun extractTrailingVietnameseWord(before: String): String {
        if (before.isEmpty()) return ""
        var i = before.length
        while (i > 0 && before[i - 1].isLetter()) i--
        val tail = before.substring(i)
        return if (tail.length in 1..16) tail else ""
    }

    private fun appendContext(text: String) {
        if (policy.suggestions && settings.suggestionsEnabled) {
            draftTail = boundedTail(draftTail + text, MAX_CONTEXT)
        }
    }

    private fun trimContext() {
        draftTail = boundedTail(draftTail, (MAX_CONTEXT - word.length).coerceAtLeast(0))
    }

    private fun updateSuggestions() = scheduleSuggestions(immediate = true)

    private fun scheduleSuggestions(immediate: Boolean) {
        main.removeCallbacks(pendingSuggestions)
        if (!policy.suggestions || !settings.suggestionsEnabled || (draftTail.isEmpty() && word.isEmpty())) {
            keyboard?.showSuggestions(emptyList())
            return
        }
        if (immediate) {
            renderSuggestionsNow()
        } else {
            main.postDelayed(pendingSuggestions, SUGGESTION_DEBOUNCE_MS)
        }
    }

    private fun renderSuggestionsNow() {
        val stickers = if (policy.suggestions && settings.suggestionsEnabled) index.suggest(draftTail + word)
        else emptyList()
        keyboard?.showSuggestions(stickers)
    }

    private fun enterKey(editor: EditorInfo): Pair<String, String> {
        if (editor.imeOptions and EditorInfo.IME_FLAG_NO_ENTER_ACTION != 0) return "↵" to "Xuống dòng"
        return when (editor.imeOptions and EditorInfo.IME_MASK_ACTION) {
            EditorInfo.IME_ACTION_SEND -> "Gửi" to "Gửi"
            EditorInfo.IME_ACTION_DONE -> "Xong" to "Xong"
            EditorInfo.IME_ACTION_SEARCH -> "Tìm" to "Tìm kiếm"
            EditorInfo.IME_ACTION_GO -> "Đi" to "Đi"
            EditorInfo.IME_ACTION_NEXT -> "Tiếp" to "Trường tiếp theo"
            EditorInfo.IME_ACTION_PREVIOUS -> "Trước" to "Trường trước"
            else -> "↵" to "Xuống dòng"
        }
    }

    private companion object {
        const val MAX_CONTEXT = 120
        const val MAX_RAW_WORD = 48
        const val SUGGESTION_DEBOUNCE_MS = 40L
        const val DOUBLE_SPACE_WINDOW_MS = 450L
        const val MAX_CLIPS = 10
        const val MAX_CLIP_CHARS = 500
    }
}

internal fun boundedTail(text: String, size: Int): String {
    val start = (text.length - size).coerceAtLeast(0)
    return if (text.getOrNull(start)?.isLowSurrogate() == true) text.substring(start + 1)
    else text.substring(start)
}

internal data class FieldPolicy(
    val media: Boolean = false,
    val suggestions: Boolean = false,
    val telex: Boolean = false,
    val layout: KeyLayout = KeyLayout.LETTERS,
) {
    companion object {
        fun from(editor: EditorInfo): FieldPolicy =
            from(editor.inputType, editor.imeOptions)

        fun from(type: Int, options: Int): FieldPolicy {
            val category = type and InputType.TYPE_MASK_CLASS
            val entry = type and InputType.TYPE_MASK_VARIATION
            if (category in listOf(InputType.TYPE_CLASS_NUMBER, InputType.TYPE_CLASS_PHONE, InputType.TYPE_CLASS_DATETIME)) {
                return FieldPolicy(layout = KeyLayout.NUMBER)
            }
            if (category != InputType.TYPE_CLASS_TEXT) return FieldPolicy()
            val restricted = entry in listOf(
                InputType.TYPE_TEXT_VARIATION_PASSWORD, InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD,
                InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD, InputType.TYPE_TEXT_VARIATION_URI,
                InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS, InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS,
                InputType.TYPE_TEXT_VARIATION_FILTER,
            )
            if (restricted) return FieldPolicy()
            val privateSession = options and EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING != 0
            val noSuggestions = type and InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS != 0
            return FieldPolicy(media = !privateSession, suggestions = !privateSession && !noSuggestions, telex = !privateSession)
        }
    }
}
