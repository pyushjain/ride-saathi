package com.ridesaathi.app.data.voice

import org.json.JSONObject
import java.net.URI
import java.time.Instant
import java.util.UUID

/** Credentials stay in memory. Only Daily HTTPS room URLs may receive a meeting token. */
internal class VoiceCredentials(json: JSONObject) {
    val id = UUID.fromString(json.getString("id")).toString()
    private val transport = json.getJSONObject("transport")
    val url = transport.getString("room_url")
    val token = transport.getString("token")
    init {
        val uri = URI(url)
        require(transport.getString("type") == "daily" && uri.scheme == "https" &&
            uri.host?.endsWith(".daily.co") == true && uri.rawUserInfo == null &&
            uri.rawQuery == null && uri.rawFragment == null && uri.port == -1)
        require(token.isNotBlank() && Instant.parse(transport.getString("expires_at")).isAfter(Instant.now()))
    }
}

internal data class VoicePlace(val ref: String, val name: String, val address: String, val credits: List<String>) {
    companion object {
        fun parse(value: JSONObject) = VoicePlace(value.getString("ref"), value.getString("name"),
            value.getString("formatted_address"), value.optJSONArray("attributions")?.let { rows ->
                (0 until rows.length()).map { rows.getJSONObject(it).getString("text") }
            } ?: emptyList())
    }
}

/** The action revision is always taken from a fresh, authenticated conversation snapshot. */
internal data class VoiceConversation(
    val revision: Long, val generation: Long, val phase: String, val processing: Boolean,
    val candidates: List<VoicePlace>, val selected: VoicePlace?, val handoff: JSONObject?
) {
    companion object {
        fun parse(value: JSONObject) = VoiceConversation(value.getLong("revision"), value.getLong("generation"),
            value.getString("phase"), value.getBoolean("processing"), value.getJSONArray("candidates").let { rows ->
                (0 until rows.length()).map { VoicePlace.parse(rows.getJSONObject(it)) }
            }, value.optJSONObject("selected")?.let(VoicePlace::parse), value.optJSONObject("active_handoff"))
    }
}

internal fun validUberHandoff(value: JSONObject, now: Instant = Instant.now()): Boolean = runCatching {
    val app = URI(value.getString("app_url"))
    val web = URI(value.getString("web_url"))
    value.getString("provider") == "uber" && Instant.parse(value.getString("expires_at")).isAfter(now) &&
        app.scheme == "uber" && app.host == "riderequest" && app.rawUserInfo == null &&
        web.scheme == "https" && web.host == "m.uber.com" && web.rawUserInfo == null && web.port == -1
}.getOrDefault(false)

/** Bounded reassembly; transcript, conversation and playback use independent revision clocks. */
internal class VoiceEvents(private val sessionId: String) {
    private data class Pending(val count: Int, val time: Long, val parts: MutableMap<Int, String> = mutableMapOf())
    private val chunks = linkedMapOf<String, Pending>()
    private var transcriptSequence = 0L
    private var transcriptRevision = 0L
    private var transcriptFinal = false
    private var playbackSequence = 0L
    private var playbackRevision = 0L
    var generation = 0L
        private set

    fun restoreTranscript(sequence: Long) {
        if (sequence >= transcriptSequence) {
            transcriptSequence = sequence; transcriptFinal = true
        }
    }

    fun advance(value: Long) { if (value > generation) { generation = value; chunks.clear() } }

    fun accept(raw: String): JSONObject? = runCatching {
        if (raw.length > 16_384) return null
        val event = JSONObject(raw)
        if (event.optInt("version") != 1 || event.optString("session_id") != sessionId) return null
        val type = event.getString("type")
        if (type.startsWith("agent.") || type == "location.required" || type.startsWith("assistant.")) {
            val next = event.getLong("generation")
            if (next < generation) return null
            advance(next)
        }
        if (type.startsWith("assistant.")) {
            if (type !in setOf("assistant.started", "assistant.completed", "assistant.interrupted", "assistant.failed")) return null
            val sequence = event.getLong("sequence")
            val revision = event.getLong("revision")
            if (sequence < playbackSequence || (sequence == playbackSequence && revision <= playbackRevision)) return null
            playbackSequence = sequence; playbackRevision = revision
        }
        if (type.startsWith("transcript.") || type == "turn.started" || type == "turn.failed") {
            val sequence = event.getLong("sequence")
            val revision = event.getLong("revision")
            if (sequence < transcriptSequence) return null
            if (sequence > transcriptSequence) {
                transcriptSequence = sequence; transcriptRevision = 0; transcriptFinal = false
            }
            if ((type.startsWith("transcript.") || type == "turn.started") &&
                (transcriptFinal || revision <= transcriptRevision)) return null
            if (type == "turn.started") transcriptRevision = revision
            if (event.has("chunk_count")) {
                val count = event.getInt("chunk_count"); val index = event.getInt("chunk_index")
                val text = event.getString("text")
                if (count !in 1..64 || index !in 0 until count || text.length > 4000) return null
                val key = "${event.getString("turn_id")}:$type:$revision"
                val now = System.currentTimeMillis()
                chunks.entries.removeAll { now - it.value.time > 10_000 }
                if (chunks.size >= 16 && key !in chunks) chunks.remove(chunks.keys.first())
                val pending = chunks.getOrPut(key) { Pending(count, now) }
                if (pending.count != count) return null
                pending.parts[index] = text
                if (pending.parts.size != count) return null
                event.put("text", (0 until count).joinToString("") { pending.parts.getValue(it) })
                chunks.remove(key)
            }
            if (type.startsWith("transcript.")) {
                transcriptRevision = revision; transcriptFinal = type == "transcript.final"
            }
            if (type == "turn.failed") transcriptFinal = true
        }
        event
    }.getOrNull()
}
