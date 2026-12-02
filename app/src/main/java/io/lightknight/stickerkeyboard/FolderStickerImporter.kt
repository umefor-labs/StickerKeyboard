package io.lightknight.stickerkeyboard

import android.content.ContentResolver
import android.net.Uri
import android.os.SystemClock
import android.provider.DocumentsContract
import android.provider.DocumentsContract.Document
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.text.Normalizer
import java.util.Locale

internal data class FolderImportResult(
    val added: Int,
    val packs: Int,
    val skipped: Int,
    val duplicates: Int,
    val updatedTerms: Int = 0,
    val tagPacksRead: Int = 0,
    val tagPacksMatched: Int = 0,
    val alreadyTagged: Int = 0,
)

internal const val MAX_TAGS_JSON_BYTES = 512 * 1024
private val STICKER_MIMES = setOf(PNG_MIME, GIF_MIME, WEBP_MIME)
private val STICKER_EXTENSIONS = setOf("png", "gif", "webp")

internal fun isStickerFileName(fileName: String): Boolean =
    fileName.substringAfterLast('.', "").lowercase(Locale.ROOT) in STICKER_EXTENSIONS

internal fun normalizeTagKey(name: String): String =
    Normalizer.normalize(name.trim().lowercase(Locale.ROOT), Normalizer.Form.NFC)

internal fun resolveFolderInitialTerms(fileName: String, tagMap: Map<String, List<String>>): List<String> {
    val fullKey = normalizeTagKey(fileName)
    val stemKey = normalizeTagKey(fileName.substringBeforeLast('.', fileName))
    val explicit = tagMap[fullKey].orEmpty() +
        if (stemKey != fullKey) tagMap[stemKey].orEmpty() else emptyList()
    return dedupeTerms(explicit + extractInitialTermsFromFileName(fileName))
}

internal fun readLimitedStreamBytes(input: InputStream, maxBytes: Int): ByteArray? {
    val out = ByteArrayOutputStream()
    val buffer = ByteArray(8192)
    var total = 0
    while (true) {
        val count = input.read(buffer)
        if (count < 0) break
        total += count
        if (total > maxBytes) return null
        out.write(buffer, 0, count)
    }
    return out.toByteArray()
}

internal data class ParsedTagsJson(
    val tags: Map<String, List<String>> = emptyMap(),
    val replaceExisting: Boolean = false,
)

internal fun parseTagsJsonBytes(bytes: ByteArray): Map<String, List<String>> =
    parseTagsJsonDocument(bytes).tags

internal fun parseTagsJsonDocument(bytes: ByteArray): ParsedTagsJson = runCatching {
    val json = JSONObject(bytes.toString(Charsets.UTF_8))
    var replaceExisting = false
    val tags = buildMap {
        val keys = json.keys()
        while (keys.hasNext()) {
            val rawKey = keys.next()
            if (rawKey.equals("_mode", ignoreCase = true)) {
                replaceExisting = json.optString(rawKey).equals("replace", ignoreCase = true)
                continue
            }
            val key = normalizeTagKey(rawKey)
            if (key.isEmpty()) continue
            val value = json.opt(rawKey)
            val parsed = when (value) {
                is JSONArray -> dedupeTerms(List(value.length()) { value.optString(it) })
                is String -> parseTermsInput(value)
                else -> emptyList()
            }
            if (parsed.isNotEmpty()) put(key, parsed)
        }
    }
    ParsedTagsJson(tags = tags, replaceExisting = replaceExisting)
}.getOrElse { ParsedTagsJson() }

internal class FolderStickerImporter(
    private val resolver: ContentResolver,
    private val store: StickerStore,
) {
    private data class Entry(val id: String, val name: String, val mime: String) {
        val isFolder get() = mime == Document.MIME_TYPE_DIR
        val isSticker get() = !isFolder && (mime in STICKER_MIMES || isStickerFileName(name))
    }

    fun importTree(tree: Uri, onProgress: ((ImportProgress) -> Unit)? = null): FolderImportResult {
        if (!DocumentsContract.isTreeUri(tree)) throw StickerImportException("Hãy chọn một thư mục sticker.")
        val rootId = DocumentsContract.getTreeDocumentId(tree)
        val rootUri = DocumentsContract.buildDocumentUriUsingTree(tree, rootId)
        val rootName = resolver.query(rootUri, arrayOf(Document.COLUMN_DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) it.getString(0) else null
        } ?: throw StickerImportException("Không đọc được thư mục đã chọn.")
        val children = list(tree, rootId)
        val folders = buildList {
            add(rootName to children)
            for (child in children.filter(Entry::isFolder)) add(child.name to list(tree, child.id))
        }
        var added = 0
        var packs = 0
        var skipped = 0
        var duplicates = 0
        var updatedTerms = 0
        var tagPacksRead = 0
        var tagPacksMatched = 0
        var alreadyTagged = 0
        var processed = 0
        var lastReportAt = 0L
        for ((name, entries) in folders) {
            val parsedTags = readTagsJson(tree, entries)
            val tagMap = parsedTags.tags
            val stickerEntries = entries.filter(Entry::isSticker)
            if (stickerEntries.isEmpty() && tagMap.isNotEmpty()) {
                tagPacksRead++
                val outcome = store.runInTransaction {
                    store.backfillPackTermsByName(name, tagMap, parsedTags.replaceExisting)
                }
                if (outcome.packMatched) tagPacksMatched++
                updatedTerms += outcome.updated
                alreadyTagged += outcome.alreadyTagged
                continue
            }
            val ids = store.runInTransaction {
                val importedIds = buildList {
                    for (entry in stickerEntries) {
                        val uri = DocumentsContract.buildDocumentUriUsingTree(tree, entry.id)
                        val initialTerms = resolveFolderInitialTerms(entry.name, tagMap)
                        try {
                            val (id, backfilled) = store.importStickerWithOutcome(uri, entry.name, initialTerms)
                            val replaced = !backfilled && parsedTags.replaceExisting &&
                                store.backfillTermsIfEmpty(id, initialTerms, replaceExisting = true)
                            if (backfilled || replaced) updatedTerms++
                            add(id)
                        } catch (_: IOException) {
                            skipped++
                        } catch (_: SecurityException) {
                            skipped++
                        } catch (_: IllegalArgumentException) {
                            skipped++
                        }
                        processed++
                        val now = SystemClock.uptimeMillis()
                        if (now - lastReportAt >= PROGRESS_INTERVAL_MS) {
                            lastReportAt = now
                            onProgress?.invoke(ImportProgress(processed, added, packs, name))
                        }
                    }
                }
                val newMembers = store.addToPack(name, importedIds)
                if (newMembers > 0) packs++
                added += newMembers
                duplicates += importedIds.size - newMembers
                importedIds
            }
            if (ids.isNotEmpty()) {
                lastReportAt = SystemClock.uptimeMillis()
                onProgress?.invoke(ImportProgress(processed, added, packs, name))
            }
        }
        return FolderImportResult(
            added = added,
            packs = packs,
            skipped = skipped,
            duplicates = duplicates,
            updatedTerms = updatedTerms,
            tagPacksRead = tagPacksRead,
            tagPacksMatched = tagPacksMatched,
            alreadyTagged = alreadyTagged,
        )
    }

    private fun readTagsJson(tree: Uri, entries: List<Entry>): ParsedTagsJson {
        val tagEntry = entries.firstOrNull { !it.isFolder && it.name.equals("tags.json", ignoreCase = true) }
            ?: return ParsedTagsJson()
        return runCatching {
            val tagUri = DocumentsContract.buildDocumentUriUsingTree(tree, tagEntry.id)
            val bytes = resolver.openInputStream(tagUri)?.use { input ->
                readLimitedStreamBytes(input, MAX_TAGS_JSON_BYTES)
            } ?: return ParsedTagsJson()
            parseTagsJsonDocument(bytes)
        }.getOrElse { ParsedTagsJson() }
    }

    private fun list(tree: Uri, parent: String): List<Entry> {
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parent)
        val columns = arrayOf(Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE)
        val cursor = resolver.query(children, columns, null, null, null)
            ?: throw StickerImportException("Không đọc được danh sách tệp.")
        return cursor.use {
            buildList {
                while (it.moveToNext()) {
                    val id = it.getString(0) ?: continue
                    val name = it.getString(1) ?: continue
                    add(Entry(id, name, it.getString(2).orEmpty()))
                }
            }
        }.sortedWith(compareBy({ it.name.lowercase(Locale.ROOT) }, { it.name }))
    }

    private companion object {
        const val PROGRESS_INTERVAL_MS = 180L
    }
}
