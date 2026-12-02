package io.lightknight.stickerkeyboard

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.drawable.AnimatedImageDrawable
import android.os.Build
import androidx.core.content.FileProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.bumptech.glide.gifdecoder.GifHeaderParser
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.UUID
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class StickerStoreTest {
    private val context: Context = InstrumentationRegistry.getInstrumentation().targetContext
    private val store = StickerStore.get(context)
    private val staging get() = File(context.cacheDir, "outgoing").apply { mkdirs() }

    @Test fun preservesOriginalDeduplicatesAndSurvivesSourceRemoval() {
        val bytes = context.assets.open("stickers/sad-motion.gif").use { it.readBytes() }
        withFixture { source ->
            source.writeBytes(bytes)
            val uri = uriFor(source)
            val id = store.importSticker(uri)
            val sticker = store.library().stickers.single { it.id == id }
            try {
                val tags = listOf("cá vàng", "🧡")
                store.update(sticker, "GIF thử", tags)
                assertEquals(id, store.importSticker(uri))
                assertTrue(source.delete())
                val saved = store.library().stickers.single { it.id == id }
                assertEquals(tags, saved.terms)
                assertEquals("GIF thử", saved.name)
                assertEquals(saved, SuggestionEngine(listOf(saved)).suggest("ca vang").single())
                val output = store.outbound(saved)
                assertEquals(GIF_MIME, context.contentResolver.getType(output))
                val exported = context.contentResolver.openInputStream(output)!!.use { it.readBytes() }
                assertArrayEquals(bytes, exported)
                assertTrue(GifHeaderParser().setData(exported).parseHeader().numFrames > 1)
            } finally {
                store.delete(sticker)
            }
            assertFalse(store.library().stickers.any { it.id == id })
        }
    }

    @Test fun rejectsMimeDisguiseTruncationAndFilesOverTheLimit() {
        withFixture { source ->
            val uri = uriFor(source)
            source.writeText("not a GIF")
            assertThrows(StickerImportException::class.java) { store.importSticker(uri) }
            source.writeText("GIF89a\u0001\u0000")
            assertThrows(StickerImportException::class.java) { store.importSticker(uri) }
            source.writeBytes(byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A))
            assertThrows(StickerImportException::class.java) { store.importSticker(uri) }
            RandomAccessFile(source, "rw").use { it.setLength(StickerStore.MAX_STICKER_BYTES + 1L) }
            val error = assertThrows(StickerImportException::class.java) { store.importSticker(uri) }
            assertTrue(error.message.orEmpty().contains("15 MiB"))
        }
    }

    @Test fun detectsPngAndKeepsOneImageAcrossMultiplePacksAndReimports() {
        val bytes = context.assets.open("stickers/hello-still.png").use { it.readBytes() }
        withFixture { source ->
            source.writeBytes(bytes)
            val id = store.importSticker(uriFor(source), "chao.png")
            val sticker = store.library().stickers.single { it.id == id }
            try {
                assertEquals("chao", sticker.name)
                assertEquals(PNG_MIME, sticker.mime)
                assertEquals(PNG_MIME, context.contentResolver.getType(store.outbound(sticker)))
                val original = context.contentResolver.openInputStream(store.outbound(sticker))!!.use { it.readBytes() }
                assertArrayEquals(bytes, original)
                val pack = UUID.randomUUID().toString()
                assertEquals(1, store.addToPack(pack, listOf(id, id)))
                assertEquals(0, store.addToPack(pack.uppercase(), listOf(id)))
                assertEquals(1, store.addToPack("$pack-extra", listOf(id)))
                val library = store.library()
                assertEquals(2, library.packs.count { id in it.stickers.map(Sticker::id) })
                assertFalse(library.looseStickers().any { it.id == id })
            } finally {
                store.delete(sticker)
            }
            assertFalse(store.library().packs.any { it.stickers.any { member -> member.id == id } })
        }
    }

    @Test fun detectsStaticAndAnimatedWebpAndRejectsCorruptWebp() {
        val staticBytes = encodeWebp(Color.rgb(34, 139, 34))
        val animatedBytes = buildAnimatedWebp(
            encodeWebp(Color.rgb(220, 60, 60)),
            encodeWebp(Color.rgb(60, 120, 220)),
        )
        withFixture("webp") { staticSource ->
            staticSource.writeBytes(staticBytes)
            val staticId = store.importSticker(uriFor(staticSource), "static.webp")
            val staticSticker = store.library().stickers.single { it.id == staticId }
            try {
                assertEquals(WEBP_MIME, staticSticker.mime)
                val outbound = store.outbound(staticSticker)
                assertEquals(WEBP_MIME, context.contentResolver.getType(outbound))
                val exported = context.contentResolver.openInputStream(outbound)!!.use { it.readBytes() }
                assertArrayEquals(staticBytes, exported)
            } finally {
                store.delete(staticSticker)
            }
        }
        withFixture("webp") { animSource ->
            animSource.writeBytes(animatedBytes)
            val animId = store.importSticker(uriFor(animSource), "anim.webp")
            val animSticker = store.library().stickers.single { it.id == animId }
            try {
                assertEquals(WEBP_MIME, animSticker.mime)
                val outbound = store.outbound(animSticker)
                assertEquals(WEBP_MIME, context.contentResolver.getType(outbound))
                val exported = context.contentResolver.openInputStream(outbound)!!.use { it.readBytes() }
                assertArrayEquals(animatedBytes, exported)
                if (Build.VERSION.SDK_INT >= 28) {
                    val drawable = ImageDecoder.decodeDrawable(ImageDecoder.createSource(context.contentResolver, outbound))
                    assertTrue(drawable is AnimatedImageDrawable)
                }
            } finally {
                store.delete(animSticker)
            }
        }
        withFixture("webp") { corrupt ->
            corrupt.writeBytes("RIFF\u0010\u0000\u0000\u0000WEBPcorrupt".toByteArray(Charsets.US_ASCII))
            assertThrows(StickerImportException::class.java) { store.importSticker(uriFor(corrupt)) }
        }
    }

    @Test fun managesPacksRenameBatchTagAndDeleteKeepingSharedStickers() {
        val bytesA = encodePng(Color.rgb(21, 97, 109))
        val bytesB = encodePng(Color.rgb(255, 125, 0))
        withFixture("png") { srcA ->
            withFixture("png") { srcB ->
                srcA.writeBytes(bytesA)
                srcB.writeBytes(bytesB)
                val idA = store.importSticker(uriFor(srcA), "a.png", listOf("chào"))
                val idB = store.importSticker(uriFor(srcB), "b.png")
                val packOneName = "Pack-${UUID.randomUUID()}"
                val packTwoName = "Pack-${UUID.randomUUID()}"
                try {
                    store.addToPack(packOneName, listOf(idA, idB))
                    store.addToPack(packTwoName, listOf(idA))
                    val packOne = store.library().packs.single { it.name == packOneName }
                    val renamed = "$packOneName-Renamed"
                    store.renamePack(packOne.id, renamed)
                    assertEquals(0, store.addToPack(renamed.lowercase(), listOf(idA)))
                    assertEquals(1, store.library().packs.count { it.id == packOne.id && it.name == renamed })

                    assertEquals(2, store.addTermsToPack(packOne.id, listOf("văn phòng", "chào", "😂")))
                    val updatedA = store.library().stickers.single { it.id == idA }
                    val updatedB = store.library().stickers.single { it.id == idB }
                    assertEquals(listOf("chào", "văn phòng", "😂"), updatedA.terms)
                    assertEquals(listOf("văn phòng", "chào", "😂"), updatedB.terms)

                    store.setFavorite(idB, true)
                    store.deletePack(packOne.id)

                    val afterDelete = store.library()
                    assertFalse(afterDelete.packs.any { it.id == packOne.id })
                    assertFalse(afterDelete.stickers.any { it.id == idB })
                    assertFalse(afterDelete.favoriteStickers().any { it.id == idB })
                    assertTrue(afterDelete.stickers.any { it.id == idA })
                    assertTrue(afterDelete.packs.any { it.name == packTwoName && idA in it.stickers.map(Sticker::id) })
                } finally {
                    store.library().stickers.firstOrNull { it.id == idA }?.let(store::delete)
                    store.library().stickers.firstOrNull { it.id == idB }?.let(store::delete)
                }
            }
        }
    }

    @Test fun tracksFavoritesAndRecentsForUserAndBuiltInStickers() {
        val bytes = encodePng(Color.rgb(90, 45, 180))
        val builtInId = "hello-still"
        withFixture("png") { source ->
            source.writeBytes(bytes)
            val userId = store.importSticker(uriFor(source), "cheer.png")
            val userSticker = store.library().stickers.single { it.id == userId }
            try {
                store.setFavorite(userId, true)
                store.setFavorite(builtInId, true)
                store.recordUsage(userId, 10_000L)
                store.recordUsage(builtInId, 20_000L)

                val lib = store.library()
                val recents = lib.recentStickers().map { it.id }
                val favorites = lib.favoriteStickers().map { it.id }
                assertTrue(recents.indexOf(builtInId) in 0 until recents.indexOf(userId))
                assertTrue(favorites.indexOf(builtInId) in 0 until favorites.indexOf(userId))
            } finally {
                store.setFavorite(builtInId, false)
                store.recordUsage(builtInId, 0L)
                store.delete(userSticker)
            }
        }
    }

    @Test fun migratesVersionOneGifRecordsWithTheirNamesAndTerms() {
        val name = "migration-${UUID.randomUUID()}.db"
        val path = context.getDatabasePath(name)
        path.parentFile?.mkdirs()
        try {
            SQLiteDatabase.openOrCreateDatabase(path, null).use { old ->
                old.execSQL("CREATE TABLE gifs (id TEXT PRIMARY KEY, name TEXT NOT NULL, terms TEXT NOT NULL, added INTEGER NOT NULL)")
                old.execSQL("INSERT INTO gifs VALUES (?, ?, ?, ?)", arrayOf<Any>("old", "GIF cũ", "[\"cảm ơn\"]", 1))
                old.version = 1
            }
            StickerDatabase(context, name).use { upgraded ->
                val db = upgraded.readableDatabase
                assertEquals(4, db.version)
                db.rawQuery("SELECT name, terms, mime FROM stickers WHERE id='old'", null).use {
                    assertTrue(it.moveToFirst())
                    assertEquals("GIF cũ", it.getString(0))
                    assertEquals("[\"cảm ơn\"]", it.getString(1))
                    assertEquals(GIF_MIME, it.getString(2))
                }
                db.rawQuery("SELECT * FROM pack_items", null).use { assertEquals(0, it.count) }
                db.rawQuery("SELECT * FROM sticker_state", null).use { assertEquals(0, it.count) }
            }
        } finally {
            context.deleteDatabase(name)
        }
    }

    @Test fun migratesVersionTwoPacksAndPreservesData() {
        val name = "migration-v2-${UUID.randomUUID()}.db"
        val path = context.getDatabasePath(name)
        path.parentFile?.mkdirs()
        try {
            SQLiteDatabase.openOrCreateDatabase(path, null).use { old ->
                old.execSQL("CREATE TABLE stickers (id TEXT PRIMARY KEY, name TEXT NOT NULL, terms TEXT NOT NULL, added INTEGER NOT NULL, mime TEXT NOT NULL)")
                old.execSQL("CREATE TABLE packs (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
                old.execSQL("CREATE TABLE pack_items (pack_id TEXT NOT NULL, sticker_id TEXT NOT NULL, position INTEGER NOT NULL, PRIMARY KEY(pack_id, sticker_id))")
                old.execSQL("INSERT INTO stickers VALUES ('s1', 'Sticker 1', '[\"ok\"]', 1, 'image/png')")
                old.execSQL("INSERT INTO packs VALUES ('p1', 'Bộ cũ')")
                old.execSQL("INSERT INTO pack_items VALUES ('p1', 's1', 0)")
                old.version = 2
            }
            StickerDatabase(context, name).use { upgraded ->
                val db = upgraded.readableDatabase
                assertEquals(4, db.version)
                db.rawQuery("SELECT name FROM packs WHERE id='p1'", null).use {
                    assertTrue(it.moveToFirst())
                    assertEquals("Bộ cũ", it.getString(0))
                }
                db.rawQuery("SELECT * FROM sticker_state", null).use { assertEquals(0, it.count) }
            }
        } finally {
            context.deleteDatabase(name)
        }
    }

    @Test fun migratesVersionThreeToFourPreservingStateAndTrackingUseCount() {
        val name = "migration-v3-${UUID.randomUUID()}.db"
        val path = context.getDatabasePath(name)
        path.parentFile?.mkdirs()
        try {
            SQLiteDatabase.openOrCreateDatabase(path, null).use { old ->
                old.execSQL("CREATE TABLE stickers (id TEXT PRIMARY KEY, name TEXT NOT NULL, terms TEXT NOT NULL, added INTEGER NOT NULL, mime TEXT NOT NULL)")
                old.execSQL("CREATE TABLE packs (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
                old.execSQL("CREATE TABLE pack_items (pack_id TEXT NOT NULL, sticker_id TEXT NOT NULL, position INTEGER NOT NULL, PRIMARY KEY(pack_id, sticker_id))")
                old.execSQL("CREATE TABLE sticker_state (sticker_id TEXT PRIMARY KEY, favorite INTEGER NOT NULL DEFAULT 0, last_used INTEGER NOT NULL DEFAULT 0)")
                old.execSQL("INSERT INTO sticker_state VALUES ('hello-still', 1, 12345)")
                old.version = 3
            }
            StickerDatabase(context, name).use { upgraded ->
                val db = upgraded.readableDatabase
                assertEquals(4, db.version)
                db.rawQuery("SELECT favorite, last_used, use_count FROM sticker_state WHERE sticker_id='hello-still'", null).use {
                    assertTrue(it.moveToFirst())
                    assertEquals(1, it.getInt(0))
                    assertEquals(12345L, it.getLong(1))
                    assertEquals(0, it.getInt(2))
                }
            }
        } finally {
            context.deleteDatabase(name)
        }

        val builtInId = "hello-still"
        try {
            store.recordUsage(builtInId, 1_000L)
            store.recordUsage(builtInId, 2_000L)
            val s = store.library().builtIns.single { it.id == builtInId }
            assertEquals(2_000L, s.lastUsed)
            assertEquals(2, s.useCount)
        } finally {
            store.recordUsage(builtInId, 0L)
        }
    }

    @Test fun importsZipWithMultiplePacksAnimatedGifPngWebpAndTagsJson() {
        val gifBytes = context.assets.open("stickers/laugh-motion.gif").use { it.readBytes() }
        val pngBytes = encodePng(Color.rgb(45, 110, 85))
        val webpBytes = encodeWebp(Color.rgb(190, 80, 90))
        val tagPrefix = "zip-${UUID.randomUUID()}"
        val animPackName = "BoDong-$tagPrefix"
        val staticPackName = "BoTinh-$tagPrefix"

        withFixture("zip") { zipFile ->
            ZipOutputStream(zipFile.outputStream()).use { zos ->
                fun put(name: String, data: ByteArray) {
                    zos.putNextEntry(ZipEntry(name))
                    zos.write(data)
                    zos.closeEntry()
                }
                put("Zalo-Sticker-Packs/$animPackName/01.gif", gifBytes)
                put("Zalo-Sticker-Packs/$animPackName/tags.json", "{\"01.gif\":[\"cười bể bụng\",\"😂\"]}".toByteArray())
                put("Zalo-Sticker-Packs/$staticPackName/01.png", pngBytes)
                put("Zalo-Sticker-Packs/$staticPackName/02.webp", webpBytes)
                put(".hidden/01.png", pngBytes)
                put("__MACOSX/._01.png", pngBytes)
                put("Zalo-Sticker-Packs/readme.txt", "ignored".toByteArray())
            }

            val uri = uriFor(zipFile)
            val importer = ZipStickerImporter(context.contentResolver, store)
            val first = importer.importZip(uri)
            assertEquals(3, first.added)
            assertEquals(2, first.packs)
            assertEquals(0, first.skipped)
            assertEquals(0, first.duplicates)

            val lib = store.library()
            val animPack = lib.packs.single { it.name == animPackName }
            val staticPack = lib.packs.single { it.name == staticPackName }
            try {
                assertEquals(1, animPack.stickers.size)
                assertEquals(GIF_MIME, animPack.stickers.single().mime)
                assertEquals(listOf("cười bể bụng", "😂"), animPack.stickers.single().terms)
                assertEquals(listOf(PNG_MIME, WEBP_MIME), staticPack.stickers.map(Sticker::mime))

                val second = importer.importZip(uri)
                assertEquals(0, second.added)
                assertEquals(3, second.duplicates)
                assertEquals(0, second.skipped)
            } finally {
                store.deletePack(animPack.id)
                store.deletePack(staticPack.id)
            }
        }

        withFixture("zip") { traversalZip ->
            ZipOutputStream(traversalZip.outputStream()).use { zos ->
                zos.putNextEntry(ZipEntry("../escape-$tagPrefix.png"))
                zos.write(pngBytes)
                zos.closeEntry()
            }
            val outcome = runCatching {
                ZipStickerImporter(context.contentResolver, store).importZip(uriFor(traversalZip))
            }
            outcome.onSuccess { assertEquals(0, it.added) }
                .onFailure { assertTrue(it is StickerImportException) }
        }
    }

    @Test fun reimportingZipWithTagsJsonBackfillsExistingUntaggedStickers() {
        val pngBytes = encodePng(Color.rgb(12, 130, 145))
        val suffix = UUID.randomUUID().toString()
        val packName = "Backfill-$suffix"
        val importer = ZipStickerImporter(context.contentResolver, store)

        withFixture("zip") { untaggedZip ->
            ZipOutputStream(untaggedZip.outputStream()).use { zos ->
                zos.putNextEntry(ZipEntry("$packName/01.png"))
                zos.write(pngBytes)
                zos.closeEntry()
            }
            val first = importer.importZip(uriFor(untaggedZip))
            assertEquals(1, first.added)
            assertEquals(0, first.updatedTerms)
        }

        val packAfterFirst = store.library().packs.single { it.name == packName }
        try {
            assertTrue(packAfterFirst.stickers.single().terms.isEmpty())
            assertFalse(SuggestionEngine(store.library()).suggest("chao buoi sang").any {
                it.id == packAfterFirst.stickers.single().id
            })

            withFixture("zip") { taggedZip ->
                ZipOutputStream(taggedZip.outputStream()).use { zos ->
                    zos.putNextEntry(ZipEntry("$packName/01.png"))
                    zos.write(pngBytes)
                    zos.closeEntry()
                    zos.putNextEntry(ZipEntry("$packName/tags.json"))
                    zos.write("{\"01.png\":[\"chào buổi sáng\",\"☀️\"]}".toByteArray())
                    zos.closeEntry()
                }
                val second = importer.importZip(uriFor(taggedZip))
                assertEquals(0, second.added)
                assertEquals(1, second.duplicates)
                assertEquals(1, second.updatedTerms)
            }

            val updatedLib = store.library()
            val updatedSticker = updatedLib.packs.single { it.name == packName }.stickers.single()
            assertEquals(listOf("chào buổi sáng", "☀️"), updatedSticker.terms)
            assertEquals(updatedSticker.id, SuggestionEngine(updatedLib).suggest("chao buoi sang").first().id)
        } finally {
            store.deletePack(packAfterFirst.id)
        }
    }

    @Test fun importsTagsOnlyZipToBackfillExistingPacks() {
        val pngOne = encodePng(Color.rgb(90, 50, 140))
        val pngTwo = encodePng(Color.rgb(140, 90, 50))
        val suffix = UUID.randomUUID().toString()
        val packName = "Anh Thỏ Ngọc $suffix"
        val importer = ZipStickerImporter(context.contentResolver, store)

        withFixture("zip") { untaggedZip ->
            ZipOutputStream(untaggedZip.outputStream()).use { zos ->
                zos.putNextEntry(ZipEntry("$packName/01.png"))
                zos.write(pngOne)
                zos.closeEntry()
                zos.putNextEntry(ZipEntry("$packName/2.png"))
                zos.write(pngTwo)
                zos.closeEntry()
            }
            val first = importer.importZip(uriFor(untaggedZip))
            assertEquals(2, first.added)
        }

        val pack = store.library().packs.single { it.name == packName }
        try {
            val firstSticker = pack.stickers.single { it.name == "01" }
            val secondSticker = pack.stickers.single { it.name == "2" }
            assertTrue(firstSticker.terms.isEmpty())
            // Give second sticker a pre-existing tag to verify merge behavior
            store.update(secondSticker, secondSticker.name, listOf("nhãn cũ"))

            withFixture("zip") { patchZip ->
                ZipOutputStream(patchZip.outputStream()).use { zos ->
                    zos.putNextEntry(ZipEntry("$packName/tags.json"))
                    zos.write("{\"01.png\":[\"ăn cơm\",\"🍚\"],\"02.gif\":[\"cảm ơn\",\"🙏\"]}".toByteArray())
                    zos.closeEntry()
                }
                val patchResult = importer.importZip(uriFor(patchZip))
                assertEquals(0, patchResult.added)
                assertEquals(2, patchResult.updatedTerms)
                assertEquals(1, patchResult.tagPacksRead)
                assertEquals(1, patchResult.tagPacksMatched)
                assertEquals(0, patchResult.alreadyTagged)

                // Re-importing the same tags-only ZIP reports alreadyTagged instead of empty ZIP
                val repeatResult = importer.importZip(uriFor(patchZip))
                assertEquals(0, repeatResult.added)
                assertEquals(0, repeatResult.updatedTerms)
                assertEquals(1, repeatResult.tagPacksRead)
                assertEquals(1, repeatResult.tagPacksMatched)
                assertEquals(2, repeatResult.alreadyTagged)
            }

            val patchedLib = store.library()
            val patchedPack = patchedLib.packs.single { it.name == packName }
            val patchedFirst = patchedPack.stickers.single { it.id == firstSticker.id }
            val patchedSecond = patchedPack.stickers.single { it.id == secondSticker.id }
            assertEquals(listOf("ăn cơm", "🍚"), patchedFirst.terms)
            assertEquals(listOf("nhãn cũ", "cảm ơn", "🙏"), patchedSecond.terms)
            val scopedEngine = SuggestionEngine(
                StickerLibrary(stickers = listOf(patchedFirst, patchedSecond), packs = listOf(patchedPack))
            )
            assertEquals(patchedFirst.id, scopedEngine.suggest("an com").first().id)
            assertEquals(patchedSecond.id, scopedEngine.suggest("tks").first().id)

            // Replace mode replaces stale/old noisy tags instead of keeping them merged
            withFixture("zip") { replaceZip ->
                ZipOutputStream(replaceZip.outputStream()).use { zos ->
                    zos.putNextEntry(ZipEntry("$packName/tags.json"))
                    zos.write("{\"_mode\":\"replace\",\"01.png\":[\"đỉnh chóp\",\"👍\"],\"02.gif\":[\"cạn lời\",\"😐\"]}".toByteArray())
                    zos.closeEntry()
                }
                val replaceResult = importer.importZip(uriFor(replaceZip))
                assertEquals(0, replaceResult.added)
                assertEquals(2, replaceResult.updatedTerms)
                assertEquals(1, replaceResult.tagPacksRead)
                assertEquals(1, replaceResult.tagPacksMatched)

                val repeatReplace = importer.importZip(uriFor(replaceZip))
                assertEquals(0, repeatReplace.updatedTerms)
                assertEquals(2, repeatReplace.alreadyTagged)
            }

            val replacedPack = store.library().packs.single { it.name == packName }
            assertEquals(listOf("đỉnh chóp", "👍"), replacedPack.stickers.single { it.id == firstSticker.id }.terms)
            assertEquals(listOf("cạn lời", "😐"), replacedPack.stickers.single { it.id == secondSticker.id }.terms)
        } finally {
            store.deletePack(pack.id)
        }
    }

    private fun encodePng(color: Int): ByteArray {
        val bitmap = Bitmap.createBitmap(16, 16, Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(color)
        val out = ByteArrayOutputStream()
        assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, out))
        bitmap.recycle()
        return out.toByteArray()
    }

    private fun encodeWebp(color: Int): ByteArray {
        val bitmap = Bitmap.createBitmap(16, 16, Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(color)
        val out = ByteArrayOutputStream()
        @Suppress("DEPRECATION")
        val format = if (Build.VERSION.SDK_INT >= 30) Bitmap.CompressFormat.WEBP_LOSSLESS else Bitmap.CompressFormat.WEBP
        assertTrue(bitmap.compress(format, 100, out))
        bitmap.recycle()
        return out.toByteArray()
    }

    private fun buildAnimatedWebp(vararg frames: ByteArray): ByteArray {
        val frameChunks = frames.map(::extractPrimaryFrameChunk)
        val body = ByteArrayOutputStream()
        // VP8X: animation (0x02) + alpha (0x10), 16x16 canvas (width-1 = 15, height-1 = 15)
        body.write(chunk("VP8X", ByteArray(10).apply {
            this[0] = 0x12
            this[4] = 15
            this[7] = 15
        }))
        // ANIM: transparent background + infinite loop (0)
        body.write(chunk("ANIM", ByteArray(6)))
        for (frameChunk in frameChunks) {
            val header = ByteArray(16).apply {
                this[6] = 15
                this[9] = 15
                this[12] = 120
                this[15] = 0x02
            }
            val anmfPayload = ByteArrayOutputStream().apply {
                write(header)
                write(frameChunk)
            }.toByteArray()
            body.write(chunk("ANMF", anmfPayload))
        }
        val payload = body.toByteArray()
        return ByteBuffer.allocate(12 + payload.size).order(ByteOrder.LITTLE_ENDIAN).apply {
            put("RIFF".toByteArray(Charsets.US_ASCII))
            putInt(4 + payload.size)
            put("WEBP".toByteArray(Charsets.US_ASCII))
            put(payload)
        }.array()
    }

    private fun extractPrimaryFrameChunk(webp: ByteArray): ByteArray {
        val buf = ByteBuffer.wrap(webp).order(ByteOrder.LITTLE_ENDIAN)
        var offset = 12
        while (offset + 8 <= webp.size) {
            val fourCc = String(webp, offset, 4, Charsets.US_ASCII)
            val size = buf.getInt(offset + 4)
            val padded = size + (size and 1)
            if (fourCc == "VP8L" || fourCc == "VP8 ") {
                return webp.copyOfRange(offset, offset + 8 + padded)
            }
            offset += 8 + padded
        }
        error("No VP8/VP8L frame chunk found in WebP fixture")
    }

    private fun chunk(fourCc: String, payload: ByteArray): ByteArray {
        val padded = payload.size + (payload.size and 1)
        return ByteBuffer.allocate(8 + padded).order(ByteOrder.LITTLE_ENDIAN).apply {
            put(fourCc.toByteArray(Charsets.US_ASCII))
            putInt(payload.size)
            put(payload)
            if (payload.size and 1 != 0) put(0)
        }.array()
    }

    private fun withFixture(ext: String = "gif", action: (File) -> Unit) {
        val source = File(staging, "fixture-${UUID.randomUUID()}.$ext")
        try {
            action(source)
        } finally {
            source.delete()
        }
    }

    private fun uriFor(file: File) =
        FileProvider.getUriForFile(context, "${context.packageName}.stickers", file)
}
