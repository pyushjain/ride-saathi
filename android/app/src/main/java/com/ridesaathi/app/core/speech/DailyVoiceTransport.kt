package com.ridesaathi.app.core.speech

import android.content.Context
import co.daily.CallClient
import co.daily.CallClientListener
import co.daily.model.AudioDeviceType
import co.daily.model.AvailableDevices
import co.daily.model.CallState
import co.daily.model.MeetingToken
import co.daily.model.ParticipantId
import co.daily.settings.CameraInputSettingsUpdate
import co.daily.settings.ClientSettingsUpdate
import co.daily.settings.Disable
import co.daily.settings.Enable
import co.daily.settings.InputSettingsUpdate
import co.daily.settings.MicrophoneInputSettingsUpdate
import com.ridesaathi.app.data.voice.VoiceCredentials

/** Daily owns capture, echo cancellation, remote audio and routing; no second recorder runs. */
internal class DailyVoiceTransport(context: Context, private val event: (String) -> Unit,
    private val joined: () -> Unit, private val failed: () -> Unit) {
    private val client = CallClient(context.applicationContext)
    private var closed = false
    private var expectedBot = ""
    init {
        client.addListener(object : CallClientListener {
            override fun onAppMessage(message: String, from: ParticipantId) {
                if (closed) return
                // Trust the server-minted bot identity, never a user-supplied event envelope alone.
                val sender = client.participants().all[from]
                if (sender?.info?.userId == expectedBot) event(message)
            }
            override fun onAvailableDevicesUpdated(availableDevices: AvailableDevices) {
                if (!closed) routeAudio(availableDevices)
            }
            override fun onCallStateUpdated(state: CallState) {
                if (!closed && state == CallState.left) failed()
            }
            override fun onError(message: String) { if (!closed) failed() }
        })
    }
    fun join(credentials: VoiceCredentials) {
        expectedBot = "bot-" + credentials.id.replace("-", "")
        client.join(credentials.url, MeetingToken(credentials.token), ClientSettingsUpdate(
            inputSettings = InputSettingsUpdate(camera = CameraInputSettingsUpdate(isEnabled = Disable()),
                microphone = MicrophoneInputSettingsUpdate(isEnabled = Enable()))
        )) { result -> if (!closed) {
            if (result.isError) failed() else { routeAudio(client.availableDevices()); joined() }
        } }
    }
    private fun routeAudio(devices: AvailableDevices) {
        val target = devices.findAudioDevice(AudioDeviceType.WIRED)
            ?: devices.findAudioDevice(AudioDeviceType.BLUETOOTH)
            ?: devices.findAudioDevice(AudioDeviceType.SPEAKERPHONE)
        if (target != null && client.audioDevice() != target.deviceId) client.setAudioDevice(target.deviceId)
    }
    fun close() {
        if (closed) return
        closed = true
        client.leave()
        client.release()
    }
}
