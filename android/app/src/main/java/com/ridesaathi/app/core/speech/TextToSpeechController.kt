package com.ridesaathi.app.core.speech

import android.content.Context
import java.util.Locale

/** Device prompts for onboarding/manual screens. Conversation audio comes only from Daily. */
internal class TextToSpeechController(
    context: Context,
    locale: () -> Locale,
    active: () -> Boolean,
    @Suppress("UNUSED_PARAMETER") backendBaseUrl: String
) {
    var onSpeakingChanged: (Boolean) -> Unit = {}
    var onInterrupted: () -> Unit = {}
    private val coordinator = SpeechCoordinator(
        DeviceSpeechOutput(context), NoSpeechFallback, locale, active,
        { onSpeakingChanged(it) }, { onInterrupted() }
    )
    val isSpeaking get() = coordinator.isSpeaking

    internal var pendingUtterance: String?
        get() = coordinator.pendingUtterance
        set(value) { coordinator.pendingUtterance = value }
    internal var afterUtterance: (() -> Unit)?
        get() = coordinator.afterUtterance
        set(value) { coordinator.afterUtterance = value }

    // The next utterance captures the new locale. Cancel any old-language audio now.
    fun updateLanguage() = coordinator.stop()
    fun speak(value: String, after: (() -> Unit)? = null) = coordinator.speak(value, after)
    internal fun finishUtterance(id: String?, success: Boolean) = coordinator.finishUtterance(id, success)
    fun clearCompletion() = coordinator.clearCompletion()
    fun stop() = coordinator.stop()
    fun close() = coordinator.close()
}

/** Local prompt failure is silent; it must not call the retired speech HTTP endpoint. */
private object NoSpeechFallback : SpeechOutput {
    override fun speak(text: String, locale: Locale, id: String, done: (SpeechResult) -> Unit) = done(SpeechResult.FAILED)
    override fun stop() = Unit
    override fun close() = Unit
}
