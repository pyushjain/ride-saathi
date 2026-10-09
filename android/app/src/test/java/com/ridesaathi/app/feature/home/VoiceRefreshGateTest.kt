package com.ridesaathi.app.feature.home

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VoiceRefreshGateTest {
    @Test fun responseDuringReadTriggersOneImmediateFollowup() {
        val gate = VoiceRefreshGate()
        assertTrue(gate.begin())
        repeat(5) { assertTrue(gate.requestWhileBusy()) }
        assertFalse(gate.begin())
        assertTrue(gate.finish())
        assertTrue(gate.begin())
        assertFalse(gate.finish())
    }

    @Test fun idleEventCanStartImmediately() {
        val gate = VoiceRefreshGate()
        assertFalse(gate.requestWhileBusy())
        assertTrue(gate.begin())
        assertFalse(gate.finish())
    }

    @Test fun endedSessionDoesNotLeaveNextSessionBusy() {
        val gate = VoiceRefreshGate()
        gate.begin()
        gate.requestWhileBusy()
        gate.reset()
        assertTrue(gate.begin())
        assertFalse(gate.finish())
    }
}
