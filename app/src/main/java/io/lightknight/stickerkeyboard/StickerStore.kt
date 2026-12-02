package io.lightknight.stickerkeyboard

import android.annotation.SuppressLint
import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.provider.OpenableColumns
import androidx.core.content.FileProvider
import com.bumptech.glide.gifdecoder.GifDecoder
import com.bumptech.glide.gifdecoder.GifHeaderParser
import org.json.JSONArray
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.nio.BufferUnderflowException
import java.security.MessageDigest
import java.text.Normalizer
import java.util.Locale
import java.util.concurrent.Executors

internal class StickerImportException(message: String) : IOException(message)

internal data class ImportProgress(
    val processed: Int,
    val added: Int,
    val packs: Int,
    val currentPack: String,
)

internal class StickerStore private constructor(private val context: Context) {
    private data class StickerState(val favorite: Boolean, val lastUsed: Long, val useCount: Int)

    private val database = StickerDatabase(context)
    // Reuse the v1 directory so upgrading preserves the existing sticker files.
    private val libraryDir = File(context.filesDir, "gifs")
    private val outgoingDir = File(context.cacheDir, "outgoing")
    private val columns = arrayOf("id", "name", "terms", "mime")
    private var cachedLibrary: StickerLibrary? = null
    private val cachedBuiltInPacks: List<StickerPack> by lazy { loadBuiltInPacks() }

    private fun loadBuiltInPacks(): List<StickerPack> = runCatching {
        context.assets.open("stickers/catalog.json").bufferedReader().use { reader ->
            StickerCatalog.parseBuiltInPacks(reader.readText())
        }
    }.getOrElse { listOf(StickerCatalog.originalsPack) }

    fun licensesText(): String = runCatching {
        context.assets.open("stickers/LICENSES.txt").bufferedReader().use { it.readText() }
    }.getOrElse {
        "Sticker Keyboard — Bộ sticker mặc định sử dụng tài nguyên từ Microsoft Fluent UI Emoji (MIT), " +
            "Google Noto Emoji Animation (CC BY 4.0), Blobfox (Apache 2.0), OpenMoji (CC BY-SA 4.0) " +
            "và các bộ nhân vật gốc do Sticker Keyboard thiết kế."
    }

    @Synchronized
    fun library(): StickerLibrary {
        cachedLibrary?.let { return it }
        val db = database.readableDatabase
        val states = db.query(
            "sticker_state",
            arrayOf("sticker_id", "favorite", "last_used", "use_count"),
            null,
            null,
            null,
            null,
            null,
        ).use { cursor ->
            buildMap {
                while (cursor.moveToNext()) {
                    put(
                        cursor.getString(0),
                        StickerState(cursor.getInt(1) != 0, cursor.getLong(2), cursor.getInt(3)),
                    )
                }
            }
        }
        val existingFiles = libraryDir.list()?.toHashSet().orEmpty()
        val stickers = db.query("stickers", columns, null, null, null, null, "added DESC, id").use { cursor ->
            buildList {
                while (cursor.moveToNext()) {
                    val id = cursor.getString(0)
                    val mime = cursor.getString(3)
                    if ("$id.${mimeExtension(mime)}" !in existingFiles) continue
                    val rawTerms = cursor.getString(2)
                    val terms = if (rawTerms == "[]" || rawTerms.isEmpty()) {
                        emptyList()
                    } else {
                        val json = JSONArray(rawTerms)
                        List(json.length()) { json.getString(it) }
                    }
                    val state = states[id]
                    add(
                        Sticker(
                            id = id,
                            name = cursor.getString(1),
                            mime = mime,
                            terms = terms,
                            favorite = state?.favorite ?: false,
                            lastUsed = state?.lastUsed ?: 0L,
                            useCount = state?.useCount ?: 0,
                        )
                    )
                }
            }
        }
        val byId = stickers.associateBy(Sticker::id)
        val packs = db.rawQuery(
            "SELECT packs.id, packs.name, pack_items.sticker_id FROM packs JOIN pack_items " +
                "ON packs.id = pack_items.pack_id ORDER BY packs.name COLLATE NOCASE, packs.id, pack_items.position",
            null,
        ).use { cursor ->
            val grouped = linkedMapOf<Pair<String, String>, MutableList<Sticker>>()
            while (cursor.moveToNext()) {
                val sticker = byId[cursor.getString(2)] ?: continue
                val key = cursor.getString(0) to cursor.getString(1)
                grouped.getOrPut(key) { mutableListOf() }.add(sticker)
            }
            grouped.map { (pack, members) -> StickerPack(pack.first, pack.second, members.toList()) }
        }
        val builtInPacks = cachedBuiltInPacks.map { pack ->
            val updatedStickers = pack.stickers.map { builtIn ->
                val state = states[builtIn.id] ?: return@map builtIn
                builtIn.copy(favorite = state.favorite, lastUsed = state.lastUsed, useCount = state.useCount)
            }
            pack.copy(stickers = updatedStickers)
        }
        val builtIns = builtInPacks.flatMap(StickerPack::stickers)
        return StickerLibrary(stickers, packs, builtIns, builtInPacks).also { cachedLibrary = it }
    }

    @Synchronized
    fun <T> runInTransaction(block: () -> T): T {
        val db = database.writableDatabase
        db.beginTransaction()
        try {
            val result = block()
            db.setTransactionSuccessful()
            return result
        } finally {
            db.endTransaction()
            cachedLibrary = null
        }
    }

    @Synchronized
    fun importSticker(
        uri: Uri,
        fileName: String? = null,
        initialTerms: List<String> = emptyList(),
        autoTagFromName: Boolean = false,
    ): String = importStickerWithOutcome(uri, fileName, initialTerms, autoTagFromName).first

    @Synchronized
    fun importStickerWithOutcome(
        uri: Uri,
        fileName: String? = null,
        initialTerms: List<String> = emptyList(),
        autoTagFromName: Boolean = false,
    ): Pair<String, Boolean> {
        if (uri.scheme != "content") {
            throw StickerImportException("Hãy chọn hoặc chia sẻ ảnh PNG, GIF hay WebP.")
        }
        val resolvedFileName = fileName ?: displayName(uri)
        val source = context.contentResolver.openInputStream(uri)
            ?: throw StickerImportException("Không đọc được tệp đã chọn.")
        return source.use { importStreamWithOutcome(it, resolvedFileName, initialTerms, autoTagFromName) }
    }

    @Synchronized
    fun importStream(
        input: InputStream,
        fileName: String,
        initialTerms: List<String> = emptyList(),
        autoTagFromName: Boolean = false,
    ): String = importStreamWithOutcome(input, fileName, initialTerms, autoTagFromName).first

    @Synchronized
    fun importStreamWithOutcome(
        input: InputStream,
        fileName: String,
        initialTerms: List<String> = emptyList(),
        autoTagFromName: Boolean = false,
    ): Pair<String, Boolean> {
        makeDirectory(libraryDir)
        val rawTerms = if (initialTerms.isNotEmpty() || !autoTagFromName) {
            initialTerms
        } else {
            extractInitialTermsFromFileName(fileName)
        }
        val cleanedTerms = dedupeTerms(rawTerms)
        val temp = File.createTempFile("import-", ".tmp", libraryDir)
        try {
            val digest = copyStreamWithLimit(input, temp)
            val existing = database.readableDatabase.query(
                "stickers", arrayOf("mime", "terms"), "id = ?", arrayOf(digest), null, null, null
            ).use { if (it.moveToFirst()) it.getString(0) to it.getString(1) else null }
            val existingMime = existing?.first
            if (existingMime != null && fileFor(digest, existingMime).isFile) {
                var backfilled = false
                if (cleanedTerms.isNotEmpty() && existing.second == "[]") {
                    database.writableDatabase.update("stickers", ContentValues().apply {
                        put("terms", JSONArray(cleanedTerms).toString())
                    }, "id = ?", arrayOf(digest))
                    cachedLibrary = null
                    backfilled = true
                }
                return digest to backfilled
            }

            val mime = validateSticker(temp)
            val destination = fileFor(digest, mime)
            if (!temp.renameTo(destination)) throw IOException("Could not commit sticker file")
            if (existingMime == null) {
                try {
                    database.writableDatabase.insertOrThrow("stickers", null, ContentValues().apply {
                        put("id", digest)
                        put("name", stickerName(fileName))
                        put("terms", JSONArray(cleanedTerms).toString())
                        put("added", System.currentTimeMillis())
                        put("mime", mime)
                    })
                } catch (failure: Exception) {
                    destination.delete()
                    throw failure
                }
            }
            cachedLibrary = null
            return digest to false
        } finally {
            temp.delete()
        }
    }

    @Synchronized
    fun backfillTermsIfEmpty(stickerId: String, terms: List<String>, replaceExisting: Boolean = false): Boolean {
        val cleaned = dedupeTerms(terms)
        if (cleaned.isEmpty()) return false
        val db = database.writableDatabase
        val currentRaw = db.query(
            "stickers", arrayOf("terms"), "id = ?", arrayOf(stickerId), null, null, null
        ).use { if (it.moveToFirst()) it.getString(0) else null } ?: return false
        if (currentRaw == "[]") {
            db.update("stickers", ContentValues().apply {
                put("terms", JSONArray(cleaned).toString())
            }, "id = ?", arrayOf(stickerId))
            cachedLibrary = null
            return true
        }
        if (replaceExisting) {
            val existing: List<String> = runCatching {
                val arr = JSONArray(currentRaw)
                List(arr.length()) { arr.optString(it) }
            }.getOrElse { emptyList() }
            if (cleaned != existing) {
                db.update("stickers", ContentValues().apply {
                    put("terms", JSONArray(cleaned).toString())
                }, "id = ?", arrayOf(stickerId))
                cachedLibrary = null
                return true
            }
        }
        return false
    }

    internal data class PackTagPatchOutcome(
        val packMatched: Boolean,
        val updated: Int = 0,
        val alreadyTagged: Int = 0,
    )

    @Synchronized
    fun backfillPackTermsByName(
        packName: String,
        tagMap: Map<String, List<String>>,
        replaceExisting: Boolean = false,
    ): PackTagPatchOutcome {
        if (tagMap.isEmpty()) return PackTagPatchOutcome(packMatched = false)
        val byFull = hashMapOf<String, List<String>>()
        val byStem = hashMapOf<String, List<String>>()
        val byIndex = hashMapOf<Int, List<String>>()
        for ((rawKey, terms) in tagMap) {
            val cleaned = dedupeTerms(terms)
            if (cleaned.isEmpty()) continue
            val full = normalizeTagKey(rawKey)
            if (full.isNotEmpty()) byFull[full] = cleaned
            val stem = normalizeTagKey(rawKey.substringBeforeLast('.', rawKey))
            if (stem.isNotEmpty()) {
                byStem[stem] = cleaned
                stem.toIntOrNull()?.let { byIndex[it] = cleaned }
            }
        }
        if (byFull.isEmpty() && byStem.isEmpty()) return PackTagPatchOutcome(packMatched = false)
        val canonicalTarget = canonicalPackKey(packName)
        val foldedTarget = foldVietnamese(normalizeText(packName))
        val db = database.writableDatabase
        val packId = db.query("packs", arrayOf("id", "name"), null, null, null, null, null).use { cursor ->
            var exactMatch: String? = null
            var foldedMatch: String? = null
            while (cursor.moveToNext()) {
                val id = cursor.getString(0)
                val dbName = cursor.getString(1)
                if (canonicalPackKey(dbName) == canonicalTarget) {
                    exactMatch = id
                    break
                }
                if (foldedMatch == null && foldedTarget.isNotEmpty() &&
                    foldVietnamese(normalizeText(dbName)) == foldedTarget
                ) {
                    foldedMatch = id
                }
            }
            exactMatch ?: foldedMatch
        } ?: return PackTagPatchOutcome(packMatched = false)

        var updated = 0
        var alreadyTagged = 0
        val rows = db.rawQuery(
            "SELECT stickers.id, stickers.name, stickers.terms, pack_items.position FROM stickers " +
                "JOIN pack_items ON stickers.id = pack_items.sticker_id WHERE pack_items.pack_id = ? " +
                "ORDER BY pack_items.position",
            arrayOf(packId),
        ).use { cursor ->
            buildList {
                while (cursor.moveToNext()) {
                    add(
                        Quad(
                            cursor.getString(0),
                            cursor.getString(1),
                            cursor.getString(2),
                            cursor.getInt(3),
                        )
                    )
                }
            }
        }
        for ((id, name, rawTerms, position) in rows) {
            val nameKey = normalizeTagKey(name)
            val nameStem = normalizeTagKey(name.substringBeforeLast('.', name))
            val nameNum = nameStem.toIntOrNull()
                ?: TRAILING_NUMBER_REGEX.find(nameStem)?.groupValues?.get(1)?.toIntOrNull()
            val matchedTerms = byFull[nameKey]
                ?: byStem[nameKey]
                ?: byStem[nameStem]
                ?: nameNum?.let { byIndex[it] }
                ?: (if (nameNum == null) byIndex[position + 1] else null)
                ?: continue
            val existing: List<String> = if (rawTerms.isEmpty() || rawTerms == "[]") {
                emptyList()
            } else {
                runCatching {
                    val arr = JSONArray(rawTerms)
                    List(arr.length()) { arr.optString(it) }
                }.getOrElse { emptyList() }
            }
            val nextTerms = if (replaceExisting) dedupeTerms(matchedTerms) else dedupeTerms(existing + matchedTerms)
            if (nextTerms != existing) {
                db.update("stickers", ContentValues().apply {
                    put("terms", JSONArray(nextTerms).toString())
                }, "id = ?", arrayOf(id))
                updated++
            } else {
                alreadyTagged++
            }
        }
        if (updated > 0) cachedLibrary = null
        return PackTagPatchOutcome(packMatched = true, updated = updated, alreadyTagged = alreadyTagged)
    }

    private data class Quad<A, B, C, D>(val first: A, val second: B, val third: C, val fourth: D)

    @Synchronized
    fun addToPack(folderName: String, stickerIds: List<String>): Int {
        if (stickerIds.isEmpty()) return 0
        val name = folderName.trim().take(80).ifEmpty { "Bộ sticker" }
        val canonical = canonicalPackKey(name)
        val db = database.writableDatabase
        db.beginTransaction()
        try {
            val existingPacks = db.query("packs", arrayOf("id", "name"), null, null, null, null, null).use { cursor ->
                buildList {
                    while (cursor.moveToNext()) add(cursor.getString(0) to cursor.getString(1))
                }
            }
            val matchedId = existingPacks.firstOrNull { canonicalPackKey(it.second) == canonical }?.first
            val packId = if (matchedId != null) {
                matchedId
            } else {
                val existingIds = existingPacks.mapTo(HashSet()) { it.first }
                var candidate = sha256(canonical)
                var suffix = 1
                while (candidate in existingIds) {
                    candidate = sha256("$canonical#$suffix")
                    suffix++
                }
                db.insertOrThrow("packs", null, ContentValues().apply {
                    put("id", candidate)
                    put("name", name)
                })
                candidate
            }
            var position = db.rawQuery(
                "SELECT COALESCE(MAX(position) + 1, 0) FROM pack_items WHERE pack_id = ?", arrayOf(packId)
            ).use {
                it.moveToFirst()
                it.getInt(0)
            }
            var added = 0
            for (id in stickerIds) {
                val changes = db.insertWithOnConflict("pack_items", null, ContentValues().apply {
                    put("pack_id", packId)
                    put("sticker_id", id)
                    put("position", position)
                }, SQLiteDatabase.CONFLICT_IGNORE)
                if (changes != -1L) {
                    position++
                    added++
                }
            }
            db.setTransactionSuccessful()
            cachedLibrary = null
            return added
        } finally {
            db.endTransaction()
        }
    }

    @Synchronized
    fun renamePack(packId: String, newName: String) {
        val trimmed = newName.trim().take(80)
        if (trimmed.isEmpty()) return
        database.writableDatabase.update("packs", ContentValues().apply {
            put("name", trimmed)
        }, "id = ?", arrayOf(packId))
        cachedLibrary = null
    }

    @Synchronized
    fun deletePack(packId: String, deleteOrphanStickers: Boolean = true) {
        val db = database.writableDatabase
        val orphans = mutableListOf<Pair<String, String>>()
        db.beginTransaction()
        try {
            val memberIds = db.rawQuery(
                "SELECT sticker_id FROM pack_items WHERE pack_id = ?", arrayOf(packId)
            ).use { cursor ->
                buildList { while (cursor.moveToNext()) add(cursor.getString(0)) }
            }
            db.delete("packs", "id = ?", arrayOf(packId))
            if (deleteOrphanStickers && memberIds.isNotEmpty()) {
                for (id in memberIds) {
                    val stillUsed = db.rawQuery(
                        "SELECT 1 FROM pack_items WHERE sticker_id = ? LIMIT 1", arrayOf(id)
                    ).use { it.moveToFirst() }
                    if (!stillUsed) {
                        val mime = db.query(
                            "stickers", arrayOf("mime"), "id = ?", arrayOf(id), null, null, null
                        ).use { if (it.moveToFirst()) it.getString(0) else null }
                        if (mime != null) orphans.add(id to mime)
                        db.delete("stickers", "id = ?", arrayOf(id))
                        db.delete("sticker_state", "sticker_id = ?", arrayOf(id))
                    }
                }
            }
            db.setTransactionSuccessful()
            cachedLibrary = null
        } finally {
            db.endTransaction()
        }
        for ((id, mime) in orphans) {
            fileFor(id, mime).delete()
        }
    }

    @Synchronized
    fun addTermsToPack(packId: String, extraTerms: List<String>): Int {
        val cleaned = dedupeTerms(extraTerms)
        if (cleaned.isEmpty()) return 0
        val db = database.writableDatabase
        var updated = 0
        db.beginTransaction()
        try {
            val rows = db.rawQuery(
                "SELECT stickers.id, stickers.terms FROM stickers " +
                    "JOIN pack_items ON stickers.id = pack_items.sticker_id " +
                    "WHERE pack_items.pack_id = ?",
                arrayOf(packId),
            ).use { cursor ->
                buildList {
                    while (cursor.moveToNext()) {
                        add(cursor.getString(0) to cursor.getString(1))
                    }
                }
            }
            for ((id, rawTerms) in rows) {
                val json = JSONArray(rawTerms)
                val existing = List(json.length()) { json.getString(it) }
                val merged = dedupeTerms(existing + cleaned)
                if (merged != existing) {
                    db.update("stickers", ContentValues().apply {
                        put("terms", JSONArray(merged).toString())
                    }, "id = ?", arrayOf(id))
                    updated++
                }
            }
            db.setTransactionSuccessful()
            cachedLibrary = null
            return updated
        } finally {
            db.endTransaction()
        }
    }

    @Synchronized
    fun setFavorite(stickerId: String, favorite: Boolean) {
        val db = database.writableDatabase
        db.beginTransaction()
        try {
            db.execSQL(
                "INSERT OR IGNORE INTO sticker_state(sticker_id, favorite, last_used, use_count) VALUES(?, 0, 0, 0)",
                arrayOf<Any>(stickerId),
            )
            db.execSQL(
                "UPDATE sticker_state SET favorite = ? WHERE sticker_id = ?",
                arrayOf<Any>(if (favorite) 1L else 0L, stickerId),
            )
            db.setTransactionSuccessful()
            cachedLibrary = null
        } finally {
            db.endTransaction()
        }
    }

    @Synchronized
    fun recordUsage(stickerId: String, now: Long = System.currentTimeMillis()) {
        val db = database.writableDatabase
        db.beginTransaction()
        try {
            db.execSQL(
                "INSERT OR IGNORE INTO sticker_state(sticker_id, favorite, last_used, use_count) VALUES(?, 0, 0, 0)",
                arrayOf<Any>(stickerId),
            )
            if (now > 0L) {
                db.execSQL(
                    "UPDATE sticker_state SET last_used = ?, use_count = use_count + 1 WHERE sticker_id = ?",
                    arrayOf<Any>(now, stickerId),
                )
            } else {
                db.execSQL(
                    "UPDATE sticker_state SET last_used = 0, use_count = 0 WHERE sticker_id = ?",
                    arrayOf<Any>(stickerId),
                )
            }
            db.setTransactionSuccessful()
            cachedLibrary = null
        } finally {
            db.endTransaction()
        }
    }

    @Synchronized
    fun update(sticker: Sticker, name: String, terms: List<String>) {
        database.writableDatabase.update("stickers", ContentValues().apply {
            put("name", name.trim().take(80).ifEmpty { sticker.name })
            put("terms", JSONArray(dedupeTerms(terms)).toString())
        }, "id = ?", arrayOf(sticker.id))
        cachedLibrary = null
    }

    @Synchronized
    fun delete(sticker: Sticker) {
        if (sticker.asset) return
        val file = fileFor(sticker.id, sticker.mime)
        if (file.exists() && !file.delete()) throw IOException("Could not delete sticker file")
        val db = database.writableDatabase
        db.delete("stickers", "id = ?", arrayOf(sticker.id))
        db.delete("sticker_state", "sticker_id = ?", arrayOf(sticker.id))
        db.execSQL("DELETE FROM packs WHERE NOT EXISTS (SELECT 1 FROM pack_items WHERE pack_id = packs.id)")
        cachedLibrary = null
    }

    fun mediaModel(sticker: Sticker): Any = if (sticker.asset) {
        "file:///android_asset/${sticker.assetRelativePath}"
    } else {
        fileFor(sticker.id, sticker.mime)
    }

    @Synchronized
    fun outbound(sticker: Sticker): Uri {
        makeDirectory(outgoingDir)
        val fileName = "${sticker.id}.${sticker.extension}"
        val now = System.currentTimeMillis()
        val destination = File(outgoingDir, fileName)
        outgoingDir.listFiles()?.filter { it != destination && it.lastModified() < now - OUTGOING_AGE }
            ?.forEach { it.delete() }
        if (!destination.isFile) {
            val temp = File.createTempFile("share-", ".tmp", outgoingDir)
            try {
                val source = if (sticker.asset) context.assets.open(sticker.assetRelativePath)
                    else fileFor(sticker.id, sticker.mime).inputStream()
                source.use { input -> temp.outputStream().use { input.copyTo(it) } }
                if (!temp.renameTo(destination)) throw IOException("Could not prepare sticker")
            } finally {
                temp.delete()
            }
        }
        destination.setLastModified(now)
        return FileProvider.getUriForFile(context, "${context.packageName}.stickers", destination)
    }

    private fun copyStreamWithLimit(input: InputStream, target: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        target.outputStream().use { output ->
            val buffer = ByteArray(32 * 1024)
            var total = 0
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                if (total > MAX_STICKER_BYTES) throw StickerImportException("Ảnh vượt quá giới hạn 15 MiB.")
                digest.update(buffer, 0, count)
                output.write(buffer, 0, count)
            }
        }
        return digest.digest().hex()
    }

    private fun validateSticker(file: File): String {
        val signature = ByteArray(12)
        val count = file.inputStream().use { it.read(signature) }
        val mime = when {
            count >= 8 && signature.copyOf(8).contentEquals(PNG_SIGNATURE) -> PNG_MIME
            count >= 6 && signature.decodeToString(0, 6) in listOf("GIF87a", "GIF89a") -> GIF_MIME
            count == 12 &&
                signature.decodeToString(0, 4) == "RIFF" &&
                signature.decodeToString(8, 12) == "WEBP" &&
                file.length() >= 20L -> WEBP_MIME
            else -> throw StickerImportException("Tệp đã chọn không phải ảnh PNG, GIF hay WebP.")
        }
        if (mime == GIF_MIME) validateGifHeader(file)
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.path, bounds)
        if (bounds.outMimeType != mime || !validDimensions(bounds.outWidth, bounds.outHeight)) {
            throw StickerImportException("Ảnh bị hỏng hoặc kích thước quá lớn.")
        }
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 256) sample *= 2
        val preview = BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
        if (preview != null) {
            preview.recycle()
        } else if (mime == WEBP_MIME && Build.VERSION.SDK_INT >= 28) {
            val decoded = runCatching {
                ImageDecoder.decodeBitmap(ImageDecoder.createSource(file)) { decoder, _, _ ->
                    decoder.setTargetSampleSize(sample)
                }
            }.getOrNull() ?: throw StickerImportException("Không giải mã được ảnh.")
            decoded.recycle()
        } else {
            throw StickerImportException("Không giải mã được ảnh.")
        }
        return mime
    }

    private fun validateGifHeader(file: File) {
        val data = file.readBytes()
        val header = try {
            GifHeaderParser().setData(data).parseHeader()
        } catch (_: BufferUnderflowException) {
            throw StickerImportException("GIF bị hỏng hoặc chưa tải xong.")
        } catch (_: IllegalArgumentException) {
            throw StickerImportException("GIF bị hỏng hoặc có kích thước ảnh quá lớn.")
        }
        if (header.status != GifDecoder.STATUS_OK || header.numFrames == 0 ||
            !validDimensions(header.width, header.height)
        ) {
            throw StickerImportException("GIF bị hỏng hoặc có kích thước ảnh quá lớn.")
        }
    }

    private fun validDimensions(width: Int, height: Int): Boolean =
        width in 1..8192 && height in 1..8192 && width.toLong() * height <= MAX_PIXELS

    private fun displayName(uri: Uri): String =
        runCatching {
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { if (it.moveToFirst()) it.getString(0) else null }
        }.getOrNull().orEmpty()

    private fun stickerName(name: String) =
        name.substringBeforeLast('.', name).trim().take(80).ifEmpty { "Sticker đã lưu" }

    private fun canonicalPackKey(name: String): String =
        Normalizer.normalize(name.trim().lowercase(Locale.ROOT), Normalizer.Form.NFC)

    private fun sha256(text: String): String =
        MessageDigest.getInstance("SHA-256").digest(text.toByteArray()).hex()

    private fun fileFor(id: String, mime: String) =
        File(libraryDir, "$id.${mimeExtension(mime)}")

    private fun ByteArray.hex() = joinToString("") { "%02x".format(Locale.ROOT, it) }

    private fun makeDirectory(directory: File) {
        if (!directory.isDirectory && !directory.mkdirs()) throw IOException("Could not create sticker directory")
    }

    companion object {
        const val MAX_STICKER_BYTES = 15 * 1024 * 1024
        private val TRAILING_NUMBER_REGEX = Regex("(\\d+)$")
        private val PNG_SIGNATURE = byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)
        private const val MAX_PIXELS = 16_777_216L
        private const val OUTGOING_AGE = 48L * 60 * 60 * 1000
        val io = Executors.newSingleThreadExecutor()

        @SuppressLint("StaticFieldLeak") // get() supplies only the application context.
        private var instance: StickerStore? = null

        @Synchronized
        fun get(context: Context): StickerStore =
            instance ?: StickerStore(context.applicationContext).also { instance = it }
    }
}
