package io.lightknight.stickerkeyboard

import java.text.Normalizer

internal object Telex {
    internal const val VOWELS = "aăâeêioôơuưy"
    internal val toneMarks = mapOf(
        's' to '\u0301',
        'f' to '\u0300',
        'r' to '\u0309',
        'x' to '\u0303',
        'j' to '\u0323',
    )

    fun convert(keys: String, modernTone: Boolean = true): String {
        val buf = VietnameseBuffer(InputMethodMode.TELEX, modernTone)
        for (ch in keys) buf.append(ch)
        return buf.display()
    }

    internal fun tonePosition(letters: CharSequence, modernTone: Boolean = true): Int? {
        val vowels = letters.indices.filter { letters[it].lowercaseChar() in VOWELS }
        if (vowels.isEmpty()) return null
        val start = letters.take(2).toString().lowercase()
        val nucleus = if (vowels.size > 1 && (start == "qu" || start == "gi")) vowels.drop(1) else vowels
        nucleus.lastOrNull { letters[it].lowercaseChar() in "êơâăô" }?.let { return it }
        if (nucleus.size >= 3) return nucleus[1]
        if (nucleus.size == 2) {
            if (nucleus.last() < letters.lastIndex) return nucleus.last()
            if (modernTone) {
                val pair = "${letters[nucleus[0]].lowercaseChar()}${letters[nucleus[1]].lowercaseChar()}"
                if (pair == "oa" || pair == "oe" || pair == "uy") return nucleus.last()
            }
            return nucleus.first()
        }
        return nucleus.first()
    }

    internal fun preservingCase(original: Char, replacement: Char): Char =
        if (original.isUpperCase()) replacement.uppercaseChar() else replacement
}

internal object Vni {
    internal val toneMarks = mapOf(
        '1' to '\u0301',
        '2' to '\u0300',
        '3' to '\u0309',
        '4' to '\u0303',
        '5' to '\u0323',
    )

    fun convert(keys: String, modernTone: Boolean = true): String {
        val buf = VietnameseBuffer(InputMethodMode.VNI, modernTone)
        for (ch in keys) buf.append(ch)
        return buf.display()
    }
}

internal object VietnameseComposer {
    fun acceptsChar(mode: InputMethodMode, hasWord: Boolean, ch: Char): Boolean {
        val isLetter = ch.lowercaseChar() in 'a'..'z'
        return when (mode) {
            InputMethodMode.TELEX -> isLetter
            InputMethodMode.VNI -> isLetter || (hasWord && ch in '0'..'9')
        }
    }

    fun acceptsChar(mode: InputMethodMode, rawWord: String, ch: Char): Boolean =
        acceptsChar(mode, rawWord.isNotEmpty(), ch)

    fun convert(mode: InputMethodMode, rawWord: String, modernTone: Boolean = true): String = when (mode) {
        InputMethodMode.TELEX -> Telex.convert(rawWord, modernTone)
        InputMethodMode.VNI -> Vni.convert(rawWord, modernTone)
    }
}

/**
 * Stateful, character-level Vietnamese IME composer modeled after Gboard:
 * - Free tone and diacritic placement anywhere within a syllable.
 * - Character-by-character visual backspace preserving remaining tones cleanly.
 * - Auto-restoration of English words when syllable structure breaks Vietnamese rules.
 * - Direct re-composition of previously committed Vietnamese words.
 */
internal class VietnameseBuffer(
    var mode: InputMethodMode = InputMethodMode.TELEX,
    var modernTone: Boolean = true,
) {
    private val rawKeys = StringBuilder()
    private val letters = StringBuilder()
    private var tone: Char? = null
    private var standaloneUIndex = -1
    private var dUndone = false
    private val undoneShapes = HashSet<Char>()
    private var undoneTone: Char? = null
    private var hadAnyTransform = false
    private var restoredRaw = false
    private var allowAutoRestore = true

    val isEmpty: Boolean get() = letters.isEmpty()
    val isNotEmpty: Boolean get() = letters.isNotEmpty()
    val length: Int get() = letters.length
    val rawLength: Int get() = rawKeys.length

    fun reset() {
        rawKeys.clear()
        letters.clear()
        tone = null
        standaloneUIndex = -1
        dUndone = false
        undoneShapes.clear()
        undoneTone = null
        hadAnyTransform = false
        restoredRaw = false
        allowAutoRestore = true
    }

    fun configure(nextMode: InputMethodMode, nextModernTone: Boolean) {
        mode = nextMode
        modernTone = nextModernTone
    }

    fun display(): String {
        if (letters.isEmpty()) return ""
        if (restoredRaw || tone == null) return Normalizer.normalize(letters, Normalizer.Form.NFC)
        val out = StringBuilder(letters)
        val index = Telex.tonePosition(out, modernTone)
        if (index != null) out.insert(index + 1, tone)
        return Normalizer.normalize(out, Normalizer.Form.NFC)
    }

    fun loadExistingWord(word: String) {
        reset()
        if (word.isEmpty()) return
        val nfd = Normalizer.normalize(word, Normalizer.Form.NFD)
        val clean = StringBuilder()
        for (ch in nfd) {
            if (ch in TONE_SET) {
                tone = ch
                hadAnyTransform = true
            } else {
                clean.append(ch)
            }
        }
        val baseLetters = Normalizer.normalize(clean, Normalizer.Form.NFC)
        letters.append(baseLetters)
        rawKeys.append(baseLetters)
        if (hasVietnameseShapeOrTone(letters, tone)) hadAnyTransform = true
        allowAutoRestore = false
    }

    fun backspace(): String {
        if (letters.isEmpty()) return ""
        if (restoredRaw) {
            letters.deleteCharAt(letters.lastIndex)
            if (rawKeys.isNotEmpty()) rawKeys.deleteCharAt(rawKeys.lastIndex)
            if (letters.isEmpty()) reset()
            return display()
        }
        val removedIdx = letters.lastIndex
        val currentTonePos = Telex.tonePosition(letters, modernTone)
        letters.deleteCharAt(removedIdx)
        if (currentTonePos == removedIdx) {
            tone = null
        }
        if (removedIdx == 0) {
            dUndone = false
        }
        if (standaloneUIndex >= letters.length) {
            standaloneUIndex = -1
        }
        allowAutoRestore = false
        undoneShapes.clear()
        undoneTone = null
        if (letters.isEmpty()) {
            reset()
            return ""
        }
        return display()
    }

    fun append(key: Char): String {
        rawKeys.append(key)
        if (restoredRaw) {
            letters.append(key)
            return display()
        }
        if (!hasValidVietnameseOnsetPrefix(letters)) {
            letters.append(key)
            return display()
        }
        when (mode) {
            InputMethodMode.TELEX -> appendTelex(key)
            InputMethodMode.VNI -> appendVni(key)
        }
        maybeRestoreEnglish()
        return display()
    }

    private fun appendTelex(key: Char) {
        val lower = key.lowercaseChar()
        when {
            lower in Telex.toneMarks && undoneTone != Telex.toneMarks.getValue(lower) &&
                Telex.tonePosition(letters, modernTone) != null -> {
                standaloneUIndex = -1
                val mark = Telex.toneMarks.getValue(lower)
                if (tone == mark) {
                    tone = null
                    undoneTone = mark
                    letters.append(key)
                } else {
                    tone = mark
                    undoneTone = null
                    hadAnyTransform = true
                }
            }
            lower == 'z' && tone != null -> {
                standaloneUIndex = -1
                tone = null
                undoneTone = null
            }
            lower == 'd' && !dUndone && canApplyD() -> {
                standaloneUIndex = -1
                letters[0] = Telex.preservingCase(letters[0], 'đ')
                hadAnyTransform = true
            }
            lower == 'd' && letters.isNotEmpty() && letters[0].equals('đ', true) -> {
                standaloneUIndex = -1
                letters[0] = Telex.preservingCase(letters[0], 'd')
                letters.append(key)
                dUndone = true
            }
            lower == 'w' -> {
                if (standaloneUIndex >= 0 && standaloneUIndex == letters.lastIndex &&
                    letters[standaloneUIndex].equals('ư', true)
                ) {
                    letters[standaloneUIndex] = Telex.preservingCase(letters[standaloneUIndex], 'w')
                    standaloneUIndex = -1
                    undoneShapes.add('w')
                    return
                }
                if (applyTelexW(key)) {
                    standaloneUIndex = -1
                    hadAnyTransform = true
                } else if (letters.none { it.lowercaseChar() in Telex.VOWELS } && !('w' in undoneShapes)) {
                    letters.append(Telex.preservingCase(key, 'ư'))
                    standaloneUIndex = letters.lastIndex
                    hadAnyTransform = true
                } else {
                    standaloneUIndex = -1
                    letters.append(key)
                }
            }
            lower in CIRCUMFLEX_BASES && applyCircumflex(lower, key, lower) -> {
                standaloneUIndex = -1
                hadAnyTransform = true
            }
            else -> {
                standaloneUIndex = -1
                letters.append(key)
                autoConvertUoBeforeCoda(lower)
            }
        }
    }

    private fun appendVni(key: Char) {
        when {
            key in Vni.toneMarks && undoneTone != Vni.toneMarks.getValue(key) &&
                Telex.tonePosition(letters, modernTone) != null -> {
                val mark = Vni.toneMarks.getValue(key)
                if (tone == mark) {
                    tone = null
                    undoneTone = mark
                    letters.append(key)
                } else {
                    tone = mark
                    undoneTone = null
                    hadAnyTransform = true
                }
            }
            key == '0' && tone != null -> {
                tone = null
                undoneTone = null
            }
            key == '6' && applyCircumflex(null, key, '6') -> {
                hadAnyTransform = true
            }
            key == '7' && applyVniHorn(key) -> {
                hadAnyTransform = true
            }
            key == '8' && applyBreveA(key, '8') -> {
                hadAnyTransform = true
            }
            key == '9' && !dUndone && letters.isNotEmpty() && letters[0].equals('d', true) -> {
                letters[0] = Telex.preservingCase(letters[0], 'đ')
                hadAnyTransform = true
            }
            key == '9' && letters.isNotEmpty() && letters[0].equals('đ', true) -> {
                letters[0] = Telex.preservingCase(letters[0], 'd')
                letters.append(key)
                dUndone = true
            }
            else -> {
                letters.append(key)
                autoConvertUoBeforeCoda(key.lowercaseChar())
            }
        }
    }

    private fun canApplyD(): Boolean {
        if (letters.isEmpty() || !letters[0].equals('d', true)) return false
        return letters.length == 1 || (letters.length <= 7 && letters.any { it.lowercaseChar() in Telex.VOWELS })
    }

    private fun applyCircumflex(targetBase: Char?, key: Char, undoKey: Char): Boolean {
        val vowels = editableVowelIndices()
        val idx = vowels.lastOrNull {
            val base = stripShape(letters[it].lowercaseChar())
            if (targetBase != null) base == targetBase else base == 'a' || base == 'e' || base == 'o'
        } ?: return false
        val ch = letters[idx]
        val lower = ch.lowercaseChar()
        val circum = when (stripShape(lower)) {
            'a' -> 'â'
            'e' -> 'ê'
            else -> 'ô'
        }
        if (lower != circum) {
            letters[idx] = Telex.preservingCase(ch, circum)
            undoneShapes.remove(undoKey)
            return true
        }
        if (undoKey in undoneShapes) return false
        letters[idx] = Telex.preservingCase(ch, stripShape(lower))
        letters.append(key)
        undoneShapes.add(undoKey)
        return true
    }

    private fun applyTelexW(key: Char): Boolean {
        if (tryApplyUoOrUuPair(key, undoKey = 'w')) return true
        val vowels = editableVowelIndices()
        val idx = vowels.lastOrNull { stripShape(letters[it].lowercaseChar()) in setOf('a', 'o', 'u') } ?: return false
        val ch = letters[idx]
        val lower = ch.lowercaseChar()
        val target = when (stripShape(lower)) {
            'a' -> 'ă'
            'o' -> 'ơ'
            else -> 'ư'
        }
        if (lower != target) {
            letters[idx] = Telex.preservingCase(ch, target)
            undoneShapes.remove('w')
            return true
        }
        if ('w' in undoneShapes) return false
        letters[idx] = Telex.preservingCase(ch, stripShape(lower))
        letters.append(key)
        undoneShapes.add('w')
        return true
    }

    private fun applyVniHorn(key: Char): Boolean {
        if (tryApplyUoOrUuPair(key, undoKey = '7')) return true
        val vowels = editableVowelIndices()
        val idx = vowels.lastOrNull { stripShape(letters[it].lowercaseChar()) in setOf('o', 'u') } ?: return false
        val ch = letters[idx]
        val lower = ch.lowercaseChar()
        val target = if (stripShape(lower) == 'o') 'ơ' else 'ư'
        if (lower != target) {
            letters[idx] = Telex.preservingCase(ch, target)
            undoneShapes.remove('7')
            return true
        }
        if ('7' in undoneShapes) return false
        letters[idx] = Telex.preservingCase(ch, stripShape(lower))
        letters.append(key)
        undoneShapes.add('7')
        return true
    }

    private fun applyBreveA(key: Char, undoKey: Char): Boolean {
        val vowels = editableVowelIndices()
        val idx = vowels.lastOrNull { stripShape(letters[it].lowercaseChar()) == 'a' } ?: return false
        val ch = letters[idx]
        val lower = ch.lowercaseChar()
        if (lower != 'ă') {
            letters[idx] = Telex.preservingCase(ch, 'ă')
            undoneShapes.remove(undoKey)
            return true
        }
        if (undoKey in undoneShapes) return false
        letters[idx] = Telex.preservingCase(ch, 'a')
        letters.append(key)
        undoneShapes.add(undoKey)
        return true
    }

    private fun tryApplyUoOrUuPair(key: Char, undoKey: Char): Boolean {
        val vowels = editableVowelIndices()
        for (k in vowels.size - 1 downTo 1) {
            val i1 = vowels[k - 1]
            val i2 = vowels[k]
            if (i2 != i1 + 1) continue
            val c1 = letters[i1].lowercaseChar()
            val c2 = letters[i2].lowercaseChar()
            if ((c1 == 'u' || c1 == 'ư') && (c2 == 'o' || c2 == 'ơ' || c2 == 'ô')) {
                if (c1 == 'ư' && c2 == 'ơ') {
                    if (undoKey in undoneShapes) return false
                    letters[i1] = Telex.preservingCase(letters[i1], 'u')
                    letters[i2] = Telex.preservingCase(letters[i2], 'o')
                    letters.append(key)
                    undoneShapes.add(undoKey)
                    return true
                }
                letters[i1] = Telex.preservingCase(letters[i1], 'ư')
                letters[i2] = Telex.preservingCase(letters[i2], 'ơ')
                undoneShapes.remove(undoKey)
                return true
            }
            if ((c1 == 'u' || c1 == 'ư') && c2 == 'u') {
                if (c1 == 'ư') {
                    if (undoKey in undoneShapes) return false
                    letters[i1] = Telex.preservingCase(letters[i1], 'u')
                    letters.append(key)
                    undoneShapes.add(undoKey)
                    return true
                }
                letters[i1] = Telex.preservingCase(letters[i1], 'ư')
                undoneShapes.remove(undoKey)
                return true
            }
        }
        return false
    }

    private fun autoConvertUoBeforeCoda(appendedLower: Char) {
        if (appendedLower !in setOf('c', 'm', 'n', 'p', 't', 'i', 'u')) return
        if (letters.length < 3) return
        val oIdx = letters.lastIndex - 1
        val uIdx = letters.lastIndex - 2
        if (uIdx >= 1 && letters[uIdx - 1].equals('q', true)) return
        if (letters[uIdx].equals('ư', true) && letters[oIdx].equals('o', true)) {
            letters[oIdx] = Telex.preservingCase(letters[oIdx], 'ơ')
        }
    }

    private fun editableVowelIndices(): List<Int> {
        val all = letters.indices.filter { letters[it].lowercaseChar() in Telex.VOWELS }
        if (all.size > 1) {
            val start = letters.take(2).toString().lowercase()
            if (start == "qu" || start == "gi") return all.drop(1)
        }
        return all
    }

    private fun maybeRestoreEnglish() {
        if (!allowAutoRestore || restoredRaw || !hadAnyTransform) return
        if (mode == InputMethodMode.VNI && rawKeys.any { it.isDigit() }) return

        // Inspect syllable structure in `letters`
        val s = letters.toString()
        val lower = s.lowercase()
        var i = 0
        // Skip leading "qu" or "gi" glide when counting distinct vowel clusters
        if (lower.startsWith("qu") && lower.length > 2 && lower[2] in Telex.VOWELS) {
            i = 2
        } else if (lower.startsWith("gi") && lower.length > 2 && lower[2] in Telex.VOWELS) {
            i = 2
        } else {
            while (i < lower.length && lower[i] !in Telex.VOWELS) i++
        }
        val vowelStart = i
        if (vowelStart >= lower.length) return

        var vowelGroups = 0
        var inVowels = false
        var firstCodaStart = -1
        for (idx in vowelStart until lower.length) {
            val isV = lower[idx] in Telex.VOWELS
            if (isV) {
                if (!inVowels) {
                    vowelGroups++
                    inVowels = true
                }
            } else {
                if (inVowels && firstCodaStart < 0) firstCodaStart = idx
                inVowels = false
            }
        }

        val brokenTwoVowelGroups = vowelGroups >= 2
        val coda = if (firstCodaStart >= 0 && vowelGroups == 1) lower.substring(firstCodaStart) else ""
        val hasActiveMark = hasVietnameseShapeOrTone(letters, tone)
        val brokenCoda = coda.isNotEmpty() && coda !in VALID_CODAS && hasActiveMark

        if (brokenTwoVowelGroups || brokenCoda) {
            letters.clear()
            letters.append(rawKeys)
            tone = null
            restoredRaw = true
        }
    }

    companion object {
        private val TONE_SET = setOf('\u0301', '\u0300', '\u0309', '\u0303', '\u0323')
        private val CIRCUMFLEX_BASES = setOf('a', 'e', 'o')
        private val VALID_ONSETS = setOf(
            "", "b", "c", "ch", "d", "đ", "g", "gh", "gi", "h", "k", "kh",
            "l", "m", "n", "ng", "ngh", "nh", "p", "ph", "q", "qu", "r",
            "s", "t", "th", "tr", "v", "x",
        )
        private val VALID_CODAS = setOf("c", "ch", "m", "n", "ng", "nh", "p", "t")
        private val VIET_SHAPED = setOf('ă', 'â', 'ê', 'ô', 'ơ', 'ư', 'đ')

        private fun stripShape(ch: Char): Char = when (ch) {
            'ă', 'â' -> 'a'
            'ê' -> 'e'
            'ô', 'ơ' -> 'o'
            'ư' -> 'u'
            else -> ch
        }

        private fun hasVietnameseShapeOrTone(letters: CharSequence, tone: Char?): Boolean =
            tone != null || letters.any { it.lowercaseChar() in VIET_SHAPED }

        private fun hasValidVietnameseOnsetPrefix(letters: CharSequence): Boolean {
            val onset = StringBuilder()
            for (ch in letters) {
                val c = ch.lowercaseChar()
                if (c in Telex.VOWELS) break
                onset.append(c)
            }
            val onsetStr = onset.toString()
            if (onsetStr in VALID_ONSETS) return true
            // When letters is still pure consonants before the first vowel, only allow valid onset prefixes
            return onset.length == letters.length && VALID_ONSETS.any { it.startsWith(onsetStr) }
        }
    }
}
