package io.lightknight.stickerkeyboard

import java.text.Normalizer
import java.util.Locale

internal const val PNG_MIME = "image/png"
internal const val GIF_MIME = "image/gif"
internal const val WEBP_MIME = "image/webp"

internal fun mimeExtension(mime: String): String = when (mime) {
    GIF_MIME -> "gif"
    WEBP_MIME -> "webp"
    else -> "png"
}

internal data class Sticker(
    val id: String,
    val name: String,
    val mime: String,
    val terms: List<String>,
    val asset: Boolean = false,
    val favorite: Boolean = false,
    val lastUsed: Long = 0L,
    val useCount: Int = 0,
    val assetPath: String? = null,
) {
    val extension: String get() = mimeExtension(mime)
    val assetRelativePath: String get() = assetPath?.let { "stickers/$it" } ?: "stickers/$id.$extension"
}

internal data class StickerPack(val id: String, val name: String, val stickers: List<Sticker>)

internal data class LibrarySearchResult(
    val packs: List<StickerPack> = emptyList(),
    val stickers: List<Sticker> = emptyList(),
)

internal data class StickerLibrary(
    val stickers: List<Sticker> = emptyList(),
    val packs: List<StickerPack> = emptyList(),
    val builtIns: List<Sticker> = StickerCatalog.originals,
    val builtInPacks: List<StickerPack> = emptyList(),
) {
    fun looseStickers(): List<Sticker> {
        val packed = packs.flatMap { pack -> pack.stickers.map(Sticker::id) }.toHashSet()
        return stickers.filterNot { it.id in packed }
    }

    fun allStickers(): List<Sticker> = stickers + builtIns

    fun recentStickers(limit: Int = 30): List<Sticker> =
        allStickers()
            .filter { it.lastUsed > 0L }
            .sortedWith(compareByDescending<Sticker> { it.lastUsed }.thenBy { it.id })
            .take(limit)

    fun favoriteStickers(): List<Sticker> =
        allStickers()
            .filter { it.favorite }
            .sortedWith(
                compareByDescending<Sticker> { it.lastUsed }
                    .thenBy { it.name.lowercase(Locale.ROOT) }
                    .thenBy { it.id }
            )

    fun search(query: String): LibrarySearchResult {
        val normQuery = normalizeText(query)
        if (normQuery.isEmpty()) return LibrarySearchResult(packs, stickers)
        val foldedQuery = foldVietnamese(normQuery)
        fun matchesText(text: String): Boolean {
            val norm = normalizeText(text)
            return norm.contains(normQuery) || foldVietnamese(norm).contains(foldedQuery)
        }
        fun matchesSticker(sticker: Sticker): Boolean =
            matchesText(sticker.name) || sticker.terms.any(::matchesText)

        val matchedPacks = packs.filter { pack ->
            matchesText(pack.name) || pack.stickers.any(::matchesSticker)
        }
        val matchedStickers = stickers.filter(::matchesSticker)
        return LibrarySearchResult(matchedPacks, matchedStickers)
    }
}

internal object StickerCatalog {
    const val ORIGINALS_PACK_ID = "builtin:originals"

    val originals = listOf(
        pack("hello", "Xin chào", "xin chào", "chào bạn", "chào cậu", "chào", "hello", "👋"),
        pack("thanks", "Cảm ơn", "cảm ơn", "cám ơn", "cảm tạ", "thank you", "🙏"),
        pack("sorry", "Xin lỗi", "xin lỗi", "mình sai rồi", "sorry", "🙇"),
        pack("laugh", "Cười quá", "buồn cười", "vui quá", "haha", "hihi", "cười xỉu", "😂", "🤣"),
        pack("sad", "Buồn quá", "buồn quá", "thất vọng", "nhớ quá", "buồn", "😢", "😭"),
        pack("okay", "Đồng ý", "đồng ý", "được rồi", "ok luôn", "ok", "👍", "👌"),
        pack("cheer", "Cố lên", "cố lên", "chúc mừng", "giỏi quá", "tuyệt vời", "🎉", "💪"),
        pack("sleep", "Ngủ ngon", "ngủ ngon", "chúc ngủ ngon", "good night", "😴", "🌙"),
    ).flatten()

    val originalsPack = StickerPack(ORIGINALS_PACK_ID, "Thỏ Bông", originals)

    @Suppress("UNCHECKED_CAST")
    fun parseBuiltInPacks(jsonText: String): List<StickerPack> {
        val parsed = runCatching {
            val root = MiniJson.parse(jsonText) as? Map<String, Any?> ?: return@runCatching emptyList<StickerPack>()
            val arr = root["packs"] as? List<Any?> ?: return@runCatching emptyList<StickerPack>()
            val seenPackIds = HashSet<String>()
            val seenStickerIds = HashSet<String>()
            originals.forEach { seenStickerIds.add(it.id) }
            buildList {
                for (rawPack in arr) {
                    val obj = rawPack as? Map<String, Any?> ?: continue
                    val packId = (obj["id"] as? String)?.trim().orEmpty()
                    val packName = (obj["name"] as? String)?.trim().orEmpty()
                    if (packId.isEmpty() || packName.isEmpty() || packId == ORIGINALS_PACK_ID || !seenPackIds.add(packId)) {
                        continue
                    }
                    val itemsArr = obj["stickers"] as? List<Any?> ?: continue
                    val members = buildList {
                        for (rawItem in itemsArr) {
                            val item = rawItem as? Map<String, Any?> ?: continue
                            val id = (item["id"] as? String)?.trim().orEmpty()
                            val name = (item["name"] as? String)?.trim().orEmpty()
                            val file = (item["file"] as? String)?.trim().orEmpty()
                            val mime = (item["mime"] as? String)?.trim().orEmpty()
                            if (id.isEmpty() || '/' in id || '\\' in id || name.isEmpty() ||
                                file.isEmpty() || ".." in file || file.startsWith('/') || file.startsWith('\\')
                            ) {
                                continue
                            }
                            if (mime != PNG_MIME && mime != GIF_MIME && mime != WEBP_MIME) continue
                            if (!seenStickerIds.add(id)) continue
                            val rawTerms = (item["terms"] as? List<Any?>)
                                ?.mapNotNull { it as? String }
                                .orEmpty()
                            add(
                                Sticker(
                                    id = id,
                                    name = name,
                                    mime = mime,
                                    terms = dedupeTerms(rawTerms),
                                    asset = true,
                                    assetPath = file,
                                )
                            )
                        }
                    }
                    if (members.isNotEmpty()) add(StickerPack(packId, packName, members))
                }
            }
        }.getOrElse { emptyList() }
        return if (parsed.isEmpty()) listOf(originalsPack) else parsed + originalsPack
    }

    private fun pack(id: String, name: String, vararg terms: String): List<Sticker> =
        listOf(
            Sticker("$id-still", name, PNG_MIME, terms.toList(), asset = true),
            Sticker("$id-motion", name, GIF_MIME, terms.toList(), asset = true),
        )
}

private object MiniJson {
    fun parse(text: String): Any? = Parser(text).parseRoot()

    private class Parser(private val s: String) {
        private var pos = 0

        fun parseRoot(): Any? {
            skipWs()
            val value = parseValue()
            skipWs()
            if (pos != s.length) error("Unexpected trailing JSON content at $pos")
            return value
        }

        private fun parseValue(): Any? {
            skipWs()
            if (pos >= s.length) error("Unexpected end of JSON")
            return when (val ch = s[pos]) {
                '{' -> parseObject()
                '[' -> parseArray()
                '"' -> parseString()
                't' -> consumeLiteral("true", true)
                'f' -> consumeLiteral("false", false)
                'n' -> consumeLiteral("null", null)
                '-', in '0'..'9' -> parseNumber()
                else -> error("Unexpected JSON token '$ch' at $pos")
            }
        }

        private fun parseObject(): Map<String, Any?> {
            pos++ // '{'
            skipWs()
            val map = linkedMapOf<String, Any?>()
            if (pos < s.length && s[pos] == '}') {
                pos++
                return map
            }
            while (true) {
                skipWs()
                if (pos >= s.length || s[pos] != '"') error("Expected string key at $pos")
                val key = parseString()
                skipWs()
                if (pos >= s.length || s[pos] != ':') error("Expected ':' at $pos")
                pos++
                map[key] = parseValue()
                skipWs()
                if (pos >= s.length) error("Unterminated JSON object")
                when (s[pos]) {
                    ',' -> pos++
                    '}' -> {
                        pos++
                        return map
                    }
                    else -> error("Expected ',' or '}' at $pos")
                }
            }
        }

        private fun parseArray(): List<Any?> {
            pos++ // '['
            skipWs()
            val list = mutableListOf<Any?>()
            if (pos < s.length && s[pos] == ']') {
                pos++
                return list
            }
            while (true) {
                list.add(parseValue())
                skipWs()
                if (pos >= s.length) error("Unterminated JSON array")
                when (s[pos]) {
                    ',' -> pos++
                    ']' -> {
                        pos++
                        return list
                    }
                    else -> error("Expected ',' or ']' at $pos")
                }
            }
        }

        private fun parseString(): String {
            pos++ // '"'
            val sb = StringBuilder()
            while (pos < s.length) {
                val ch = s[pos++]
                when (ch) {
                    '"' -> return sb.toString()
                    '\\' -> {
                        if (pos >= s.length) error("Unterminated escape")
                        when (val esc = s[pos++]) {
                            '"', '\\', '/' -> sb.append(esc)
                            'b' -> sb.append('\b')
                            'f' -> sb.append('\u000C')
                            'n' -> sb.append('\n')
                            'r' -> sb.append('\r')
                            't' -> sb.append('\t')
                            'u' -> {
                                if (pos + 4 > s.length) error("Invalid unicode escape")
                                sb.append(s.substring(pos, pos + 4).toInt(16).toChar())
                                pos += 4
                            }
                            else -> error("Unknown escape '\\$esc'")
                        }
                    }
                    else -> sb.append(ch)
                }
            }
            error("Unterminated JSON string")
        }

        private fun parseNumber(): Number {
            val start = pos
            if (s[pos] == '-') pos++
            while (pos < s.length && s[pos] in '0'..'9') pos++
            var isFloat = false
            if (pos < s.length && s[pos] == '.') {
                isFloat = true
                pos++
                while (pos < s.length && s[pos] in '0'..'9') pos++
            }
            if (pos < s.length && (s[pos] == 'e' || s[pos] == 'E')) {
                isFloat = true
                pos++
                if (pos < s.length && (s[pos] == '+' || s[pos] == '-')) pos++
                while (pos < s.length && s[pos] in '0'..'9') pos++
            }
            val raw = s.substring(start, pos)
            return if (isFloat) raw.toDouble() else raw.toLong()
        }

        private fun <T> consumeLiteral(lit: String, value: T): T {
            if (!s.startsWith(lit, pos)) error("Expected $lit at $pos")
            pos += lit.length
            return value
        }

        private fun skipWs() {
            while (pos < s.length && s[pos] in " \t\r\n") pos++
        }
    }
}

private val whitespaceRegex = Regex("[\\s\\p{Z}]+")
private val combiningMarksRegex = Regex("\\p{M}+")
private val edgePunctuationRegex = Regex("^[\\p{P}\\s]+|[\\p{P}\\s]+$")
private val uuidRegex = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", RegexOption.IGNORE_CASE)
private val hexRegex = Regex("^[0-9a-f]{8,}$", RegexOption.IGNORE_CASE)
private val generatedNameRegex = Regex(
    "^(?:img|image|pic|picture|photo|sticker|gif|webp|png|zalo|file|untitled|item|pack|frame|anim|copy|fixture|download|screenshot|wa|fb)" +
        "(?:\\s+(?:img|image|pic|picture|photo|sticker|gif|webp|png|zalo|file|untitled|item|pack|frame|anim|copy|fixture|download|screenshot|wa|fb))*\\s+\\d+[a-z0-9]*(?:\\s+\\d+[a-z0-9]*)*$",
    RegexOption.IGNORE_CASE,
)

internal fun normalizeText(text: String): String =
    Normalizer.normalize(text, Normalizer.Form.NFC).lowercase(Locale.ROOT)
        .replace("\uFE0F", "").replace("\uFE0E", "")
        .replace(whitespaceRegex, " ").trim()

internal fun foldVietnamese(text: String): String =
    combiningMarksRegex.replace(Normalizer.normalize(text, Normalizer.Form.NFD), "")
        .replace('đ', 'd')

internal fun dedupeTerms(terms: Iterable<String>, limit: Int = 20): List<String> {
    val seen = HashSet<String>()
    val result = mutableListOf<String>()
    for (raw in terms) {
        val cleaned = raw.trim().take(60)
        if (cleaned.isBlank()) continue
        val key = normalizeText(cleaned)
        if (key.isEmpty() || !seen.add(key)) continue
        result.add(cleaned)
        if (result.size >= limit) break
    }
    return result
}

internal fun parseTermsInput(raw: String): List<String> =
    dedupeTerms(raw.split(',', '\n'))

internal fun extractInitialTermsFromFileName(fileName: String): List<String> {
    val base = fileName.substringBeforeLast('.', fileName).trim()
    if (base.isEmpty() || uuidRegex.containsMatchIn(base)) return emptyList()
    val cleaned = base
        .replace('-', ' ')
        .replace('_', ' ')
        .replace('.', ' ')
        .replace(edgePunctuationRegex, "")
        .replace(whitespaceRegex, " ")
        .trim()
    if (cleaned.length < 2 || cleaned.count(Char::isLetter) < 2) return emptyList()
    if (hexRegex.matches(cleaned) || generatedNameRegex.matches(cleaned)) return emptyList()
    return listOf(cleaned.take(60))
}

private val packIndexSuffixRegex = Regex("\\s+\\d+$")
private val packSegmentSplitRegex = Regex("[&\\-,|]+")
private val genericPackSegments = setOf(
    "stay at home", "life at vng", "360mobi", "stony mobi",
    "chuyện đời thường", "với các bạn", "và các bạn", "và đồng bọn", "và em",
)

private data class PackThemeRule(
    val exactCues: List<String> = emptyList(),
    val foldedCues: List<String> = emptyList(),
    val excludeExact: List<String> = emptyList(),
    val terms: List<String>,
)

private val packThemeRules = listOf(
    PackThemeRule(
        exactCues = listOf("chào"),
        foldedCues = listOf("say hi", "hello", "hi,"),
        terms = listOf("chào", "xin chào", "hi", "hello", "👋"),
    ),
    PackThemeRule(
        exactCues = listOf("tạm biệt"),
        foldedCues = listOf("bye"),
        terms = listOf("bye", "tạm biệt", "bai"),
    ),
    PackThemeRule(
        exactCues = listOf("ngủ", "gà gật"),
        foldedCues = listOf("good night"),
        terms = listOf("ngủ ngon", "buồn ngủ", "ngủ", "good night", "😴", "🌙"),
    ),
    PackThemeRule(
        exactCues = listOf("yêu"),
        foldedCues = listOf("love", "couple", "kiss", "sweet"),
        terms = listOf("yêu", "thương", "nhớ", "love", "❤️", "😍", "😘", "🥰"),
    ),
    PackThemeRule(
        exactCues = listOf("vui", "hài", "nhí nhố", "cà tưng", "tung tăng", "quẩy"),
        foldedCues = listOf("happy"),
        excludeExact = listOf("không vui"),
        terms = listOf("vui", "vui quá", "haha", "hihi", "cười", "buồn cười", "😂", "🤣", "😄", "😀"),
    ),
    PackThemeRule(
        exactCues = listOf("giận", "cáu", "nóng nảy", "cục súc"),
        terms = listOf("giận", "cáu", "bực", "tức", "😡", "😤"),
    ),
    PackThemeRule(
        exactCues = listOf("không vui", "buồn", "kêu ca"),
        terms = listOf("buồn", "buồn quá", "thất vọng", "chán", "khóc", "😢", "😭", "🥺"),
    ),
    PackThemeRule(
        exactCues = listOf("bất ngờ"),
        foldedCues = listOf("wow"),
        terms = listOf("wow", "bất ngờ", "trời ơi", "ủa", "😱", "😮"),
    ),
    PackThemeRule(
        exactCues = listOf("đi làm", "công sở", "văn phòng", "cột sống"),
        foldedCues = listOf("workaholic", "life at vng"),
        terms = listOf("đi làm", "công sở", "văn phòng", "làm việc", "mệt", "deadline", "lương", "ot"),
    ),
    PackThemeRule(
        exactCues = listOf("tết", "xuân"),
        terms = listOf("tết", "chúc mừng năm mới", "năm mới", "lì xì", "xuân", "🧧"),
    ),
    PackThemeRule(
        exactCues = listOf("giáng sinh"),
        foldedCues = listOf("christmas", "xmas"),
        terms = listOf("giáng sinh", "noel", "christmas", "🎄", "🎅"),
    ),
    PackThemeRule(
        exactCues = listOf("sinh nhật"),
        foldedCues = listOf("birthday"),
        terms = listOf("sinh nhật", "chúc mừng sinh nhật", "hpbd", "birthday", "🎂", "🎉"),
    ),
    PackThemeRule(
        exactCues = listOf("nghỉ lễ"),
        foldedCues = listOf("holiday", "summertime"),
        terms = listOf("nghỉ lễ", "đi chơi", "du lịch", "chill"),
    ),
    PackThemeRule(
        exactCues = listOf("vô tri", "ngáo", "lú lẫn", "ngốc", "xàm", "nhây", "nhạt", "giả trân", "tinh quái", "ra dẻ", "lý sự"),
        foldedCues = listOf("do tri", "zo tri"),
        terms = listOf("vô tri", "ngáo", "lú", "nhây", "nhạt", "ảo", "bó tay", "🤡"),
    ),
    PackThemeRule(
        exactCues = listOf("không cảm xúc"),
        terms = listOf("chán", "kệ", "bình thường", "😐", "😑"),
    ),
    PackThemeRule(
        exactCues = listOf("vô địch", "bóng đá", "siêu nhân", "bất bại", "mừng", "thiệp"),
        terms = listOf("cố lên", "chúc mừng", "vô địch", "tuyệt vời", "giỏi quá", "🎉", "💪", "⚽", "🏆"),
    ),
    PackThemeRule(
        exactCues = listOf("cảm ơn", "phật giáo", "thiệp"),
        foldedCues = listOf("thanks", "thank"),
        terms = listOf("cảm ơn", "cám ơn", "thanks", "bình an", "🙏"),
    ),
    PackThemeRule(
        exactCues = listOf("xin lỗi"),
        foldedCues = listOf("sorry"),
        terms = listOf("xin lỗi", "sorry", "🙇"),
    ),
    PackThemeRule(
        exactCues = listOf("đồng ý", "hư ngoan"),
        foldedCues = listOf("daily text"),
        terms = listOf("ok", "đồng ý", "được rồi", "👍", "👌"),
    ),
    PackThemeRule(
        exactCues = listOf("mèo", "méo", "meo"),
        foldedCues = listOf("cat", "neko"),
        terms = listOf("mèo", "meo", "cat", "🐱"),
    ),
    PackThemeRule(
        exactCues = listOf("thỏ"),
        foldedCues = listOf("rabbit", "usagi", "usagyuuun", "bunnie"),
        terms = listOf("thỏ", "🐰"),
    ),
    PackThemeRule(
        exactCues = listOf("chó", "cún", "cậu vàng"),
        foldedCues = listOf("puppy", "terrier", "scottie"),
        terms = listOf("chó", "cún", "🐶"),
    ),
    PackThemeRule(
        exactCues = listOf("gấu"),
        foldedCues = listOf("bear", "cubs", "betakkuma"),
        terms = listOf("gấu", "🐻"),
    ),
    PackThemeRule(
        exactCues = listOf("rồng"),
        foldedCues = listOf("draco", "pikalong"),
        terms = listOf("rồng", "🐉"),
    ),
    PackThemeRule(
        exactCues = listOf("hổ"),
        terms = listOf("hổ", "🐯"),
    ),
    PackThemeRule(
        exactCues = listOf("ếch"),
        foldedCues = listOf("frog"),
        terms = listOf("ếch", "🐸"),
    ),
    PackThemeRule(
        exactCues = listOf("cá văn phòng", "cá mặp", "icá"),
        terms = listOf("cá", "🐟"),
    ),
    PackThemeRule(
        exactCues = listOf("chim"),
        foldedCues = listOf("eagle", "peep", "piyo"),
        terms = listOf("chim", "🐦"),
    ),
    PackThemeRule(
        exactCues = listOf("mỏ vịt"),
        terms = listOf("vịt", "🦆"),
    ),
    PackThemeRule(
        exactCues = listOf("cánh cụt"),
        terms = listOf("cánh cụt", "🐧"),
    ),
    PackThemeRule(
        exactCues = listOf("hải cẩu"),
        terms = listOf("hải cẩu"),
    ),
    PackThemeRule(
        exactCues = listOf("sói"),
        foldedCues = listOf("wolf"),
        terms = listOf("sói"),
    ),
    PackThemeRule(
        exactCues = listOf("tỷ phú"),
        foldedCues = listOf("rich"),
        terms = listOf("giàu", "tiền", "lương", "💰"),
    ),
    PackThemeRule(
        exactCues = listOf("rau củ"),
        foldedCues = listOf("siukay", "pepero"),
        terms = listOf("ăn", "đói", "ngon", "😋"),
    ),
)

private fun isWordChar(char: Char): Boolean = char.isLetterOrDigit() || char == '_'

private fun containsCueWordAware(haystack: String, cue: String): Boolean {
    if (cue.isEmpty()) return false
    val checkLeft = isWordChar(cue.first())
    val checkRight = isWordChar(cue.last())
    var start = haystack.indexOf(cue)
    while (start >= 0) {
        val end = start + cue.length
        val leftOk = !checkLeft || start == 0 || !isWordChar(haystack[start - 1])
        val rightOk = !checkRight || end == haystack.length || !isWordChar(haystack[end])
        if (leftOk && rightOk) return true
        start = haystack.indexOf(cue, start + 1)
    }
    return false
}

internal fun extractPackNameTerms(packName: String): List<String> {
    val norm = normalizeText(packName)
    if (norm.isEmpty()) return emptyList()
    val result = mutableListOf<String>()

    val cleanedFull = norm.replace(packIndexSuffixRegex, "").trim()
    if (cleanedFull.length >= 2 && cleanedFull.count(Char::isLetter) >= 2) {
        result.add(cleanedFull)
    }

    for (rawSegment in norm.split(packSegmentSplitRegex)) {
        val cleaned = rawSegment
            .replace(edgePunctuationRegex, "")
            .replace(packIndexSuffixRegex, "")
            .trim()
        if (cleaned.count(Char::isLetter) >= 3 && cleaned !in genericPackSegments) {
            result.add(cleaned)
        }
    }
    return dedupeTerms(result, limit = 20)
}

internal fun extractPackThemeTerms(packName: String): List<String> {
    val norm = normalizeText(packName)
    if (norm.isEmpty()) return emptyList()
    val folded = foldVietnamese(norm)
    val result = mutableListOf<String>()
    for (rule in packThemeRules) {
        if (rule.excludeExact.any { containsCueWordAware(norm, it) }) continue
        if (rule.exactCues.any { containsCueWordAware(norm, it) } ||
            rule.foldedCues.any { containsCueWordAware(folded, it) }
        ) {
            result.addAll(rule.terms)
        }
    }
    return dedupeTerms(result, limit = 30)
}

internal fun extractPackTerms(packName: String): List<String> =
    dedupeTerms(extractPackNameTerms(packName) + extractPackThemeTerms(packName), limit = 40)

private val vietnameseExactSlang = mapOf(
    "bùn" to "buồn",
    "dỗi" to "giận",
    "ừ" to "ok",
    "ừa" to "ok",
    "đc" to "ok",
    "ủa" to "ủa",
    "hả" to "ủa",
    "đuối" to "mệt",
    "oải" to "mệt",
    "kệ" to "mặc kệ",
)

private val vietnameseFoldedSlang = mapOf(
    "ko" to "không",
    "k" to "không",
    "kh" to "không",
    "khum" to "không",
    "hok" to "không",
    "hem" to "không",
    "oke" to "ok",
    "okie" to "ok",
    "oki" to "ok",
    "okela" to "ok",
    "uk" to "ok",
    "uh" to "ok",
    "dc" to "ok",
    "chot" to "ok",
    "duyet" to "ok",
    "helo" to "chào",
    "hii" to "chào",
    "alo" to "chào",
    "lo" to "chào",
    "pp" to "bye",
    "bai" to "bye",
    "tks" to "cảm ơn",
    "tk" to "cảm ơn",
    "ty" to "cảm ơn",
    "tysm" to "cảm ơn",
    "sr" to "xin lỗi",
    "sry" to "xin lỗi",
    "xl" to "xin lỗi",
    "huhu" to "buồn",
    "hic" to "buồn",
    "hix" to "buồn",
    "t_t" to "buồn",
    "iu" to "yêu",
    "iuu" to "yêu",
    "tim" to "yêu",
    "quau" to "giận",
    "cay" to "giận",
    "g9" to "ngủ ngon",
    "gn" to "ngủ ngon",
    "kho" to "ngủ ngon",
    "cf" to "cà phê",
    "cafe" to "cà phê",
    "cmsn" to "sinh nhật",
    "hpbd" to "sinh nhật",
    "wtf" to "ủa",
    "omg" to "ủa",
    "vch" to "bất ngờ",
    "hbd" to "sinh nhật",
    "ib" to "nhắn tin",
    "rep" to "nhắn tin",
    "ot" to "đi làm",
    "dl" to "deadline",
    "ts" to "trà sữa",
    "bb" to "bye",
    "thg" to "thương",
    "ngum" to "ngủ ngon",
    "nan" to "chán",
    "ngap" to "buồn ngủ",
    "ngai" to "ngại",
    "nguong" to "ngại",
)

private val vietnameseModalParticles = setOf(
    "nha", "nhaa", "nhe", "nhae", "a", "oi", "ui", "qua", "lam", "ghe", "luon", "lun",
    "nhi", "ne", "nay", "roi", "rui", "chua", "voi", "ma", "di", "day", "nho", "ha",
    "vay", "hen", "dau", "nua", "thoi", "chu", "co", "ta", "nhiu", "nhieu", "nao",
)

private val vietnameseTrailingPronouns = setOf(
    "em", "anh", "ban", "cau", "minh", "tui", "toi", "may", "tao",
    "e", "a", "b", "m", "t", "vk", "ck", "be", "ng", "nguoi",
)

private val vietnameseTokenNorm = mapOf(
    "ko" to "khong",
    "k" to "khong",
    "kh" to "khong",
    "khum" to "khong",
    "hok" to "khong",
    "hem" to "khong",
    "hong" to "khong",
    "cha" to "khong",
    "chang" to "khong",
    "deo" to "khong",
    "eo" to "khong",
    "dc" to "duoc",
    "dk" to "duoc",
    "iu" to "yeu",
    "bik" to "biet",
    "bt" to "biet",
    "mik" to "minh",
    "mk" to "minh",
    "r" to "roi",
    "rui" to "roi",
    "wa" to "qua",
    "qa" to "qua",
    "nhiu" to "nhieu",
    "lun" to "luon",
    "thui" to "thoi",
    "hoy" to "thoi",
    "j" to "gi",
    "zi" to "gi",
    "z" to "vay",
    "v" to "vay",
    "ntn" to "nhu the nao",
    "e" to "em",
    "a" to "anh",
    "b" to "ban",
    "m" to "may",
    "t" to "tao",
    "tks" to "cam on",
    "tk" to "cam on",
    "ty" to "cam on",
    "tysm" to "cam on",
    "sr" to "xin loi",
    "sry" to "xin loi",
    "xl" to "xin loi",
    "pp" to "bye",
    "bb" to "bye",
    "bai" to "bye",
    "oke" to "ok",
    "okie" to "ok",
    "oki" to "ok",
    "okela" to "ok",
    "uk" to "ok",
    "uh" to "ok",
)

private data class ShortSentenceIntent(
    val targets: List<String>,
    val suppressInner: Boolean = false,
)

private val vietnameseShortSentences: Map<String, ShortSentenceIntent> = mapOf(
    // Negation / refusal / sulking intents (suppress affirmative inner suffix words like "đồng ý", "thích", "yêu", "ngủ")
    "khong dong y" to ShortSentenceIntent(listOf("từ chối", "không", "no", "lắc đầu", "không chịu"), suppressInner = true),
    "khong chap nhan" to ShortSentenceIntent(listOf("từ chối", "không", "no", "lắc đầu"), suppressInner = true),
    "khong duoc" to ShortSentenceIntent(listOf("từ chối", "không", "no", "lắc đầu"), suppressInner = true),
    "khong duoc dau" to ShortSentenceIntent(listOf("từ chối", "không", "no", "lắc đầu", "không chịu"), suppressInner = true),
    "khong chiu" to ShortSentenceIntent(listOf("không chịu", "dỗi", "từ chối", "giận", "lắc đầu", "không"), suppressInner = true),
    "khong chiu dau" to ShortSentenceIntent(listOf("không chịu", "dỗi", "từ chối", "giận", "lắc đầu", "không"), suppressInner = true),
    "khong chiu noi" to ShortSentenceIntent(listOf("chịu thua", "bó tay", "cạn lời", "tức", "dỗi"), suppressInner = true),
    "khong muon" to ShortSentenceIntent(listOf("từ chối", "không", "dỗi", "chê", "lắc đầu"), suppressInner = true),
    "khong muon dau" to ShortSentenceIntent(listOf("từ chối", "không", "dỗi", "chê", "lắc đầu"), suppressInner = true),
    "khong them" to ShortSentenceIntent(listOf("không thèm", "dỗi", "chê", "từ chối", "khinh"), suppressInner = true),
    "khong them dau" to ShortSentenceIntent(listOf("không thèm", "dỗi", "chê", "từ chối", "khinh"), suppressInner = true),
    "khong can" to ShortSentenceIntent(listOf("từ chối", "không", "bơ đi", "chê"), suppressInner = true),
    "khong can dau" to ShortSentenceIntent(listOf("từ chối", "không", "bơ đi", "chê"), suppressInner = true),
    "khong thich" to ShortSentenceIntent(listOf("chê", "từ chối", "không", "ghét", "dỗi"), suppressInner = true),
    "khong thich dau" to ShortSentenceIntent(listOf("chê", "từ chối", "không", "ghét", "dỗi"), suppressInner = true),
    "khong yeu" to ShortSentenceIntent(listOf("tan vỡ", "đau lòng", "từ chối", "buồn", "dỗi"), suppressInner = true),
    "het yeu" to ShortSentenceIntent(listOf("tan vỡ", "đau lòng", "từ chối", "buồn"), suppressInner = true),
    "khong thuong" to ShortSentenceIntent(listOf("tủi thân", "buồn", "dỗi", "khóc"), suppressInner = true),
    "khong vui" to ShortSentenceIntent(listOf("buồn", "tủi thân", "mệt", "khóc", "chán"), suppressInner = true),
    "khong on" to ShortSentenceIntent(listOf("không ổn", "buồn", "mệt", "toang rồi", "xỉu"), suppressInner = true),
    "khong on roi" to ShortSentenceIntent(listOf("không ổn", "toang rồi", "bất lực", "xỉu", "buồn"), suppressInner = true),
    "khong biet" to ShortSentenceIntent(listOf("bó tay", "ngơ ngác", "hỏi chấm", "không hiểu", "cạn lời"), suppressInner = true),
    "khong biet nua" to ShortSentenceIntent(listOf("bó tay", "bất lực", "ngơ ngác", "cạn lời"), suppressInner = true),
    "khong hieu" to ShortSentenceIntent(listOf("không hiểu", "hỏi chấm", "ngơ ngác", "ủa", "bó tay"), suppressInner = true),
    "khong hieu noi" to ShortSentenceIntent(listOf("không hiểu", "hỏi chấm", "cạn lời", "bó tay"), suppressInner = true),
    "khong tin" to ShortSentenceIntent(listOf("không tin", "sốc", "ngạc nhiên", "bất ngờ", "cạn lời"), suppressInner = true),
    "khong tin noi" to ShortSentenceIntent(listOf("không tin", "sốc", "chấn động", "cạn lời"), suppressInner = true),
    "khong the nao" to ShortSentenceIntent(listOf("không thể nào", "sốc", "ngạc nhiên", "hết hồn"), suppressInner = true),
    "khong quan tam" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt", "dỗi", "cạn lời"), suppressInner = true),
    "mac ke" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt", "dỗi", "cạn lời"), suppressInner = true),
    "ke em" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt", "dỗi"), suppressInner = true),
    "ke anh" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt", "dỗi"), suppressInner = true),
    "ke ban" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt"), suppressInner = true),
    "ke may" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt"), suppressInner = true),
    "ke tao" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt"), suppressInner = true),
    "ke no" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt"), suppressInner = true),
    "ke di" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "nhún vai"), suppressInner = true),
    "ke xac" to ShortSentenceIntent(listOf("mặc kệ", "kệ", "bơ đi", "lạnh nhạt"), suppressInner = true),
    "khong lien quan" to ShortSentenceIntent(listOf("mặc kệ", "bơ đi", "nhún vai", "lạnh nhạt"), suppressInner = true),
    "bo di" to ShortSentenceIntent(listOf("mặc kệ", "bơ đi", "kệ", "nhún vai"), suppressInner = true),
    "thoi bo di" to ShortSentenceIntent(listOf("mặc kệ", "bó tay", "thở dài", "buông xuôi"), suppressInner = true),
    "khong ngu duoc" to ShortSentenceIntent(listOf("mất ngủ", "thức đêm", "mệt", "buồn ngủ"), suppressInner = true),
    "khong sao" to ShortSentenceIntent(listOf("ok", "ổn mà", "không sao", "cười mỉm"), suppressInner = true),
    "khong sao dau" to ShortSentenceIntent(listOf("ok", "ổn mà", "không sao", "cười mỉm"), suppressInner = true),
    "khong co gi" to ShortSentenceIntent(listOf("ok", "không sao", "cười mỉm", "thân thiện"), suppressInner = true),
    "khong ranh" to ShortSentenceIntent(listOf("bận", "từ chối", "không", "bận rộn"), suppressInner = true),
    "khong choi nua" to ShortSentenceIntent(listOf("dỗi", "từ chối", "nghỉ chơi", "bỏ cuộc"), suppressInner = true),
    "khong bao gio" to ShortSentenceIntent(listOf("từ chối", "không", "đừng hòng", "lắc đầu"), suppressInner = true),
    "dung hong" to ShortSentenceIntent(listOf("đừng hòng", "từ chối", "không", "lắc đầu"), suppressInner = true),
    "het tien" to ShortSentenceIntent(listOf("hết tiền", "viêm màng túi", "khóc", "buồn"), suppressInner = true),
    "het tien roi" to ShortSentenceIntent(listOf("hết tiền", "viêm màng túi", "khóc", "buồn"), suppressInner = true),
    "het cuu" to ShortSentenceIntent(listOf("hết cứu", "cạn lời", "bó tay", "xỉu"), suppressInner = true),
    "het cuu noi" to ShortSentenceIntent(listOf("hết cứu", "cạn lời", "bó tay", "xỉu"), suppressInner = true),
    "het noi noi" to ShortSentenceIntent(listOf("cạn lời", "hết nói nổi", "bó tay", "im lặng"), suppressInner = true),
    "bo tay roi" to ShortSentenceIntent(listOf("bó tay", "bất lực", "cạn lời", "thở dài"), suppressInner = true),
    "het pin" to ShortSentenceIntent(listOf("hết pin", "mệt mỏi", "kiệt sức", "buồn ngủ"), suppressInner = true),
    "het pin roi" to ShortSentenceIntent(listOf("hết pin", "mệt mỏi", "kiệt sức", "buồn ngủ"), suppressInner = true),
    "het suc" to ShortSentenceIntent(listOf("kiệt sức", "hết pin", "mệt mỏi", "oải"), suppressInner = true),
    "dung di" to ShortSentenceIntent(listOf("đừng đi", "níu kéo", "buồn", "khóc"), suppressInner = true),
    "dung bo" to ShortSentenceIntent(listOf("đừng đi", "níu kéo", "tủi thân", "khóc"), suppressInner = true),
    "dung buon" to ShortSentenceIntent(listOf("an ủi", "ôm", "thương", "vỗ về"), suppressInner = true),
    "dung khoc" to ShortSentenceIntent(listOf("an ủi", "ôm", "thương", "vỗ về"), suppressInner = true),
    "dung gian" to ShortSentenceIntent(listOf("xin lỗi", "an ủi", "ôm", "làm hòa"), suppressInner = true),
    "dung noi nua" to ShortSentenceIntent(listOf("đừng nói nữa", "im đi", "im lặng", "cạn lời"), suppressInner = true),
    "im di" to ShortSentenceIntent(listOf("im đi", "im lặng", "khóa miệng", "đừng nói nữa"), suppressInner = true),
    "im lang di" to ShortSentenceIntent(listOf("im lặng", "im đi", "suỵt", "đừng nói nữa"), suppressInner = true),
    "ngung ngay" to ShortSentenceIntent(listOf("đừng nói nữa", "dừng lại", "cảnh cáo", "im đi"), suppressInner = true),

    // Greetings, reactions, love, humor, daily life (2-4 words)
    "he lo" to ShortSentenceIntent(listOf("chào", "xin chào")),
    "bai bai" to ShortSentenceIntent(listOf("bye", "tạm biệt")),
    "da ta" to ShortSentenceIntent(listOf("cảm ơn")),
    "mac cuoi" to ShortSentenceIntent(listOf("haha", "cười xỉu")),
    "chao buoi sang" to ShortSentenceIntent(listOf("chào", "xin chào", "ngày mới")),
    "chuc ngu ngon" to ShortSentenceIntent(listOf("ngủ ngon", "chúc ngủ ngon", "good night")),
    "di ngu day" to ShortSentenceIntent(listOf("đi ngủ", "ngủ ngon", "buồn ngủ")),
    "buon ngu qua" to ShortSentenceIntent(listOf("buồn ngủ", "ngủ gật", "ngáp", "ngủ ngon")),
    "cam on nhieu" to ShortSentenceIntent(listOf("cảm ơn", "cảm ơn nhiều", "thank you")),
    "cam on ban" to ShortSentenceIntent(listOf("cảm ơn", "cảm ơn nhiều", "thank you")),
    "xin loi nha" to ShortSentenceIntent(listOf("xin lỗi", "sorry", "tủi thân")),
    "xin loi ma" to ShortSentenceIntent(listOf("xin lỗi", "sorry", "tủi thân")),
    "tha loi cho" to ShortSentenceIntent(listOf("xin lỗi", "làm ơn", "tủi thân")),
    "chuc mung sinh nhat" to ShortSentenceIntent(listOf("sinh nhật", "chúc mừng sinh nhật", "bánh kem")),
    "chuc mung nam moi" to ShortSentenceIntent(listOf("chúc mừng năm mới", "tết", "lì xì")),
    "cuoi xiu luon" to ShortSentenceIntent(listOf("cười xỉu", "cười ra nước mắt", "haha")),
    "cuoi dau bung" to ShortSentenceIntent(listOf("cười xỉu", "cười ra nước mắt", "haha")),
    "cuoi ra nuoc mat" to ShortSentenceIntent(listOf("cười ra nước mắt", "cười xỉu", "haha")),
    "hai qua troi" to ShortSentenceIntent(listOf("cười xỉu", "buồn cười", "haha")),
    "dinh cua chop" to ShortSentenceIntent(listOf("đỉnh", "mãi đỉnh", "tuyệt vời", "666")),
    "dinh noc kich tran" to ShortSentenceIntent(listOf("đỉnh", "mãi đỉnh", "tuyệt vời", "666")),
    "qua dinh luon" to ShortSentenceIntent(listOf("đỉnh", "quá đỉnh", "tuyệt vời", "666")),
    "gioi qua troi" to ShortSentenceIntent(listOf("giỏi quá", "tuyệt vời", "vỗ tay", "đỉnh")),
    "tuyet voi qua" to ShortSentenceIntent(listOf("tuyệt vời", "hoan hô", "vỗ tay", "đỉnh")),
    "chot don luon" to ShortSentenceIntent(listOf("chốt đơn", "ok", "đồng ý")),
    "duyet luon" to ShortSentenceIntent(listOf("duyệt", "ok", "đồng ý")),
    "ok luon" to ShortSentenceIntent(listOf("ok", "đồng ý", "chốt")),
    "trien luon" to ShortSentenceIntent(listOf("triển luôn", "ok", "chiến thôi")),
    "hong bien voi" to ShortSentenceIntent(listOf("hóng biến", "hóng drama", "ăn dưa")),
    "lot dep hong" to ShortSentenceIntent(listOf("hóng biến", "lót dép hóng", "ăn dưa")),
    "ke nghe xem" to ShortSentenceIntent(listOf("hóng biến", "để nghe thử", "ăn dưa")),
    "that khong vay" to ShortSentenceIntent(listOf("thật hay đùa", "hỏi chấm", "ngạc nhiên", "ủa")),
    "ua la sao" to ShortSentenceIntent(listOf("ủa", "hỏi chấm", "không hiểu", "ngơ ngác")),
    "cai gi vay" to ShortSentenceIntent(listOf("cái gì", "ủa", "hỏi chấm", "bất ngờ")),
    "troi dat oi" to ShortSentenceIntent(listOf("trời ơi", "sốc", "bất ngờ", "hết hồn")),
    "oi gioi oi" to ShortSentenceIntent(listOf("trời ơi", "ối giời ơi", "sốc", "bất ngờ")),
    "xu ca na" to ShortSentenceIntent(listOf("xu cà na", "xui xẻo", "toang rồi", "khóc")),
    "toang that roi" to ShortSentenceIntent(listOf("toang rồi", "hết cứu", "xong đời", "sốc")),
    "toang mat roi" to ShortSentenceIntent(listOf("toang rồi", "hết cứu", "xong đời", "sốc")),
    "yeu qua di" to ShortSentenceIntent(listOf("yêu", "thả tim", "mắt trái tim", "dễ thương")),
    "yeu nhieu lam" to ShortSentenceIntent(listOf("yêu", "thả tim", "yêu nhiều lắm", "mắt trái tim")),
    "thuong qua di" to ShortSentenceIntent(listOf("thương", "ôm", "dễ thương", "yêu")),
    "ngoan xinh yeu" to ShortSentenceIntent(listOf("ngoan xinh yêu", "dễ thương", "thương", "yêu")),
    "nho qua di" to ShortSentenceIntent(listOf("nhớ", "nhớ quá", "yêu", "buồn")),
    "nho nhieu lam" to ShortSentenceIntent(listOf("nhớ", "nhớ quá", "yêu", "buồn")),
    "om mot cai" to ShortSentenceIntent(listOf("ôm", "ôm chặt", "an ủi")),
    "om cai nao" to ShortSentenceIntent(listOf("ôm", "ôm chặt", "an ủi")),
    "cho om cai" to ShortSentenceIntent(listOf("ôm", "xin ôm", "ôm cái nào")),
    "hon mot cai" to ShortSentenceIntent(listOf("hôn", "chụt chụt", "hôn gió")),
    "thom mot cai" to ShortSentenceIntent(listOf("hôn", "chụt chụt", "thơm má")),
    "doi bung qua" to ShortSentenceIntent(listOf("đói bụng", "muốn ăn", "thèm")),
    "di an com" to ShortSentenceIntent(listOf("ăn cơm", "đói bụng", "thèm")),
    "uong tra sua" to ShortSentenceIntent(listOf("trà sữa", "uống trà sữa")),
    "uong ca phe" to ShortSentenceIntent(listOf("cà phê", "uống cà phê")),
    "met qua di" to ShortSentenceIntent(listOf("mệt", "mệt mỏi", "oải")),
    "met moi qua" to ShortSentenceIntent(listOf("mệt mỏi", "mệt", "kiệt sức")),
    "chay deadline" to ShortSentenceIntent(listOf("deadline", "chạy deadline", "đi làm", "mệt")),
    "co len nha" to ShortSentenceIntent(listOf("cố lên", "fighting")),
    "tam biet nha" to ShortSentenceIntent(listOf("tạm biệt", "bye", "gặp lại sau")),
    "gap lai sau" to ShortSentenceIntent(listOf("gặp lại sau", "tạm biệt", "bye")),
    "doi chut nha" to ShortSentenceIntent(listOf("tới liền đây", "chờ", "đang chạy")),
    "sap toi roi" to ShortSentenceIntent(listOf("tới liền đây", "sắp tới", "đang chạy")),
    "dang di toi" to ShortSentenceIntent(listOf("tới liền đây", "đang chạy")),
)

private fun collapseElongation(text: String): String {
    if (text.length <= 2) return text
    val out = StringBuilder(text.length)
    var prev = '\u0000'
    for (ch in text) {
        if (ch != prev) {
            out.append(ch)
            prev = ch
        }
    }
    return out.toString()
}

private fun collapseLaughRepeat(foldedToken: String): String? {
    if (foldedToken.length < 4) return null
    if (foldedToken.all { it == 'k' }) return "haha"
    val pairs = listOf("ha", "he", "hi", "ka")
    if (foldedToken.length % 2 == 0) {
        val unit = foldedToken.substring(0, 2)
        if (unit in pairs) {
            var allMatch = true
            var i = 2
            while (i < foldedToken.length) {
                if (foldedToken[i] != unit[0] || foldedToken[i + 1] != unit[1]) {
                    allMatch = false
                    break
                }
                i += 2
            }
            if (allMatch) return "haha"
        }
    }
    return null
}

private fun joinWordTokens(raw: String): String {
    val norm = normalizeText(raw)
    if (norm.isEmpty()) return ""
    val out = StringBuilder(norm.length)
    var inWord = false
    var needSpace = false
    for (ch in norm) {
        if (isWordChar(ch)) {
            if (!inWord && needSpace) out.append(' ')
            out.append(ch)
            inWord = true
            needSpace = false
        } else if (inWord) {
            inWord = false
            needSpace = true
        }
    }
    return out.toString()
}

internal class SuggestionEngine(library: StickerLibrary) {
    constructor(stickers: List<Sticker>) : this(
        StickerLibrary(stickers = stickers, packs = emptyList(), builtIns = emptyList()),
    )

    private data class Match(val end: Int, val wordCount: Int, val length: Int, val exact: Boolean)
    private data class TermEntry(
        val literalKey: String,
        val foldedKey: String,
        val directTargets: MutableList<Int> = mutableListOf(),
        val packNameTargets: MutableList<Int> = mutableListOf(),
        val packThemeTargets: MutableList<Int> = mutableListOf(),
    )
    private data class PreSortedPack(
        val index: Int,
        val name: String,
        val sortedStickers: List<Sticker>,
        val hasStickerTags: Boolean,
        val maxFavorite: Boolean,
        val maxUseCount: Int,
        val maxLastUsed: Long,
    )
    private data class Candidate(val sticker: Sticker, val order: Int, val primaryPackId: String?, var match: Match)
    private data class PackCandidate(val pack: PreSortedPack, var match: Match)
    private data class ClauseToken(
        val exact: String,
        val folded: String,
        val collapsed: String,
        val canonical: String,
        val end: Int,
    )

    private val directStickers: List<Sticker>
    private val primaryPackByStickerId: Map<String, String>
    private val preSortedPacks: List<PreSortedPack>
    private val phraseMap: Map<String, List<TermEntry>>
    private val emojiMap: Map<String, TermEntry>
    private val matchOrder = compareBy<Match>({ it.end }, { it.wordCount }, { it.length }, { it.exact })

    init {
        val seenIds = HashSet<String>()
        directStickers = buildList {
            for (sticker in library.stickers + library.builtIns) {
                if (sticker.terms.isNotEmpty() && seenIds.add(sticker.id)) add(sticker)
            }
        }
        val combinedPacks = library.packs + library.builtInPacks
        val packLookup = HashMap<String, String>(library.stickers.size + library.builtIns.size)
        preSortedPacks = combinedPacks.filter { it.stickers.isNotEmpty() }.mapIndexed { idx, pack ->
            var maxFav = false
            var maxUses = 0
            var maxUsed = 0L
            var hasTags = false
            for (s in pack.stickers) {
                packLookup.putIfAbsent(s.id, pack.id)
                if (s.favorite) maxFav = true
                if (s.useCount > maxUses) maxUses = s.useCount
                if (s.lastUsed > maxUsed) maxUsed = s.lastUsed
                if (s.terms.isNotEmpty()) hasTags = true
            }
            val sorted = pack.stickers.sortedWith(
                compareByDescending<Sticker> { it.favorite }
                    .thenByDescending { it.useCount }
                    .thenByDescending { it.lastUsed }
            )
            PreSortedPack(idx, pack.name, sorted, hasTags, maxFav, maxUses, maxUsed)
        }
        primaryPackByStickerId = packLookup

        val phraseEntries = linkedMapOf<Pair<String, String>, TermEntry>()
        val phrasesByFolded = hashMapOf<String, MutableList<TermEntry>>()
        val nonWordMap = hashMapOf<String, TermEntry>()

        fun entryForWordPhrase(raw: String): TermEntry? {
            val exact = joinWordTokens(raw)
            if (exact.isEmpty()) return null
            val folded = foldVietnamese(exact)
            val key = exact to folded
            return phraseEntries.getOrPut(key) {
                TermEntry(exact, folded).also {
                    phrasesByFolded.getOrPut(folded) { mutableListOf() }.add(it)
                }
            }
        }

        fun entryForEmoji(raw: String): TermEntry? {
            val literal = normalizeText(raw)
            if (literal.isEmpty()) return null
            val folded = foldVietnamese(literal)
            return nonWordMap.getOrPut(literal) { TermEntry(literal, folded) }
        }

        for ((idx, sticker) in directStickers.withIndex()) {
            val seenPhrase = HashSet<TermEntry>()
            val seenEmoji = HashSet<TermEntry>()
            for (raw in sticker.terms) {
                if (raw.any(::isWordChar)) {
                    val e = entryForWordPhrase(raw) ?: continue
                    if (seenPhrase.add(e)) e.directTargets.add(idx)
                } else {
                    val e = entryForEmoji(raw) ?: continue
                    if (seenEmoji.add(e)) e.directTargets.add(idx)
                }
            }
        }

        for (pack in preSortedPacks) {
            val seenName = HashSet<TermEntry>()
            for (raw in extractPackNameTerms(pack.name)) {
                if (raw.any(::isWordChar)) {
                    val e = entryForWordPhrase(raw) ?: continue
                    if (seenName.add(e)) e.packNameTargets.add(pack.index)
                }
            }
            val seenTheme = HashSet<TermEntry>()
            for (raw in extractPackThemeTerms(pack.name)) {
                if (raw.any(::isWordChar)) {
                    val e = entryForWordPhrase(raw) ?: continue
                    if (seenTheme.add(e)) e.packThemeTargets.add(pack.index)
                } else {
                    val e = entryForEmoji(raw) ?: continue
                    if (seenTheme.add(e)) e.packThemeTargets.add(pack.index)
                }
            }
        }

        for (slot in phraseEntries.values) {
            finalizeDirectTargets(slot.directTargets)
        }
        for (slot in nonWordMap.values) {
            finalizeDirectTargets(slot.directTargets)
        }

        phraseMap = phrasesByFolded
        emojiMap = nonWordMap
    }

    private fun finalizeDirectTargets(targets: MutableList<Int>) {
        if (targets.size <= 1) return
        targets.sortWith(
            compareByDescending<Int> { !directStickers[it].asset }
                .thenByDescending { directStickers[it].favorite }
                .thenByDescending { directStickers[it].useCount }
                .thenByDescending { directStickers[it].lastUsed }
                .thenBy { it }
        )
        if (targets.size <= MAX_DIRECT_PER_TERM) return
        val perPack = HashMap<String, Int>()
        val selected = ArrayList<Int>(MAX_DIRECT_PER_TERM)
        val deferred = ArrayList<Int>(MAX_DIRECT_PER_TERM)
        for (idx in targets) {
            val pid = primaryPackByStickerId[directStickers[idx].id]
            if (pid == null || (perPack[pid] ?: 0) < 2) {
                selected.add(idx)
                if (pid != null) perPack[pid] = (perPack[pid] ?: 0) + 1
                if (selected.size >= MAX_DIRECT_PER_TERM) break
            } else if (deferred.size < MAX_DIRECT_PER_TERM) {
                deferred.add(idx)
            }
        }
        var dIdx = 0
        while (selected.size < MAX_DIRECT_PER_TERM && dIdx < deferred.size) {
            selected.add(deferred[dIdx++])
        }
        targets.clear()
        targets.addAll(selected)
    }

    fun suggest(context: String, limit: Int = DEFAULT_LIMIT): List<Sticker> {
        if (context.isBlank() || limit <= 0) return emptyList()
        val window = boundedWindow(context, MAX_CONTEXT_WINDOW)
        val clause = extractActiveClause(window)
        if (clause.isEmpty()) return emptyList()

        val norm = normalizeText(clause)
        if (norm.isEmpty()) return emptyList()

        val directBest = HashMap<Int, Candidate>()
        val packNameBest = HashMap<Int, PackCandidate>()
        val packThemeBest = HashMap<Int, PackCandidate>()

        fun recordMatch(entry: TermEntry, match: Match) {
            for (stickerIdx in entry.directTargets) {
                val existing = directBest[stickerIdx]
                if (existing == null || matchOrder.compare(match, existing.match) > 0) {
                    if (existing == null) {
                        val s = directStickers[stickerIdx]
                        directBest[stickerIdx] = Candidate(s, stickerIdx, primaryPackByStickerId[s.id], match)
                    } else {
                        existing.match = match
                    }
                }
            }
            for (packIdx in entry.packNameTargets) {
                val existing = packNameBest[packIdx]
                if (existing == null || matchOrder.compare(match, existing.match) > 0) {
                    if (existing == null) {
                        packNameBest[packIdx] = PackCandidate(preSortedPacks[packIdx], match)
                    } else {
                        existing.match = match
                    }
                }
            }
            for (packIdx in entry.packThemeTargets) {
                val pack = preSortedPacks[packIdx]
                if (pack.hasStickerTags) continue
                val existing = packThemeBest[packIdx]
                if (existing == null || matchOrder.compare(match, existing.match) > 0) {
                    if (existing == null) {
                        packThemeBest[packIdx] = PackCandidate(pack, match)
                    } else {
                        existing.match = match
                    }
                }
            }
        }

        fun lookupPhrase(foldedKey: String, exactCandidate: String?, wordCount: Int, endOffset: Int) {
            val entries = phraseMap[foldedKey] ?: return
            for (entry in entries) {
                val isExact = exactCandidate != null && entry.literalKey == exactCandidate
                recordMatch(entry, Match(endOffset, wordCount, foldedKey.length, isExact))
            }
        }

        // 1. Scan non-word emojis & inline emoticons (<3, =)), :)), :( ) in active clause
        if (emojiMap.isNotEmpty() && norm.any { !isWordChar(it) && !it.isWhitespace() }) {
            var i = 0
            while (i < norm.length) {
                val cp = norm.codePointAt(i)
                val cc = Character.charCount(cp)
                if (!(Character.isLetterOrDigit(cp) || cp == '_'.code) && !Character.isWhitespace(cp)) {
                    val prevCh = norm.getOrNull(i - 1)
                    val nextCh = norm.getOrNull(i + cc)
                    if (prevCh != '\u200D' && nextCh != '\u200D') {
                        val single = norm.substring(i, i + cc)
                        emojiMap[single]?.let { recordMatch(it, Match(i + cc, 1, cc, true)) }
                    }
                }
                i += cc
            }
        }
        checkInlineEmoticon(norm, ::lookupPhrase)

        // 2. Tokenize active clause into words + match active-suffix word windows (up to 4-word short sentences),
        //    trailing modal/pronoun trimming, teencode canonicalization, and negation polarity suppression
        val tokens = tokenizeClause(norm)
        if (tokens.isNotEmpty()) {
            val n = tokens.size
            val candidateEnds = buildList {
                add(n)
                var trim = n
                var steps = 0
                while (trim > 1 && steps < 3) {
                    val last = tokens[trim - 1]
                    val isTrailing = last.folded in vietnameseModalParticles ||
                        last.collapsed in vietnameseModalParticles ||
                        last.folded in vietnameseTrailingPronouns ||
                        last.collapsed in vietnameseTrailingPronouns
                    if (!isTrailing) break
                    trim--
                    steps++
                    add(trim)
                }
            }

            // Detect the earliest negation/short-sentence span that suppresses inner affirmative suffix matches
            var suppressedFromStart = Int.MAX_VALUE
            for (endIdx in candidateEnds) {
                val minStart = (endIdx - MAX_SUFFIX_WORDS).coerceAtLeast(0)
                for (startIdx in minStart until (endIdx - 1)) {
                    val wc = endIdx - startIdx
                    if (wc !in 2..4) continue
                    val fj = joinTokensFolded(tokens, startIdx, endIdx, useCollapsed = false)
                    val cj = joinTokensFolded(tokens, startIdx, endIdx, useCollapsed = true)
                    val nj = joinTokensCanonical(tokens, startIdx, endIdx)
                    val hit = vietnameseShortSentences[fj]
                        ?: vietnameseShortSentences[cj]
                        ?: vietnameseShortSentences[nj]
                    if (hit?.suppressInner == true) {
                        suppressedFromStart = minOf(suppressedFromStart, startIdx)
                    }
                }
            }

            val effectiveEndOffset = tokens.last().end
            for (endIdx in candidateEnds) {
                val minStart = (endIdx - MAX_SUFFIX_WORDS).coerceAtLeast(0)
                for (startIdx in minStart until endIdx) {
                    if (startIdx > suppressedFromStart) continue
                    val wordCount = endIdx - startIdx
                    if (wordCount == 1) {
                        val tok = tokens[startIdx]
                        lookupPhrase(tok.folded, tok.exact, 1, effectiveEndOffset)
                        if (tok.collapsed != tok.folded) {
                            lookupPhrase(tok.collapsed, tok.collapsed, 1, effectiveEndOffset)
                        }
                        val slang = slangCanonical(tok.exact, tok.folded, tok.collapsed)
                        if (slang != null) {
                            val slangFolded = foldVietnamese(slang)
                            val slangWords = slangFolded.count { it == ' ' } + 1
                            lookupPhrase(slangFolded, slang, slangWords, effectiveEndOffset)
                        }
                    } else {
                        val exactJoined = joinTokensExact(tokens, startIdx, endIdx)
                        val foldedJoined = joinTokensFolded(tokens, startIdx, endIdx, useCollapsed = false)
                        lookupPhrase(foldedJoined, exactJoined, wordCount, effectiveEndOffset)
                        val collapsedJoined = joinTokensFolded(tokens, startIdx, endIdx, useCollapsed = true)
                        if (collapsedJoined != foldedJoined) {
                            lookupPhrase(collapsedJoined, null, wordCount, effectiveEndOffset)
                        }
                        val canonicalJoined = joinTokensCanonical(tokens, startIdx, endIdx)
                        if (canonicalJoined != foldedJoined && canonicalJoined != collapsedJoined) {
                            lookupPhrase(canonicalJoined, null, wordCount, effectiveEndOffset)
                        }
                        if (wordCount in 2..4) {
                            val intent = vietnameseShortSentences[foldedJoined]
                                ?: vietnameseShortSentences[collapsedJoined]
                                ?: vietnameseShortSentences[canonicalJoined]
                            if (intent != null) {
                                for (target in intent.targets) {
                                    lookupPhrase(foldVietnamese(target), target, wordCount, effectiveEndOffset)
                                }
                            }
                        }
                    }
                }
            }
        }

        if (directBest.isEmpty() && packNameBest.isEmpty() && packThemeBest.isEmpty()) return emptyList()

        val results = ArrayList<Sticker>(limit)
        val seenIds = HashSet<String>(limit * 2)

        // Tier 1: Exact per-sticker keyword/tag/caption matches (habit + user-first ranking, diverse across packs)
        if (directBest.isNotEmpty()) {
            val sortedDirect = directBest.values.sortedWith(
                compareByDescending<Candidate> { it.match.end }
                    .thenByDescending { it.match.wordCount }
                    .thenByDescending { it.match.length }
                    .thenByDescending { it.match.exact }
                    .thenByDescending { !it.sticker.asset }
                    .thenByDescending { it.sticker.favorite }
                    .thenByDescending { it.sticker.useCount }
                    .thenByDescending { it.sticker.lastUsed }
                    .thenBy { it.order }
            )
            val distinctPacks = sortedDirect.mapNotNullTo(HashSet()) { it.primaryPackId }.size
            if (distinctPacks >= 4) {
                val perPackCount = HashMap<String, Int>()
                val deferred = ArrayList<Candidate>()
                for (candidate in sortedDirect) {
                    if (results.size >= limit) break
                    val pid = candidate.primaryPackId
                    if (pid == null) {
                        if (seenIds.add(candidate.sticker.id)) results.add(candidate.sticker)
                    } else {
                        val cnt = perPackCount[pid] ?: 0
                        if (cnt < 2) {
                            if (seenIds.add(candidate.sticker.id)) {
                                results.add(candidate.sticker)
                                perPackCount[pid] = cnt + 1
                            }
                        } else {
                            deferred.add(candidate)
                        }
                    }
                }
                for (candidate in deferred) {
                    if (results.size >= limit) break
                    if (seenIds.add(candidate.sticker.id)) results.add(candidate.sticker)
                }
            } else {
                for (candidate in sortedDirect) {
                    if (results.size >= limit) break
                    if (seenIds.add(candidate.sticker.id)) results.add(candidate.sticker)
                }
            }
        }

        // Tier 2: Pack / character name matches (e.g. "betakkuma", "gà gật", "quỳnh aka")
        if (results.size < limit && packNameBest.isNotEmpty()) {
            appendPackMatchesRoundRobin(packNameBest.values, limit, seenIds, results)
        }

        // Tier 3: Coarse pack-theme fallback ONLY for untagged packs when < 4 Tier-1 direct stickers matched
        val tierOneCount = directBest.size
        if (results.size < limit && tierOneCount < 4 && packThemeBest.isNotEmpty()) {
            appendPackMatchesRoundRobin(packThemeBest.values, limit, seenIds, results)
        }

        return results
    }

    private fun appendPackMatchesRoundRobin(
        candidates: Collection<PackCandidate>,
        limit: Int,
        seenIds: HashSet<String>,
        results: MutableList<Sticker>,
    ) {
        val sortedPacks = candidates.sortedWith(
            compareByDescending<PackCandidate> { it.match.end }
                .thenByDescending { it.match.wordCount }
                .thenByDescending { it.match.length }
                .thenByDescending { it.match.exact }
                .thenByDescending { it.pack.maxFavorite }
                .thenByDescending { it.pack.maxUseCount }
                .thenByDescending { it.pack.maxLastUsed }
                .thenBy { it.pack.name.lowercase(Locale.ROOT) }
                .thenBy { it.pack.index }
        )
        val cursors = IntArray(sortedPacks.size)
        while (results.size < limit) {
            var progressed = false
            for (i in sortedPacks.indices) {
                if (results.size >= limit) break
                val members = sortedPacks[i].pack.sortedStickers
                while (cursors[i] < members.size) {
                    val candidate = members[cursors[i]++]
                    if (seenIds.add(candidate.id)) {
                        results.add(candidate)
                        progressed = true
                        break
                    }
                }
            }
            if (!progressed) break
        }
    }

    private fun checkInlineEmoticon(
        norm: String,
        onEmote: (foldedKey: String, exactCandidate: String?, wordCount: Int, endOffset: Int) -> Unit,
    ) {
        val tail = norm.trimEnd()
        if (tail.isEmpty()) return
        val len = tail.length
        when {
            tail.endsWith("<3") && (len == 2 || tail[len - 3].isWhitespace()) ->
                onEmote("yeu", "yêu", 1, len)
            tail.endsWith("=))") -> onEmote("haha", "haha", 1, len)
            tail.endsWith(":))") -> onEmote("haha", "haha", 1, len)
            tail.endsWith(":((") -> onEmote("buon", "buồn", 1, len)
            tail.endsWith(":(") && (len == 2 || tail[len - 3].isWhitespace()) ->
                onEmote("buon", "buồn", 1, len)
            tail.endsWith(":)") && (len == 2 || tail[len - 3].isWhitespace()) ->
                onEmote("vui", "vui", 1, len)
        }
    }

    private fun slangCanonical(exact: String, folded: String, collapsed: String): String? {
        vietnameseExactSlang[exact]?.let { return it }
        vietnameseFoldedSlang[folded]?.let { return it }
        vietnameseFoldedSlang[collapsed]?.let { return it }
        return collapseLaughRepeat(folded) ?: collapseLaughRepeat(collapsed)
    }

    private fun tokenizeClause(norm: String): List<ClauseToken> {
        val out = ArrayList<ClauseToken>(8)
        var start = -1
        for (i in norm.indices) {
            if (isWordChar(norm[i])) {
                if (start < 0) start = i
            } else if (start >= 0) {
                val exact = norm.substring(start, i)
                val folded = foldVietnamese(exact)
                val collapsed = collapseElongation(folded)
                val canonical = vietnameseTokenNorm[folded] ?: vietnameseTokenNorm[collapsed] ?: collapsed
                out.add(ClauseToken(exact, folded, collapsed, canonical, i))
                start = -1
            }
        }
        if (start >= 0) {
            val exact = norm.substring(start)
            val folded = foldVietnamese(exact)
            val collapsed = collapseElongation(folded)
            val canonical = vietnameseTokenNorm[folded] ?: vietnameseTokenNorm[collapsed] ?: collapsed
            out.add(ClauseToken(exact, folded, collapsed, canonical, norm.length))
        }
        return out
    }

    private fun joinTokensExact(tokens: List<ClauseToken>, start: Int, end: Int): String {
        val sb = StringBuilder()
        for (i in start until end) {
            if (i > start) sb.append(' ')
            sb.append(tokens[i].exact)
        }
        return sb.toString()
    }

    private fun joinTokensFolded(tokens: List<ClauseToken>, start: Int, end: Int, useCollapsed: Boolean): String {
        val sb = StringBuilder()
        for (i in start until end) {
            if (i > start) sb.append(' ')
            sb.append(if (useCollapsed) tokens[i].collapsed else tokens[i].folded)
        }
        return sb.toString()
    }

    private fun joinTokensCanonical(tokens: List<ClauseToken>, start: Int, end: Int): String {
        val sb = StringBuilder()
        for (i in start until end) {
            if (i > start) sb.append(' ')
            sb.append(tokens[i].canonical)
        }
        return sb.toString()
    }

    private fun boundedWindow(text: String, maxChars: Int): String {
        if (text.length <= maxChars) return text
        var start = text.length - maxChars
        if (text[start].isLowSurrogate() && start + 1 < text.length) start++
        return text.substring(start)
    }

    private fun extractActiveClause(window: String): String {
        // Keep the last non-empty clause delimited by sentence/clause punctuation while ignoring trailing
        // punctuation (so "CAM ON!" still matches "cam on") and preserving emoticons like ":))" or "=))".
        var end = window.length
        while (end > 0 && (window[end - 1].isWhitespace() || isClauseDelimiter(window, end - 1))) {
            end--
        }
        if (end == 0) {
            // Context ended only with emojis or symbols after delimiters; return trimmed tail as-is.
            return window.trim()
        }
        // Scan backward to the nearest clause delimiter inside the active text region.
        var start = end - 1
        while (start >= 0) {
            if (isClauseDelimiter(window, start)) {
                return window.substring(start + 1).trim()
            }
            start--
        }
        return window.trim()
    }

    private fun isClauseDelimiter(text: String, idx: Int): Boolean {
        return when (val ch = text[idx]) {
            '.', '!', '?', ',', ';', '\n', '\r' -> true
            ':' -> idx + 1 >= text.length || text[idx + 1].isWhitespace()
            else -> ch == ')' && false
        }
    }

    companion object {
        const val DEFAULT_LIMIT = 30
        private const val MAX_CONTEXT_WINDOW = 72
        private const val MAX_SUFFIX_WORDS = 5
        private const val MAX_DIRECT_PER_TERM = 120
    }
}
