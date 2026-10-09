package com.ridesaathi.app.feature.home

/** Main-thread gate: coalesce live events into one refresh after an in-flight read. */
internal class VoiceRefreshGate {
    private var busy = false
    private var pending = false

    fun requestWhileBusy(): Boolean {
        if (busy) pending = true
        return busy
    }

    fun begin(): Boolean {
        if (busy) return false
        busy = true
        return true
    }

    fun finish(): Boolean {
        busy = false
        return pending.also { pending = false }
    }

    fun reset() { busy = false; pending = false }
}
