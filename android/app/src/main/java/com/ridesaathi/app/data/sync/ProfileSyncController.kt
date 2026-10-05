package com.ridesaathi.app.data.sync

import android.os.Handler
import android.os.Looper
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

/** Foreground retries plus durable local dirty state; released with the app session. */
internal class ProfileSyncController(
    private val store: ProfileSyncStore,
    private val baseUrl: String,
    private val allowHttp: Boolean,
    private val onStatus: (SyncStatus) -> Unit
) {
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadScheduledExecutor { Thread(it, "profile-sync").apply { isDaemon = true } }
    private var future: ScheduledFuture<*>? = null
    @Volatile private var request: ProfileSyncRequest? = null
    private var active = false
    private var generation = 0
    private var retrySeconds = 2L

    fun resume() { active = true; changed() }

    fun changed() {
        if (!active) return
        generation++
        request?.cancel()
        future?.cancel(true)
        retrySeconds = 2
        if (baseUrl.isBlank()) { onStatus(SyncStatus.Unavailable); return }
        if (store.snapshot().revision <= store.acknowledgedRevision()) {
            onStatus(SyncStatus.Synced)
            return
        }
        onStatus(SyncStatus.Pending)
        schedule(1500)
    }

    private fun schedule(delayMs: Long) {
        val current = generation
        future = worker.schedule({
            val call = ProfileSyncRequest(baseUrl, allowHttp)
            request = call
            main.post { if (active && current == generation) onStatus(SyncStatus.Syncing) }
            val result = runCatching { SyncOnce(store, call).run() }
            request = null
            main.post {
                if (!active || current != generation) return@post
                result.onSuccess { complete ->
                    if (complete) onStatus(SyncStatus.Synced) else changed()
                }.onFailure { error ->
                    onStatus(if (error is SyncFailure && error.status in listOf(400, 401, 409, 413)) SyncStatus.Conflict else SyncStatus.Pending)
                    if (error !is SyncFailure || error.status !in listOf(400, 401, 409, 413)) {
                        schedule(retrySeconds * 1000)
                        retrySeconds = (retrySeconds * 2).coerceAtMost(60)
                    }
                }
            }
        }, delayMs, TimeUnit.MILLISECONDS)
    }

    fun pause() {
        active = false
        generation++
        future?.cancel(true)
        request?.cancel()
    }

    fun close() { pause(); worker.shutdownNow(); main.removeCallbacksAndMessages(null) }
}
