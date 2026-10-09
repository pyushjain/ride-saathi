package com.ridesaathi.app.feature.home

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.core.location.PickupLocationLookup
import com.ridesaathi.app.core.speech.DailyVoiceTransport
import com.ridesaathi.app.data.api.ApiFailure
import com.ridesaathi.app.data.voice.*
import com.ridesaathi.app.navigation.AppScreen
import org.json.JSONObject
import java.time.Instant
import java.util.UUID
import java.util.concurrent.Executors

/** Main-thread session owner. Epoch checks fence every HTTP, GPS and Daily callback. */
internal class VoiceSessionController(private val app: AppSession, val state: VoiceUiState) {
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val pollWorker = Executors.newSingleThreadExecutor()
    private var preparedLocation: android.location.Location? = null
    private var preparingLocation = false
    private var locationPrepared: ((Boolean) -> Unit)? = null
    private val cleanup = Executors.newSingleThreadExecutor()
    private val gps = PickupLocationLookup(app.activity)
    @Volatile private var epoch = 0L
    private var id: String? = null
    private var transport: DailyVoiceTransport? = null
    private var events: VoiceEvents? = null
    private var poll: Runnable? = null
    private val refresh = VoiceRefreshGate()
    private val handoffLaunch = VoiceHandoffLaunch()
    private var failures = 0
    private var cursor = 0L
    private var latestResponseRevision = 0L
    private var latestUserSequence = 0L
    private var liveUserSequence = 0L
    private var assistantSequence = 0L
    private var invalidated = false
    private var refreshGeneration = -1L
    private var resumeStart = false
    private var startupBegan = 0L
    private var activeReported = false
    val active get() = state.sessionActive

    fun toggle() { if (active) end() else request() }
    fun request() {
        if (active || app.isDestroyed) return
        app.permissions.requestPickup { locationGranted ->
            if (app.isDestroyed) return@requestPickup
            if (!locationGranted) { app.message = app.word("locationDenied"); return@requestPickup }
            app.permissions.requestMicrophone { granted ->
                if (!granted) app.message = app.word("micDenied")
                else if (!app.isDestroyed) {
                    resumeStart = true
                    main.post { onResume() }
                }
            }
        }
    }
    fun onResume() {
        if (resumeStart && app.foreground && !app.isDestroyed) { resumeStart = false; start(); return }
        if (!active && app.screen == AppScreen.Home && app.permissions.hasLocation() && !preparingLocation) {
            preparingLocation = true
            try {
                gps.lookup({ fix ->
                    preparingLocation = false; preparedLocation = fix
                    val waiting = locationPrepared; locationPrepared = null; waiting?.invoke(true)
                }, {
                    preparingLocation = false
                    val waiting = locationPrepared; locationPrepared = null; waiting?.invoke(false)
                }, maxUpdateAgeMillis = 30_000)
            } catch (_: Exception) { preparingLocation = false }
        }
    }
    private fun current(value: Long) = value == epoch && active && !app.isDestroyed
    private fun start() {
        if (active || !app.foreground) return
        app.shared.cancelSharedLocation()
        app.destination.cancelDestinationSearch()
        app.ride.cancelLocation()
        app.speechOutput.stop()
        app.screen = AppScreen.Home
        epoch++
        val own = epoch
        startupBegan = SystemClock.elapsedRealtime(); activeReported = false
        state.sessionActive = true; state.connecting = true; state.statusKey = "voiceLocating"
        state.assistantText = ""; state.speechTranscript = ""; state.conversation = null; state.displayedConversation = null
        state.transcriptIsFinal = false; app.message = ""
        cursor = 0; latestResponseRevision = 0; latestUserSequence = 0; liveUserSequence = 0; assistantSequence = 0
        failures = 0; invalidated = false; refreshGeneration = -1; state.lastActionRevision = -1
        location(own, maxUpdateAgeMillis = 30_000) { fix ->
            startupTiming("location_ready")
            create(own, JSONObject().put("location", fix))
        }
    }
    private fun startupTiming(stage: String) {
        android.util.Log.i("RideVoice", "startup stage=$stage elapsed_ms=${SystemClock.elapsedRealtime() - startupBegan}")
    }
    private fun location(own: Long, maxUpdateAgeMillis: Long = 0, done: (JSONObject) -> Unit) {
        state.locationBusy = true
        val cached = preparedLocation
        if (maxUpdateAgeMillis > 0 && cached != null &&
            reusableVoiceLocation(cached.hasAccuracy(), cached.accuracy,
                (SystemClock.elapsedRealtimeNanos() - cached.elapsedRealtimeNanos) / 1_000_000,
                cached.latitude, cached.longitude)) {
            state.locationBusy = false
            startupTiming("location_reused")
            done(locationJson(cached))
            return
        }
        if (maxUpdateAgeMillis > 0 && preparingLocation) {
            // Continue the lookup already in flight; tapping the mic must not restart GPS.
            locationPrepared = { success ->
                if (current(own)) {
                    if (success) location(own, maxUpdateAgeMillis, done)
                    else { state.locationBusy = false; locationFailed() }
                }
            }
            return
        }
        preparingLocation = false
        try {
            gps.lookup({ fix ->
                if (!current(own)) return@lookup
                state.locationBusy = false
                val age = (SystemClock.elapsedRealtimeNanos() - fix.elapsedRealtimeNanos) / 1_000_000
                if (!fix.hasAccuracy() || !fix.accuracy.isFinite() || fix.accuracy !in 0f..200f || age !in 0..120_000 ||
                    !fix.latitude.isFinite() || !fix.longitude.isFinite() || fix.latitude !in -90.0..90.0 || fix.longitude !in -180.0..180.0) {
                    if (maxUpdateAgeMillis > 0) location(own, done = done) else locationFailed()
                    return@lookup
                }
                done(JSONObject().put("latitude", fix.latitude).put("longitude", fix.longitude)
                    .put("accuracy_m", fix.accuracy.toDouble()).put("captured_at", Instant.ofEpochMilli(fix.time).toString()))
            }, { if (current(own)) {
                state.locationBusy = false
                locationFailed()
            } }, maxUpdateAgeMillis = maxUpdateAgeMillis)
        } catch (_: SecurityException) {
            state.locationBusy = false
            locationFailed()
        } catch (_: IllegalStateException) {
            state.locationBusy = false
            locationFailed()
        }
    }
    private fun locationJson(fix: android.location.Location) = JSONObject()
        .put("latitude", fix.latitude).put("longitude", fix.longitude)
        .put("accuracy_m", fix.accuracy.toDouble()).put("captured_at", Instant.ofEpochMilli(fix.time).toString())

    private fun locationFailed() {
        if (id == null) end()
        app.message = app.word("voiceLocationFailed")
    }
    private fun create(own: Long, body: JSONObject) {
        state.statusKey = "voiceConnecting"
        val key = UUID.randomUUID().toString()
        worker.execute {
            var knownId: String? = null
            val result = runCatching {
                var response: JSONObject? = null
                // Ambiguous admission must reuse the exact location and idempotency key.
                for (attempt in 0..3) {
                    if (own != epoch) throw java.util.concurrent.CancellationException()
                    try {
                        response = app.account.api.request("POST", "/v1/voice/sessions", body, key)
                        knownId = response.getString("id")
                        break
                    } catch (error: Exception) {
                        if (error is ApiFailure && error.code != "VOICE_SESSION_ALREADY_ACTIVE") knownId = error.sessionId ?: knownId
                        if (attempt == 3 || (error is ApiFailure && error.status in 400..499 && error.status != 429)) throw error
                        Thread.sleep(2_000)
                    }
                }
                VoiceCredentials(requireNotNull(response))
            }
            main.post {
                if (!current(own)) { knownId?.let(::endRemote); return@post }
                result.onSuccess { credentials ->
                    startupTiming("credentials_ready")
                    id = credentials.id; events = VoiceEvents(credentials.id)
                    try {
                        transport = DailyVoiceTransport(app.activity, { raw -> if (current(own)) event(raw) }, {
                            if (current(own)) {
                                startupTiming("daily_joined")
                                state.connecting = false; state.listening = true; state.bargeInAvailable = true
                                state.statusKey = "voiceWaiting"; android.util.Log.i("RideVoice", "session_joined id=${credentials.id}"); schedulePoll(own, 0)
                            }
                        }, { if (current(own)) fail("voiceDisconnected") }).also { it.join(credentials) }
                        // The backend and Daily both have deadlines; this bounds a stuck local join too.
                        main.postDelayed({ if (current(own) && state.connecting) fail("voiceUnavailable") }, 30_000)
                    } catch (_: Exception) { fail("voiceUnavailable") }
                }.onFailure {
                    knownId?.let(::endRemote)
                    fail(if (it is ApiFailure && it.code == "VOICE_SESSION_ALREADY_ACTIVE") "voiceAlreadyActive" else "voiceUnavailable")
                }
            }
        }
    }
    private fun event(raw: String) {
        val message = events?.accept(raw) ?: return
        val type = message.optString("type")
        if ((type.startsWith("transcript.") || type == "turn.started" || type == "turn.failed") &&
            message.optLong("sequence") < liveUserSequence) return
        when (type) {
            "turn.started" -> {
                liveUserSequence = message.getLong("sequence")
                state.speechTranscript = ""; state.transcriptIsFinal = false
                invalidate(); state.speaking = false; state.statusKey = "listening"
            }
            "transcript.partial", "transcript.final" -> {
                liveUserSequence = message.getLong("sequence")
                state.speechTranscript = message.optString("text")
                state.transcriptIsFinal = message.getString("type") == "transcript.final"
                if (state.transcriptIsFinal) { invalidate(); state.statusKey = "voiceThinking" }
            }
            "turn.failed" -> { invalidated = false; state.speechTranscript = ""; state.transcriptIsFinal = true; app.message = app.word("speechFailed"); schedulePoll(epoch, 0) }
            "agent.processing" -> { invalidate(); state.statusKey = "voiceThinking" }
            "agent.superseded" -> { invalidate(); state.statusKey = if (state.transcriptIsFinal) "voiceThinking" else "listening" }
            "agent.response", "location.required", "agent.error" -> schedulePoll(epoch, 0)
            "assistant.started" -> { assistantSequence = message.getLong("sequence"); state.speaking = true; state.statusKey = "voiceSpeaking" }
            "assistant.completed", "assistant.interrupted", "assistant.failed" -> {
                state.speaking = false; state.statusKey = "listening"
                if (message.optString("type") == "assistant.failed") app.message = app.word("voiceTextOnly")
            }
        }
    }
    private fun invalidate() { invalidated = true; state.processing = true; state.conversation = null; state.assistantText = "" }
    // Three reads per cycle stay below the API user rate limit, leaving room for actions.
    private fun schedulePoll(own: Long, delay: Long = 2500) {
        if (delay == 0L && refresh.requestWhileBusy()) return
        poll?.let(main::removeCallbacks)
        poll = Runnable { if (current(own)) sync(own) }.also { main.postDelayed(it, delay) }
    }
    private fun sync(own: Long) {
        val session = id ?: return
        if (!refresh.begin()) return
        val startCursor = cursor
        val startSequence = latestUserSequence
        pollWorker.execute {
            val result = runCatching {
                var pageCount = 0
                var after = startCursor
                do {
                    val page = app.account.api.request("GET", "/v1/voice/sessions/$session/conversation?after_revision=$after&limit=100")
                    pageCount++
                    // Render committed results without waiting for transcript recovery.
                    main.post { if (current(own)) applyConversation(page) }
                    after = if (page.isNull("next_after_revision")) -1 else page.getLong("next_after_revision")
                } while (after >= 0 && pageCount < 10)
                val status = app.account.api.request("GET", "/v1/voice/sessions/$session").getString("status")
                if (status in setOf("ENDED", "FAILED", "EXPIRED", "STOPPING")) throw ApiFailure(410, "VOICE_SESSION_CLOSED")
                val turns = app.account.api.request("GET", "/v1/voice/sessions/$session/turns?after_sequence=$startSequence&limit=100")
                Pair(status, turns)
            }
            main.post {
                if (!current(own)) return@post
                val refreshPending = refresh.finish()
                result.onSuccess { (status, turns) ->
                    failures = 0
                    if (status == "ACTIVE" && !activeReported) {
                        activeReported = true; startupTiming("active_observed")
                    }
                    val rows = turns.getJSONArray("turns")
                    for (i in 0 until rows.length()) {
                        val row = rows.getJSONObject(i)
                        if (row.getString("speaker") == "ASSISTANT") {
                            if (row.optLong("sequence") >= assistantSequence && row.optLong("generation") >= (events?.generation ?: 0) &&
                                row.getString("state") in setOf("FINALIZED", "FAILED", "CANCELLED")) state.speaking = false
                            continue
                        }
                        val sequence = row.getLong("sequence")
                        if (row.getString("state") in setOf("FINALIZED", "FAILED", "CANCELLED")) {
                            latestUserSequence = maxOf(latestUserSequence, sequence)
                            if (sequence >= liveUserSequence) {
                                events?.restoreTranscript(sequence)
                                liveUserSequence = sequence; state.speechTranscript = row.optString("transcript", "").takeUnless { it == "null" } ?: ""
                                state.transcriptIsFinal = true
                            }
                        }
                    }
                    if (!state.speaking) state.statusKey = if (status != "ACTIVE") "voiceWaiting" else if (state.processing) "voiceThinking" else "listening"
                    schedulePoll(own, if (refreshPending) 0 else 2500)
                }.onFailure { error ->
                    if (error is ApiFailure && error.status in setOf(401, 403, 404, 410)) fail("voiceDisconnected")
                    else if (++failures >= 4) fail("voiceDisconnected")
                    else { state.conversation = null; schedulePoll(own, failures * 2_000L) }
                }
            }
        }
    }
    private fun applyConversation(json: JSONObject) {
        val snapshot = VoiceConversation.parse(json)
        if (snapshot.generation < (events?.generation ?: 0) || snapshot.revision < (state.conversation?.revision ?: 0)) return
        events?.advance(snapshot.generation)
        val responses = json.getJSONArray("responses")
        for (i in 0 until responses.length()) {
            val response = responses.getJSONObject(i)
            cursor = maxOf(cursor, response.getLong("revision"))
            if (response.getLong("revision") > latestResponseRevision) {
                latestResponseRevision = response.getLong("revision")
                state.assistantText = response.getString("text")
            }
        }
        // A speech-start event can precede its DB transaction. Keep actions fenced until processing
        // is observed or a new response is committed, rather than resurrecting the previous handoff.
        if (invalidated && !snapshot.processing && snapshot.revision <= state.lastActionRevision) return
        invalidated = false
        state.lastActionRevision = snapshot.revision
        state.conversation = snapshot; state.processing = snapshot.processing
        if (!snapshot.processing) {
            state.displayedConversation = snapshot
            app.screen = if (state.stage == VoiceBookingStage.Booking) AppScreen.Home else AppScreen.VoiceBooking
        }
        if (snapshot.phase == "WAITING_FOR_LOCATION" && !snapshot.processing && refreshGeneration != snapshot.generation) {
            refreshGeneration = snapshot.generation; refreshLocation()
        }
        // HANDOFF_READY is committed only after destination confirmation (and fresh pickup).
        // Reuse the authenticated recheck and app/web fallback, without a second confirmation.
        if (app.foreground && !state.actionBusy && handoffLaunch.claim(snapshot)) openUber()
    }
    fun action(action: String, ref: String? = null) {
        val session = id ?: return
        val conversation = state.conversation ?: return
        if (state.actionBusy || conversation.processing || invalidated) return
        val body = JSONObject().put("action", action).put("expected_revision", conversation.revision)
        ref?.let { body.put("place_ref", it) }
        val key = UUID.randomUUID().toString()
        val own = epoch
        state.actionBusy = true; invalidate()
        worker.execute {
            val result = runCatching { app.account.api.request("POST", "/v1/voice/sessions/$session/actions", body, key) }
            main.post {
                if (!current(own)) return@post
                state.actionBusy = false
                result.onSuccess { events?.advance(it.getLong("generation")); invalidated = false }
                    .onFailure { invalidated = false; app.message = app.word("voiceActionFailed") }
                schedulePoll(own, 0)
            }
        }
    }
    fun refreshLocation() {
        val session = id ?: return
        if (state.locationBusy) return
        val own = epoch
        location(own) { fix ->
            worker.execute {
                val result = runCatching { app.account.api.request("PUT", "/v1/voice/sessions/$session/location", JSONObject().put("location", fix)) }
                main.post {
                    if (!current(own)) return@post
                    result.onFailure { app.message = app.word("voiceLocationFailed") }
                    schedulePoll(own, 0)
                }
            }
        }
    }
    fun openUber() {
        val session = id ?: return
        val expected = state.conversation?.handoff?.optString("id") ?: return
        if (state.actionBusy || state.processing || invalidated) return
        val own = epoch
        state.actionBusy = true
        worker.execute {
            val result = runCatching { app.account.api.request("GET", "/v1/voice/sessions/$session/conversation?after_revision=$cursor") }
            main.post {
                if (!current(own)) return@post
                state.actionBusy = false
                result.onSuccess { json ->
                    val latest = VoiceConversation.parse(json)
                    val handoff = latest.handoff
                    if (invalidated || latest.processing || latest.phase != "HANDOFF_READY" ||
                        latest.generation < (events?.generation ?: 0) || handoff == null ||
                        handoff.optString("id") != expected || !validUberHandoff(handoff)) {
                        state.conversation = null; app.message = app.word("voiceHandoffExpired"); schedulePoll(own, 0); return@onSuccess
                    }
                    end()
                    try {
                        app.activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(handoff.getString("app_url"))).setPackage("com.ubercab"))
                    } catch (_: ActivityNotFoundException) {
                        try { app.activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(handoff.getString("web_url")))) }
                        catch (_: ActivityNotFoundException) { app.message = app.word("storeUnavailable") }
                    }
                }.onFailure { app.message = app.word("voiceActionFailed") }
            }
        }
    }
    private fun fail(key: String) { end(); app.message = app.word(key) }
    private fun endRemote(session: String) {
        if (cleanup.isShutdown) return
        cleanup.execute {
            repeat(3) { attempt ->
                try { app.account.api.request("POST", "/v1/voice/sessions/$session/end", JSONObject()); return@execute }
                catch (_: Exception) { if (attempt < 2) Thread.sleep(1000) }
            }
        }
    }
    fun end() {
        epoch++; resumeStart = false
        poll?.let(main::removeCallbacks); poll = null; refresh.reset(); handoffLaunch.reset()
        gps.cancel(); preparingLocation = false; locationPrepared = null; transport?.close(); transport = null
        id?.let { android.util.Log.i("RideVoice", "session_closed id=$it"); endRemote(it) }; id = null; events = null
        state.sessionActive = false; state.connecting = false; state.listening = false; state.speaking = false
        state.processing = false; state.actionBusy = false; state.locationBusy = false; state.conversation = null; state.displayedConversation = null
        state.statusKey = "tapSpeak"
        state.assistantText = ""; state.speechTranscript = ""
        if (app.screen == AppScreen.VoiceBooking) app.screen = AppScreen.Home
    }
    fun close() {
        end()
        // Let any admitted-but-cancelled creation finish and enqueue its cleanup before shutdown.
        worker.execute { main.post { cleanup.shutdown() } }
        worker.shutdown()
        pollWorker.shutdownNow()
    }
}
