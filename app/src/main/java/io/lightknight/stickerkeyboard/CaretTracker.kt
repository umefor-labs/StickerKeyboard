package io.lightknight.stickerkeyboard

internal class CaretTracker {
    private data class Update(val end: Int, val composingLength: Int, val at: Long) {
        fun matches(position: Int, composingStart: Int, composingEnd: Int): Boolean =
            end == position && (composingEnd < 0 ||
                (composingEnd == end && composingStart == end - composingLength))
    }

    private var start = -1
    private var end = -1
    private val pending = ArrayDeque<Update>()
    val hasSelection: Boolean get() = start >= 0 && start != end

    fun reset(start: Int = -1, end: Int = -1) {
        this.start = start
        this.end = end
        pending.clear()
    }

    fun edited(delta: Int, composingLength: Int, now: Long) {
        if (end < 0) return
        end = ((if (hasSelection) minOf(start, end) else end) + delta).coerceAtLeast(0)
        start = end
        pending.addLast(Update(end, composingLength, now))
        if (pending.size > 24) pending.removeFirst()
    }

    fun tracksChange(
        newStart: Int,
        newEnd: Int,
        composingStart: Int,
        composingEnd: Int,
        composingLength: Int,
        now: Long,
    ): Boolean {
        while (pending.firstOrNull()?.let { now - it.at > 500 } == true) pending.removeFirst()
        if (newStart == newEnd && newEnd >= 0) {
            // Android can report an intermediate selection after a newer key has already been pressed.
            val expected = pending.indexOfFirst { it.matches(newEnd, composingStart, composingEnd) }
            if (expected >= 0) {
                repeat(expected + 1) { pending.removeFirst() }
                return true
            }
            val matchesCaret = (end < 0 || end == newEnd) &&
                (composingLength == 0 || composingEnd < 0 ||
                    composingEnd == newEnd && composingStart == newEnd - composingLength)
            if (matchesCaret) {
                start = newStart
                end = newEnd
                return true
            }
        }
        reset(newStart, newEnd)
        return false
    }
}
