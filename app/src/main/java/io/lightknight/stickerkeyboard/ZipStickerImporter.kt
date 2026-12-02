package io.lightknight.stickerkeyboard

import android.content.ContentResolver
import android.net.Uri
import android.os.SystemClock
import android.provider.OpenableColumns
import java.io.BufferedInputStream
import java.io.FilterInputStream
import java.io.IOException
import java.io.InputStream
import java.util.Locale
import java.util.zip.ZipException
import java.util.zip.ZipInputStream

internal class ZipStickerImporter(
    private val resolver: ContentResolver,
    private val store: StickerStore,
) {
    private data class FolderBucket(
        val packName: String,
        val members: MutableList<Pair<String, String>> = mutableListOf(),
    )

    fun importZip(uri: Uri, onProgress: ((ImportProgress) -> Unit)? = null): FolderImportResult {
        if (uri.scheme != "content") throw StickerImportException("Hãy chọn một tệp ZIP sticker.")
        val fallbackName = resolveFallbackPackName(uri)
        val rawStream = resolver.openInputStream(uri)
            ?: throw StickerImportException("Không đọc được tệp ZIP đã chọn.")

        val buckets = linkedMapOf<String, FolderBucket>()
        val tagsByFolder = hashMapOf<String, MutableMap<String, List<String>>>()
        val replaceModeByFolder = hashSetOf<String>()
        var entryCount = 0
        var totalUncompressedBytes = 0L
        var processed = 0
        var skipped = 0
        var updatedTerms = 0
        var lastReportAt = 0L

        rawStream.use { source ->
            val buffered = BufferedInputStream(source, 64 * 1024)
            if (!hasZipSignature(buffered)) {
                throw StickerImportException("Tệp đã chọn không phải tệp ZIP hợp lệ.")
            }
            try {
                ZipInputStream(buffered).use { zis ->
                    var hasMore = true
                    while (hasMore) {
                        store.runInTransaction {
                            var inBatch = 0
                            while (inBatch < TX_BATCH_SIZE) {
                                val entry = zis.nextEntry
                                if (entry == null) {
                                    hasMore = false
                                    break
                                }
                                entryCount++
                                if (entryCount > MAX_ZIP_ENTRIES) {
                                    throw StickerImportException("Tệp ZIP có quá nhiều mục (tối đa $MAX_ZIP_ENTRIES).")
                                }
                                val cleanPath = sanitizeZipPath(entry.name)
                                if (entry.isDirectory || cleanPath == null) {
                                    zis.closeEntry()
                                    continue
                                }
                                val parentKey = cleanPath.substringBeforeLast('/', "")
                                val fileName = cleanPath.substringAfterLast('/')
                                val packName = if (parentKey.isEmpty()) fallbackName
                                    else parentKey.substringAfterLast('/')

                                if (fileName.equals("tags.json", ignoreCase = true)) {
                                    val bytes = readLimitedStreamBytes(zis, MAX_TAGS_JSON_BYTES)
                                    if (bytes != null) {
                                        totalUncompressedBytes += bytes.size
                                        checkTotalLimit(totalUncompressedBytes)
                                        val parsed = parseTagsJsonDocument(bytes)
                                        if (parsed.replaceExisting) replaceModeByFolder.add(parentKey)
                                        if (parsed.tags.isNotEmpty()) {
                                            tagsByFolder.getOrPut(parentKey) { hashMapOf() }.putAll(parsed.tags)
                                        }
                                    }
                                    zis.closeEntry()
                                    inBatch++
                                    continue
                                }

                                if (!isStickerFileName(fileName)) {
                                    zis.closeEntry()
                                    continue
                                }

                                val entryStream = BoundedNonClosingStream(zis, MAX_ZIP_TOTAL_BYTES - totalUncompressedBytes)
                                try {
                                    val tagMap = tagsByFolder[parentKey].orEmpty()
                                    val initialTerms = resolveFolderInitialTerms(fileName, tagMap)
                                    val (id, backfilled) = store.importStreamWithOutcome(entryStream, fileName, initialTerms)
                                    if (backfilled) updatedTerms++
                                    buckets.getOrPut(parentKey) { FolderBucket(packName) }
                                        .members.add(fileName to id)
                                } catch (limit: ZipTotalLimitException) {
                                    throw limit.causeFailure
                                } catch (_: IOException) {
                                    skipped++
                                } catch (_: SecurityException) {
                                    skipped++
                                } catch (_: IllegalArgumentException) {
                                    skipped++
                                } finally {
                                    totalUncompressedBytes += entryStream.bytesRead
                                    zis.closeEntry()
                                }
                                checkTotalLimit(totalUncompressedBytes)
                                processed++
                                inBatch++
                                val now = SystemClock.uptimeMillis()
                                if (now - lastReportAt >= PROGRESS_INTERVAL_MS) {
                                    lastReportAt = now
                                    onProgress?.invoke(ImportProgress(processed, 0, buckets.size, packName))
                                }
                            }
                        }
                    }
                }
            } catch (zipError: ZipException) {
                throw StickerImportException("Tệp ZIP bị hỏng hoặc không đọc được.").apply { initCause(zipError) }
            }
        }

        var added = 0
        var packs = 0
        var duplicates = 0
        var tagPacksRead = 0
        var tagPacksMatched = 0
        var alreadyTagged = 0
        store.runInTransaction {
            for ((folderKey, bucket) in buckets) {
                val sorted = bucket.members.sortedWith(
                    compareBy({ it.first.lowercase(Locale.ROOT) }, { it.first })
                )
                val tagMap = tagsByFolder[folderKey]
                val replaceExisting = folderKey in replaceModeByFolder
                if (!tagMap.isNullOrEmpty()) {
                    for ((fileName, id) in sorted) {
                        if (store.backfillTermsIfEmpty(id, resolveFolderInitialTerms(fileName, tagMap), replaceExisting)) {
                            updatedTerms++
                        }
                    }
                }
                val newMembers = store.addToPack(bucket.packName, sorted.map { it.second })
                if (newMembers > 0) packs++
                added += newMembers
                duplicates += sorted.size - newMembers
            }
            for ((folderKey, tagMap) in tagsByFolder) {
                if (folderKey !in buckets && tagMap.isNotEmpty()) {
                    tagPacksRead++
                    val packName = if (folderKey.isEmpty()) fallbackName else folderKey.substringAfterLast('/')
                    val outcome = store.backfillPackTermsByName(
                        packName = packName,
                        tagMap = tagMap,
                        replaceExisting = folderKey in replaceModeByFolder,
                    )
                    if (outcome.packMatched) tagPacksMatched++
                    updatedTerms += outcome.updated
                    alreadyTagged += outcome.alreadyTagged
                }
            }
        }
        onProgress?.invoke(ImportProgress(processed, added, packs, ""))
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

    private fun resolveFallbackPackName(uri: Uri): String {
        val rawName = runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { if (it.moveToFirst()) it.getString(0) else null }
        }.getOrNull().orEmpty()
        return rawName.removeSuffix(".zip").removeSuffix(".ZIP").trim().take(80).ifEmpty { "Bộ sticker" }
    }

    private fun hasZipSignature(stream: BufferedInputStream): Boolean {
        stream.mark(4)
        val header = ByteArray(4)
        val count = stream.read(header)
        stream.reset()
        return count == 4 && header[0] == 0x50.toByte() && header[1] == 0x4B.toByte() &&
            ((header[2] == 0x03.toByte() && header[3] == 0x04.toByte()) ||
                (header[2] == 0x05.toByte() && header[3] == 0x06.toByte()))
    }

    private fun sanitizeZipPath(rawName: String): String? {
        val normalized = rawName.replace('\\', '/').trimStart('/')
        if (normalized.isEmpty()) return null
        val segments = normalized.split('/')
        for (segment in segments) {
            if (segment.isEmpty() || segment == "." || segment == ".." ||
                segment.startsWith(".") || segment.equals("__MACOSX", ignoreCase = true)
            ) {
                return null
            }
        }
        return normalized
    }

    private fun checkTotalLimit(total: Long) {
        if (total > MAX_ZIP_TOTAL_BYTES) {
            throw StickerImportException("Tệp ZIP giải nén vượt quá giới hạn 1 GiB.")
        }
    }

    private class ZipTotalLimitException(val causeFailure: StickerImportException) : IOException(causeFailure.message)

    private class BoundedNonClosingStream(
        input: InputStream,
        private val remainingBudget: Long,
    ) : FilterInputStream(input) {
        var bytesRead = 0L
            private set

        override fun read(): Int {
            val value = super.read()
            if (value >= 0) record(1)
            return value
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            val count = super.read(b, off, len)
            if (count > 0) record(count.toLong())
            return count
        }

        private fun record(delta: Long) {
            bytesRead += delta
            if (bytesRead > remainingBudget) {
                throw ZipTotalLimitException(StickerImportException("Tệp ZIP giải nén vượt quá giới hạn 1 GiB."))
            }
        }

        override fun close() {
            // Keep underlying ZipInputStream open for subsequent entries.
        }
    }

    private companion object {
        const val MAX_ZIP_ENTRIES = 20_000
        const val MAX_ZIP_TOTAL_BYTES = 1024L * 1024 * 1024
        const val TX_BATCH_SIZE = 100
        const val PROGRESS_INTERVAL_MS = 180L
    }
}
