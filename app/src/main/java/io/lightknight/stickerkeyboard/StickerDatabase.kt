package io.lightknight.stickerkeyboard

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

internal class StickerDatabase(context: Context, name: String = "sticker-library.db") :
    SQLiteOpenHelper(context, name, null, 4) {

    override fun onConfigure(db: SQLiteDatabase) {
        db.setForeignKeyConstraintsEnabled(true)
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE stickers (id TEXT PRIMARY KEY, name TEXT NOT NULL, terms TEXT NOT NULL, " +
                "added INTEGER NOT NULL, mime TEXT NOT NULL)"
        )
        createPacks(db)
        createStickerState(db)
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) {
            db.execSQL("ALTER TABLE gifs RENAME TO stickers")
            db.execSQL("ALTER TABLE stickers ADD COLUMN mime TEXT NOT NULL DEFAULT 'image/gif'")
            createPacks(db)
        }
        if (oldVersion < 3) {
            createStickerState(db)
        }
        if (oldVersion < 4) {
            val hasUseCount = db.rawQuery("PRAGMA table_info(sticker_state)", null).use { cursor ->
                val nameCol = cursor.getColumnIndex("name")
                var found = false
                while (cursor.moveToNext()) {
                    if (nameCol >= 0 && cursor.getString(nameCol) == "use_count") {
                        found = true
                        break
                    }
                }
                found
            }
            if (!hasUseCount) {
                db.execSQL("ALTER TABLE sticker_state ADD COLUMN use_count INTEGER NOT NULL DEFAULT 0")
            }
            db.execSQL("CREATE INDEX IF NOT EXISTS pack_items_by_pack_pos ON pack_items(pack_id, position)")
        }
    }

    private fun createPacks(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE packs (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
        db.execSQL(
            "CREATE TABLE pack_items (pack_id TEXT NOT NULL REFERENCES packs(id) ON DELETE CASCADE, " +
                "sticker_id TEXT NOT NULL REFERENCES stickers(id) ON DELETE CASCADE, " +
                "position INTEGER NOT NULL, PRIMARY KEY(pack_id, sticker_id))"
        )
        db.execSQL("CREATE INDEX pack_items_by_sticker ON pack_items(sticker_id)")
        db.execSQL("CREATE INDEX pack_items_by_pack_pos ON pack_items(pack_id, position)")
    }

    private fun createStickerState(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS sticker_state (" +
                "sticker_id TEXT PRIMARY KEY, " +
                "favorite INTEGER NOT NULL DEFAULT 0, " +
                "last_used INTEGER NOT NULL DEFAULT 0, " +
                "use_count INTEGER NOT NULL DEFAULT 0)"
        )
    }
}
