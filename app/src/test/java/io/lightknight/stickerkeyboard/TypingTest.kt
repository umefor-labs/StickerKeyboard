package io.lightknight.stickerkeyboard

import android.text.InputType
import android.view.inputmethod.EditorInfo
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TypingTest {
    @Test fun telexConvertsVietnameseWordsAndTonePosition() {
        val forms = mapOf(
            "tieengs" to "tiếng", "dduwowngf" to "đường", "dduowngf" to "đường",
            "carm" to "cảm", "own" to "ơn", "nhaapj" to "nhập", "hoaf" to "hoà",
            "hoanf" to "hoàn", "quys" to "quý", "gif" to "gì", "DDI" to "ĐI",
            "toois" to "tối", "tooisz" to "tôi", "ass" to "as", "dddi" to "ddi",
            "quowr" to "quở", "quow" to "quơ", "quoww" to "quow",
            "w" to "ư", "ww" to "w", "W" to "Ư", "WW" to "W",
            "tw" to "tư", "tww" to "tw", "cws" to "cứ",
            "twowng" to "tương", "ddwa" to "đưa",
            "muoos" to "muố", "muoosn" to "muốn", "tuaanf" to "tuần",
            "new" to "new", "view" to "view",
        )
        forms.forEach { (keys, expected) -> assertEquals(keys, expected, Telex.convert(keys)) }
    }

    @Test fun suggestsBothFormatsForVietnameseWithOrWithoutDiacritics() {
        val engine = SuggestionEngine(StickerCatalog.originals)
        val expected = listOf("thanks-still", "thanks-motion")
        for (text in listOf("cảm ơn", "cam on", "CAM   ON!", "Ca\u0309m ơn!")) {
            assertEquals(text, expected, engine.suggest(text).map { it.id })
        }
        assertTrue(engine.suggest("scam online").isEmpty())
        assertTrue(engine.suggest("oklahoma").isEmpty())
        assertTrue(engine.suggest("   ").isEmpty())
    }

    @Test fun importedKeywordsAndEmojiCanRankAndRecentMatchesComeFirst() {
        val tagged = Sticker("test", "GIF thử", GIF_MIME, listOf("cá vàng", "🧡"))
        val untagged = Sticker("empty", "cá vàng", GIF_MIME, emptyList())
        val engine = SuggestionEngine(StickerCatalog.originals + tagged + untagged)
        assertEquals(listOf(tagged), engine.suggest("ca vang"))
        assertEquals(listOf(tagged), engine.suggest("🧡\uFE0F"))
        assertEquals("laugh-still", engine.suggest("cảm ơn. 😂").first().id)
        assertEquals("laugh-motion", engine.suggest("😂")[1].id)
        assertEquals(listOf("sleep-still", "sleep-motion"), engine.suggest("chào, cảm ơn, cố lên, ngủ ngon").map { it.id })
        assertEquals(1, engine.suggest("😂", limit = 1).size)
    }

    @Test fun activeClauseSuppressesStaleWordsAndHandlesModalParticlesSlangAndElongation() {
        val met = Sticker("u-met", "Mệt", GIF_MIME, listOf("mệt", "đi làm"))
        val ok = Sticker("u-ok", "OK", GIF_MIME, listOf("ok", "đồng ý"))
        val sad = Sticker("u-sad", "Buồn", GIF_MIME, listOf("buồn", "khóc"))
        val love = Sticker("u-love", "Yêu", GIF_MIME, listOf("yêu", "❤️"))
        val angry = Sticker("u-angry", "Giận", GIF_MIME, listOf("giận"))
        val bye = Sticker("u-bye", "Bye", GIF_MIME, listOf("bye"))
        val cafe = Sticker("u-cf", "Cafe", GIF_MIME, listOf("cà phê"))
        val hpbd = Sticker("u-hpbd", "Sinh nhật", GIF_MIME, listOf("sinh nhật"))
        val laugh = Sticker("u-haha", "Haha", GIF_MIME, listOf("haha"))
        val no = Sticker("u-no", "Không", GIF_MIME, listOf("không"))
        val engine = SuggestionEngine(
            StickerLibrary(
                stickers = listOf(met, ok, sad, love, angry, bye, cafe, hpbd, laugh, no),
                builtIns = StickerCatalog.originals,
            ),
        )

        // Stale word before punctuation delimiter MUST NOT leak suggestions into the next clause.
        assertTrue(engine.suggest("chào bạn, hôm nay mình đang đọc sách").isEmpty())
        assertTrue(engine.suggest("chào bạn, hôm nay mình mệt quá").any { it.id == "u-met" })

        // Vietnamese modal particle tolerance ("cảm ơn nhé", "ngủ ngon nha ạ", "buồn quá đi").
        assertEquals("thanks-still", engine.suggest("cảm ơn nhé").first().id)
        assertEquals("sleep-still", engine.suggest("ngủ ngon nha ạ").first().id)
        assertTrue(engine.suggest("buồn quá đi").any { it.id == "u-sad" })

        // Vietnamese chat slang, emoticons & letter elongation.
        assertTrue(engine.suggest("tks").any { it.id == "thanks-still" })
        assertTrue(engine.suggest("sr").any { it.id == "sorry-still" })
        assertTrue(engine.suggest("g9").any { it.id == "sleep-still" })
        assertEquals("u-no", engine.suggest("ko").first().id)
        assertEquals("u-ok", engine.suggest("oke").first().id)
        assertEquals("u-ok", engine.suggest("okeeee").first().id)
        assertEquals("u-bye", engine.suggest("pp").first().id)
        assertEquals("u-love", engine.suggest("iu").first().id)
        assertEquals("u-love", engine.suggest("iuuu").first().id)
        assertEquals("u-love", engine.suggest("mình chỉ muốn nhắn <3").first().id)
        assertEquals("u-sad", engine.suggest("huhu").first().id)
        assertEquals("u-sad", engine.suggest("huhuuu").first().id)
        assertEquals("u-angry", engine.suggest("dỗi").first().id)
        assertEquals("u-cf", engine.suggest("cf").first().id)
        assertEquals("u-hpbd", engine.suggest("cmsn").first().id)
        assertEquals("u-haha", engine.suggest("=))").first().id)
        assertEquals("u-haha", engine.suggest(":))").first().id)
        assertEquals("u-haha", engine.suggest("hahahaha").first().id)
    }

    @Test fun shortVietnameseSentencesUpTo4WordsHandleNegationSlangAndTrailingPronouns() {
        val disagree = Sticker("u-no", "Từ chối", GIF_MIME, listOf("từ chối", "không", "không chịu", "dỗi"))
        val agree = Sticker("u-agree", "Đồng ý", GIF_MIME, listOf("đồng ý", "ok"))
        val ignore = Sticker("u-ignore", "Mặc kệ", GIF_MIME, listOf("mặc kệ", "bơ đi"))
        val emOnly = Sticker("u-em", "Em nè", PNG_MIME, listOf("em"))
        val like = Sticker("u-like", "Thích", PNG_MIME, listOf("thích"))
        val sleepGood = Sticker("u-sleep", "Ngủ ngon", GIF_MIME, listOf("ngủ ngon"))
        val insomnia = Sticker("u-insomnia", "Mất ngủ", GIF_MIME, listOf("mất ngủ", "thức đêm"))
        val laugh = Sticker("u-laugh", "Cười xỉu", GIF_MIME, listOf("cười ra nước mắt", "cười xỉu"))
        val shutup = Sticker("u-shutup", "Im đi", GIF_MIME, listOf("đừng nói nữa", "im đi"))
        val broke = Sticker("u-broke", "Hết tiền", GIF_MIME, listOf("hết tiền", "viêm màng túi"))
        val love = Sticker("u-love", "Yêu", GIF_MIME, listOf("yêu", "thả tim"))
        val hpbd = Sticker("u-hpbd", "Sinh nhật", GIF_MIME, listOf("chúc mừng sinh nhật", "sinh nhật"))

        val engine = SuggestionEngine(
            StickerLibrary(
                stickers = listOf(disagree, agree, ignore, emOnly, like, sleepGood, insomnia, laugh, shutup, broke, love, hpbd),
                builtIns = emptyList(),
            ),
        )

        // Negated phrases up to 4 words must match refusal/sulking and suppress inner affirmative terms
        for (phrase in listOf("Không đồng ý", "ko đồng ý", "khum đồng ý", "không đồng ý đâu nha")) {
            val ids = engine.suggest(phrase).map { it.id }
            assertEquals(phrase, listOf("u-no"), ids)
        }
        for (phrase in listOf("khum chịu đâu", "không chịu đâu nha", "ko chịu")) {
            val ids = engine.suggest(phrase).map { it.id }
            assertTrue(phrase, "u-no" in ids && "u-agree" !in ids)
        }
        assertTrue(engine.suggest("không thích đâu nha").none { it.id == "u-like" })
        assertEquals(listOf("u-insomnia"), engine.suggest("không ngủ được rồi").map { it.id })

        // Trailing pronouns/particles should resolve to the preceding 2-word verb phrase
        for (phrase in listOf("Mặc kệ em", "mặc kệ anh đi", "kệ e đi")) {
            val ids = engine.suggest(phrase).map { it.id }
            assertEquals(phrase, "u-ignore", ids.first())
        }

        // 3-4 word natural sentences & teencode combos
        assertTrue(engine.suggest("đừng nói nữa đi").any { it.id == "u-shutup" })
        assertTrue(engine.suggest("chúc mừng sinh nhật").any { it.id == "u-hpbd" })
        assertTrue(engine.suggest("cười ra nước mắt").any { it.id == "u-laugh" })
        assertTrue(engine.suggest("hết tiền rồi nè").any { it.id == "u-broke" })
        assertTrue(engine.suggest("iu anh nhìu lắm").any { it.id == "u-love" })
        assertTrue(engine.suggest("chào bạn, hôm nay trời đẹp lắm").isEmpty())
    }

    @Test fun userTaggedStickerOutranksBuiltInAndFavoriteUseCountRecentWin() {
        val regularUser = Sticker("u-reg", "Thường", PNG_MIME, listOf("cảm ơn"))
        val usedUser = Sticker("u-used", "Gần đây", PNG_MIME, listOf("cảm ơn"), lastUsed = 1_000L, useCount = 1)
        val frequentUser = Sticker("u-freq", "Hay dùng", PNG_MIME, listOf("cảm ơn"), lastUsed = 500L, useCount = 8)
        val favUser = Sticker("u-fav", "Yêu thích", PNG_MIME, listOf("cảm ơn"), favorite = true)
        val favBuiltIn = StickerCatalog.originals.first { it.id == "thanks-still" }
            .copy(favorite = true, lastUsed = 9_999L, useCount = 50)
        val restBuiltIns = StickerCatalog.originals.filterNot { it.id == "thanks-still" }
        val lib = StickerLibrary(
            stickers = listOf(regularUser, usedUser, frequentUser, favUser),
            builtIns = listOf(favBuiltIn) + restBuiltIns,
        )
        val rankedIds = SuggestionEngine(lib).suggest("cảm ơn").map { it.id }
        assertEquals(listOf("u-fav", "u-freq", "u-used", "u-reg", "thanks-still", "thanks-motion"), rankedIds)
    }

    @Test fun perStickerTagsSuppressCoarsePackThemeFallback() {
        val loveSticker = Sticker("couple-01", "01", GIF_MIME, listOf("yêu", "❤️"))
        val byeSticker = Sticker("couple-02", "02", GIF_MIME, listOf("bye"))
        val untaggedInSamePack = Sticker("couple-03", "03", GIF_MIME, emptyList())
        val pack = StickerPack("p-couple", "Mimi & Neko Couple", listOf(loveSticker, byeSticker, untaggedInSamePack))
        val engine = SuggestionEngine(StickerLibrary(stickers = pack.stickers, packs = listOf(pack), builtIns = emptyList()))

        val suggested = engine.suggest("yêu")
        assertEquals(listOf(loveSticker), suggested)
        assertFalse(suggested.any { it.id == byeSticker.id || it.id == untaggedInSamePack.id })
    }

    @Test fun untaggedImportedPackStickersSuggestByPackNameAndVietnameseTheme() {
        fun pack(name: String): StickerPack {
            val s = Sticker("${name.lowercase()}-1", "01", GIF_MIME, emptyList())
            return StickerPack("p-$name", name, listOf(s))
        }
        val packs = listOf(
            pack("Betakkuma"),
            pack("Bộ Ba Gà Gật"),
            pack("Mimi & Neko"),
            pack("Yêu Quá Đi"),
            pack("Cò Lõ Đi Làm Ổnt Mà"),
            pack("Thỏ Cáu Kỉnh"),
            pack("Thỏ Hài Nhạt"),
            pack("Bư Đón Tết"),
            pack("Happy Birthday 2"),
        )
        val engine = SuggestionEngine(StickerLibrary(stickers = packs.flatMap { it.stickers }, packs = packs))

        fun assertHasPack(query: String, packName: String) {
            val expected = packs.first { it.name == packName }.stickers.first().id
            assertTrue("Query '$query' should suggest '$packName'", engine.suggest(query).any { it.id == expected })
        }

        assertHasPack("betakkuma", "Betakkuma")
        assertHasPack("bo ba ga gat", "Bộ Ba Gà Gật")
        assertHasPack("mimi", "Mimi & Neko")
        assertHasPack("neko", "Mimi & Neko")
        assertHasPack("yeu", "Yêu Quá Đi")
        assertHasPack("❤️", "Yêu Quá Đi")
        assertHasPack("di lam", "Cò Lõ Đi Làm Ổnt Mà")
        assertHasPack("giận", "Thỏ Cáu Kỉnh")
        assertHasPack("vui", "Thỏ Hài Nhạt")
        assertHasPack("😂", "Thỏ Hài Nhạt")
        assertHasPack("ngủ ngon", "Bộ Ba Gà Gật")
        assertHasPack("mèo", "Mimi & Neko")
        assertHasPack("tết", "Bư Đón Tết")
        assertHasPack("sinh nhật", "Happy Birthday 2")
    }

    @Test fun diacriticGuardsPreventPackThemeFalsePositives() {
        fun pack(name: String) = StickerPack(name, name, listOf(Sticker(name, "01", PNG_MIME, emptyList())))
        val lib = StickerLibrary(
            packs = listOf(
                pack("Bé Hai"),
                pack("Cậu Vàng Lilyellow"),
                pack("Zapy Mừng Sinh Nhật Zalo"),
                pack("Ngày Không Vui"),
            ),
        )
        val engine = SuggestionEngine(lib)
        assertFalse(engine.suggest("haha").any { it.id in setOf("Bé Hai", "Ngày Không Vui") })
        assertFalse(engine.suggest("vui").any { it.id in setOf("Bé Hai", "Ngày Không Vui") })
        assertFalse(engine.suggest("cáu").any { it.id == "Cậu Vàng Lilyellow" })
        assertFalse(engine.suggest("nhạt").any { it.id == "Zapy Mừng Sinh Nhật Zalo" })
        assertTrue(engine.suggest("buồn").any { it.id == "Ngày Không Vui" })
        assertTrue(engine.suggest("chó").any { it.id == "Cậu Vàng Lilyellow" })
        assertTrue(engine.suggest("sinh nhật").any { it.id == "Zapy Mừng Sinh Nhật Zalo" })
    }

    @Test fun roundRobinPackSuggestionsDiversifyAcrossMultipleMatchingPacksAndCapAt30() {
        val packs = (1..5).map { pIdx ->
            val members = (1..8).map { sIdx -> Sticker("p$pIdx-$sIdx", "$sIdx", GIF_MIME, emptyList()) }
            StickerPack("pack-$pIdx", "Yêu $pIdx", members)
        }
        val engine = SuggestionEngine(StickerLibrary(stickers = packs.flatMap { it.stickers }, packs = packs))
        val suggested = engine.suggest("yêu")
        assertEquals(30, suggested.size)
        val firstFivePrefixes = suggested.take(5).map { it.id.substringBefore('-') }.toSet()
        assertEquals(setOf("p1", "p2", "p3", "p4", "p5"), firstFivePrefixes)
        val maxPerPack = suggested.groupingBy { it.id.substringBefore('-') }.eachCount().values.max()
        assertEquals(6, maxPerPack)
    }

    @Test fun invertedIndexScalesAndRespondsUnderBudgetFor4000StickersAcross200Packs() {
        val packs = (1..200).map { pIdx ->
            val name = if (pIdx == 137) "Cò Lõ - Đi Làm $pIdx" else "Bộ Sticker $pIdx"
            val members = (1..20).map { sIdx ->
                val terms = when {
                    pIdx == 199 && sIdx == 15 -> listOf("trộm vía")
                    sIdx % 3 == 0 -> listOf("cảm ơn", "🙏")
                    sIdx % 3 == 1 -> listOf("yêu", "❤️")
                    else -> listOf("haha", "😂")
                }
                Sticker("s-$pIdx-$sIdx", "$sIdx", GIF_MIME, terms)
            }
            StickerPack("id-$pIdx", name, members)
        }
        val lib = StickerLibrary(stickers = packs.flatMap { it.stickers }, packs = packs, builtIns = StickerCatalog.originals)
        val engine = SuggestionEngine(lib)
        assertTrue(engine.suggest("đi làm").any { it.id.startsWith("s-137-") })
        assertEquals(30, engine.suggest("yêu").size)
        assertEquals("s-199-15", engine.suggest("trom via").first().id)
        assertTrue(engine.suggest("không có gì khớp cả").isEmpty())

        val queries = listOf(
            "yêu", "cảm ơn nhé", "hahaha", "trộm vía", "okeeee", "buồn quá", "g9", "tks",
            "không đồng ý", "mặc kệ em", "khum chịu đâu", "iu anh nhìu lắm",
        )
        val started = System.nanoTime()
        repeat(500) { idx ->
            engine.suggest(queries[idx % queries.size])
        }
        val elapsedMs = (System.nanoTime() - started) / 1_000_000L
        assertTrue("500 queries should complete under 250ms, took ${elapsedMs}ms", elapsedMs < 250L)
    }

    @Test fun extractsMeaningfulFileNameTermsAndParsesTermInput() {
        assertEquals(listOf("cam on"), extractInitialTermsFromFileName("cam_on.png"))
        assertEquals(listOf("cười xỉu"), extractInitialTermsFromFileName("cười-xỉu!.webp"))
        assertEquals(listOf("01 xin chào"), extractInitialTermsFromFileName("01_xin_chào.gif"))
        for (noise in listOf(
            "12345.png",
            "sticker_01.png",
            "zalo_002.webp",
            "img_20261123_123456.png",
            "550e8400-e29b-41d4-a716-446655440000.png",
            "deadbeef01.png",
            "a1.png",
        )) {
            assertEquals(noise, emptyList<String>(), extractInitialTermsFromFileName(noise))
        }
        assertEquals(
            listOf("cảm ơn", "cam on", "🙏", "ok"),
            parseTermsInput("cảm ơn, \n cam on , CẢM ƠN, 🙏, ok"),
        )
    }

    @Test fun libraryTracksRecentsFavoritesAndVietnameseSearch() {
        val a = Sticker("a", "Cá vàng", WEBP_MIME, listOf("vui vẻ"), favorite = true, lastUsed = 200L)
        val b = Sticker("b", "Ngái ngủ", PNG_MIME, listOf("đi ngủ"), favorite = false, lastUsed = 500L)
        val c = Sticker("c", "Đồng ý", GIF_MIME, listOf("ok luôn"), favorite = true, lastUsed = 0L)
        val pack = StickerPack("p1", "Văn phòng", listOf(a, b))
        val builtInFav = StickerCatalog.originals.first().copy(favorite = true, lastUsed = 350L)
        val library = StickerLibrary(listOf(a, b, c), listOf(pack), listOf(builtInFav))

        assertEquals(listOf(b, builtInFav, a), library.recentStickers())
        assertEquals(listOf(builtInFav, a, c), library.favoriteStickers())

        val packMatch = library.search("van phong")
        assertEquals(listOf(pack), packMatch.packs)
        assertTrue(packMatch.stickers.isEmpty())

        val stickerMatch = library.search("di ngu")
        assertEquals(listOf(pack), stickerMatch.packs)
        assertEquals(listOf(b), stickerMatch.stickers)

        val dMatch = library.search("dong y")
        assertTrue(dMatch.packs.isEmpty())
        assertEquals(listOf(c), dMatch.stickers)
    }

    @Test fun fieldPrivacyAndUnicodeTail() {
        val normal = InputType.TYPE_CLASS_TEXT
        assertTrue(FieldPolicy.from(normal, 0).suggestions)
        val password = FieldPolicy.from(normal or InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD, 0)
        assertFalse(password.suggestions)
        assertFalse(password.telex)
        assertFalse(password.media)
        assertFalse(FieldPolicy.from(normal or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS, 0).suggestions)
        assertFalse(FieldPolicy.from(normal, EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING).suggestions)
        assertEquals(KeyLayout.NUMBER, FieldPolicy.from(InputType.TYPE_CLASS_NUMBER, 0).layout)
        assertEquals("a", boundedTail("😂a", 2))
        assertEquals("😂a", boundedTail("x😂a", 3))
    }

    @Test fun gboardFreeToneAndDiacriticPlacementTelexAndVni() {
        val telexCases = mapOf(
            "nguoiwf" to "người",
            "cuoiwf" to "cười",
            "troiwf" to "trời",
            "yeues" to "yếu",
            "hieuer" to "hiểu",
            "toios" to "tối",
            "mayas" to "mấy",
            "dauafd" to "đầu",
            "choiw" to "chơi",
            "moiws" to "mới",
            "cuuws" to "cứu",
            "luuw" to "lưu",
            "tuwong" to "tương",
            "duwocjd" to "được",
            "tuongw" to "tương",
            "nuocws" to "nước",
            "giuongwf" to "giường",
            "towo" to "tô",
            "toow" to "tơ",
            "tawa" to "tâ",
            "taaw" to "tă",
            "khoer" to "khoẻ",
            "thuys" to "thuý",
        )
        telexCases.forEach { (keys, expected) -> assertEquals(keys, expected, Telex.convert(keys)) }

        assertEquals("hòa", Telex.convert("hoaf", modernTone = false))
        assertEquals("khỏe", Telex.convert("khoer", modernTone = false))
        assertEquals("thúy", Telex.convert("thuys", modernTone = false))

        val vniCases = mapOf(
            "nguoi72" to "người",
            "tieu6" to "tiêu",
            "cuu71" to "cứu",
            "duoc759" to "được",
            "troi72" to "trời",
            "kho3e" to "khoẻ",
        )
        vniCases.forEach { (keys, expected) -> assertEquals(keys, expected, Vni.convert(keys)) }
        assertEquals("hòa", Vni.convert("ho2a", modernTone = false))
    }

    @Test fun gboardCharacterLevelBackspaceAndRecompose() {
        val buf = VietnameseBuffer(InputMethodMode.TELEX, modernTone = true)
        for (ch in "dduowngf") buf.append(ch)
        assertEquals("đường", buf.display())
        assertEquals("đườn", buf.backspace())
        assertEquals("đườ", buf.backspace())
        assertEquals("đư", buf.backspace())
        assertEquals("đ", buf.backspace())
        assertEquals("", buf.backspace())

        buf.reset()
        for (ch in "tieengs") buf.append(ch)
        assertEquals("tiếng", buf.display())
        assertEquals("tiến", buf.backspace())
        assertEquals("tiếng", buf.append('g'))
        assertEquals("tiến", buf.backspace())
        assertEquals("tiế", buf.backspace())
        assertEquals("tiết", buf.append('t'))

        buf.reset()
        buf.append('d'); buf.append('d')
        assertEquals("đ", buf.display())
        assertEquals("", buf.backspace())

        buf.reset()
        for (ch in "hoaf") buf.append(ch)
        assertEquals("hoà", buf.display())
        assertEquals("ho", buf.backspace())

        buf.configure(InputMethodMode.TELEX, nextModernTone = false)
        buf.reset()
        for (ch in "hoaf") buf.append(ch)
        assertEquals("hòa", buf.display())
        assertEquals("hò", buf.backspace())

        // Re-compose existing committed words
        buf.configure(InputMethodMode.TELEX, nextModernTone = true)
        buf.loadExistingWord("chao")
        assertEquals("chào", buf.append('f'))

        buf.loadExistingWord("tiến")
        assertEquals("tiền", buf.append('f'))

        buf.loadExistingWord("duoc")
        buf.append('w'); buf.append('j')
        assertEquals("được", buf.append('d'))
    }

    @Test fun gboardAutoRestoresEnglishWordsWithoutBreakingVietnamese() {
        val englishWords = listOf(
            "facebook", "free", "sticker", "gboard", "sorry", "messenger", "google",
            "windows", "discord", "download", "keyboard", "buffer", "world", "word",
            "video", "update", "android", "tiktok",
        )
        for (word in englishWords) {
            assertEquals(word, word, Telex.convert(word))
        }
        val preservedUndo = mapOf(
            "ass" to "as",
            "didd" to "did",
            "goood" to "good",
            "tww" to "tw",
            "quoww" to "quow",
            "dddi" to "ddi",
        )
        preservedUndo.forEach { (keys, expected) -> assertEquals(keys, expected, Telex.convert(keys)) }
    }

    @Test fun acceptsIntermediateImeUpdatesAndClearsOnExternalSelection() {
        val caret = CaretTracker().apply { reset(0, 0) }
        caret.edited(1, 1, 10)
        caret.edited(1, 2, 15)
        caret.edited(1, 3, 20)
        assertTrue(caret.tracksChange(1, 1, 0, 1, 3, 22))
        assertTrue(caret.tracksChange(3, 3, 0, 3, 3, 26))
        caret.edited(0, 0, 30)
        caret.edited(1, 0, 35)
        assertTrue(caret.tracksChange(3, 3, -1, -1, 0, 40))
        assertTrue(caret.tracksChange(4, 4, -1, -1, 0, 49))
        assertFalse(caret.tracksChange(1, 3, -1, -1, 0, 92))
        assertTrue(caret.hasSelection)
        caret.edited(1, 1, 101)
        assertTrue(caret.tracksChange(2, 2, 1, 2, 1, 109))
    }

    @Test fun telexSupportsDeferredDWithoutBreakingEnglish() {
        val cases = mapOf(
            "did" to "đi",
            "didd" to "did",
            "depjd" to "đẹp",
            "duowcjd" to "được",
            "doongfd" to "đồng",
            "dongfd" to "đòng",
            "DID" to "ĐI",
            "add" to "add",
            "and" to "and",
            "old" to "old",
            "bold" to "bold",
            "goood" to "good",
        )
        cases.forEach { (keys, expected) -> assertEquals(keys, expected, Telex.convert(keys)) }
    }

    @Test fun vniConvertsVietnameseWordsAndUndoDigits() {
        val cases = mapOf(
            "ca3m" to "cảm",
            "tie61ng" to "tiếng",
            "d9u7o75c" to "được",
            "d9uo75c" to "được",
            "d9u7o7ng2" to "đường",
            "ho2a" to "hoà",
            "tu7" to "tư",
            "quu7" to "quư",
            "quo73" to "quở",
            "a66" to "a6",
            "a11" to "a1",
            "d99" to "d9",
            "12345" to "12345",
            "D9I" to "ĐI",
            "ma81t" to "mắt",
        )
        cases.forEach { (keys, expected) -> assertEquals(keys, expected, Vni.convert(keys)) }
        assertTrue(VietnameseComposer.acceptsChar(InputMethodMode.VNI, "ca", '3'))
        assertFalse(VietnameseComposer.acceptsChar(InputMethodMode.VNI, "", '3'))
        assertFalse(VietnameseComposer.acceptsChar(InputMethodMode.TELEX, "ca", '3'))
    }

    @Test fun keyHitTestSnapsLeftEdgeToKeyAAndRightEdgeToKeyLWithZeroDeadZone() {
        // Row 1: 10 keys (0..9), width 1000 -> 100px each with 4px gap
        val row1Keys = (0 until 10).map { i ->
            KeyHitTest.KeyBox(i, i * 100f + 2f, 2f, (i + 1) * 100f - 2f, 98f)
        }
        // Row 2: 9 keys ('a'=10 .. 'l'=18), indented by 50px (0.5 key width) on both edges
        val row2Keys = (0 until 9).map { i ->
            KeyHitTest.KeyBox(10 + i, 50f + i * 100f + 2f, 102f, 50f + (i + 1) * 100f - 2f, 198f)
        }
        // Row 3: 9 keys (19..27), full width
        val row3Keys = listOf(
            KeyHitTest.KeyBox(19, 2f, 202f, 148f, 298f),
            KeyHitTest.KeyBox(20, 152f, 202f, 248f, 298f),
        )
        val rows = listOf(
            KeyHitTest.RowBox(0f, 100f, row1Keys),
            KeyHitTest.RowBox(100f, 200f, row2Keys),
            KeyHitTest.RowBox(200f, 300f, row3Keys),
        )

        // Left & right gutters on indented Row 2 MUST hit 'a' (10) and 'l' (18), never -1
        assertEquals(10, KeyHitTest.findNearest(0f, 150f, rows))
        assertEquals(10, KeyHitTest.findNearest(12f, 150f, rows))
        assertEquals(18, KeyHitTest.findNearest(999f, 150f, rows))
        // Inter-key gap snaps to nearest key
        assertEquals(0, KeyHitTest.findNearest(99f, 50f, rows))
        assertEquals(1, KeyHitTest.findNearest(101f, 50f, rows))
        // Vertical clamps
        assertEquals(0, KeyHitTest.findNearest(40f, -15f, rows))
        assertEquals(19, KeyHitTest.findNearest(40f, 320f, rows))
    }

    @Test fun keyboardThemesHaveUniqueIdsValidLookupAndContrast() {
        assertEquals(8, KeyboardThemes.all.size)
        val ids = KeyboardThemes.all.map { it.id }
        assertEquals(ids.size, ids.toSet().size)
        assertEquals(KeyboardThemes.DEFAULT_ID, KeyboardThemes.byId("nonexistent").id)
        assertEquals(KeyboardThemes.DEFAULT_ID, KeyboardThemes.byId(null).id)

        fun channel(v: Int): Double {
            val s = v / 255.0
            return if (s <= 0.03928) s / 12.92 else Math.pow((s + 0.055) / 1.055, 2.4)
        }
        fun luminance(argb: Int): Double {
            val r = (argb ushr 16) and 0xFF
            val g = (argb ushr 8) and 0xFF
            val b = argb and 0xFF
            return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
        }
        fun contrast(c1: Int, c2: Int): Double {
            val l1 = luminance(c1)
            val l2 = luminance(c2)
            return (maxOf(l1, l2) + 0.05) / (minOf(l1, l2) + 0.05)
        }

        for (t in KeyboardThemes.all) {
            val bgLum = luminance(t.background)
            if (t.isLight) assertTrue("${t.id} light bg luminance", bgLum > 0.5)
            else assertTrue("${t.id} dark bg luminance", bgLum < 0.2)

            assertTrue("${t.id} text on keySurface", contrast(t.text, t.keySurface) >= 4.5)
            assertTrue("${t.id} text on functionalSurface", contrast(t.text, t.functionalSurface) >= 4.5)
            assertTrue("${t.id} accentText on accentSurface", contrast(t.accentText, t.accentSurface) >= 4.5)
            assertTrue("${t.id} secondaryText on keySurface", contrast(t.secondaryText, t.keySurface) >= 3.0)
        }
    }

    @Test fun insetMathHandlesAndroid15CaptionBarAndGeometricFallbackWithoutDoublePadding() {
        // Android 15 / 16 delivers IME nav bar via captionBar (included in systemBars), even if navigationBars is 0
        assertEquals(
            132,
            InsetMath.computeBottomSpacer(
                systemBarsBottom = 132,
                captionBarBottom = 132,
                tappableBottom = 0,
                decorNavOverlap = 0,
                manualMinPx = 0,
                maxCapPx = 264,
            ),
        )
        // Android 14 places ImeKeyboardView above NavigationBarFrame -> zero overlap, zero double padding
        assertEquals(
            0,
            InsetMath.computeDecorOverlap(
                imeBottom = 2028,
                navTop = 2028,
                navBottom = 2160,
                tolerancePx = 22,
            ),
        )
        // HyperOS / Android 15 overlapping NavigationBarFrame (Pass 1 before spacer grows -> 132, Pass 2 after -> still 132 fixed-point)
        assertEquals(
            132,
            InsetMath.computeDecorOverlap(
                imeBottom = 2160,
                navTop = 2028,
                navBottom = 2160,
                tolerancePx = 22,
            ),
        )
        // Manual override +48dp and cap enforcement
        assertEquals(
            132,
            InsetMath.computeBottomSpacer(0, 0, 0, 0, manualMinPx = 132, maxCapPx = 264),
        )
        assertEquals(
            264,
            InsetMath.computeBottomSpacer(320, 0, 0, 0, manualMinPx = 0, maxCapPx = 264),
        )
    }

    @Test fun builtInCatalogParsesSafelyAndRejectsUnsafePaths() {
        val sampleJson = """
            {
              "version": 1,
              "packs": [
                {
                  "id": "demo_pack",
                  "name": "Demo Pack",
                  "stickers": [
                    {
                      "id": "bi_demo_ok",
                      "name": "Okela",
                      "file": "packs/demo/okela.webp",
                      "mime": "image/webp",
                      "terms": ["okela", "ok", "OK"]
                    },
                    {
                      "id": "bad/id",
                      "name": "Bad Id",
                      "file": "packs/demo/bad.png",
                      "mime": "image/png",
                      "terms": ["bad"]
                    },
                    {
                      "id": "bi_demo_escape",
                      "name": "Escape",
                      "file": "../secret.png",
                      "mime": "image/png",
                      "terms": ["escape"]
                    }
                  ]
                }
              ]
            }
        """.trimIndent()
        val parsed = StickerCatalog.parseBuiltInPacks(sampleJson)
        assertEquals(2, parsed.size)
        assertEquals("demo_pack", parsed[0].id)
        assertEquals(1, parsed[0].stickers.size)
        val sticker = parsed[0].stickers.single()
        assertEquals("bi_demo_ok", sticker.id)
        assertTrue(sticker.asset)
        assertEquals("stickers/packs/demo/okela.webp", sticker.assetRelativePath)
        assertEquals(listOf("okela", "ok"), sticker.terms)
        assertEquals(StickerCatalog.ORIGINALS_PACK_ID, parsed[1].id)
        assertEquals(listOf(StickerCatalog.originalsPack), StickerCatalog.parseBuiltInPacks("not-json"))
    }

    @Test fun bundledDefaultCatalogHas20ValidPacksLicensesAndFastVietnameseSuggestions() {
        val assetsDir = listOf(
            File("src/main/assets/stickers"),
            File("app/src/main/assets/stickers"),
        ).first { it.isDirectory }
        val catalogFile = File(assetsDir, "catalog.json")
        val licensesFile = File(assetsDir, "LICENSES.txt")
        assertTrue("catalog.json must exist", catalogFile.isFile)
        assertTrue("LICENSES.txt must exist", licensesFile.isFile)

        val licenses = licensesFile.readText(Charsets.UTF_8)
        assertTrue(licenses.contains("MIT"))
        assertTrue(licenses.contains("CC BY 4.0"))
        assertTrue(licenses.contains("Apache"))
        assertTrue(licenses.contains("Original Artwork"))

        val packs = StickerCatalog.parseBuiltInPacks(catalogFile.readText(Charsets.UTF_8))
        assertTrue("Expected at least 21 built-in packs (20 new + originals), got ${packs.size}", packs.size >= 21)

        val seenPackIds = HashSet<String>()
        val seenStickerIds = HashSet<String>()
        for (pack in packs) {
            assertTrue("Duplicate pack id: ${pack.id}", seenPackIds.add(pack.id))
            assertTrue("Empty pack: ${pack.id}", pack.stickers.isNotEmpty())
            for (s in pack.stickers) {
                assertTrue("Duplicate sticker id: ${s.id}", seenStickerIds.add(s.id))
                assertFalse("Sticker id must be flat: ${s.id}", '/' in s.id || '\\' in s.id)
                assertTrue("Built-in sticker must have search terms: ${s.id}", s.terms.isNotEmpty())
                val rel = s.assetRelativePath.removePrefix("stickers/")
                val assetFile = File(assetsDir, rel)
                assertTrue("Missing asset file: ${assetFile.path}", assetFile.isFile && assetFile.length() > 0L)
            }
        }

        val allBuiltIns = packs.flatMap(StickerPack::stickers)
        val engine = SuggestionEngine(StickerLibrary(builtIns = allBuiltIns, builtInPacks = packs))
        for (q in listOf(
            "okela", "hết cứu", "deadline", "trà sữa", "cảm ơn", "😂",
            "mèo mochi", "gấu kem", "vịt bông", "corgi", "capybara", "blobfox",
            "mèo tai cụp", "poodle", "gấu trúc", "cáo hồng", "hải cẩu",
            "heo hồng", "sóc nhỏ", "rái cá", "cánh cụt", "mèo và cún",
        )) {
            assertTrue("Expected suggestion for '$q'", engine.suggest(q).isNotEmpty())
        }
    }
}
