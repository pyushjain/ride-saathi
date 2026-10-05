package com.ridesaathi.app.feature.tutorial

import org.junit.Assert.assertEquals
import org.junit.Test

class TutorialSlidesTest {
    @Test
    fun familySetupLeadsDirectlyToSpeakingWithoutRepeatingTheLesson() {
        assertEquals(
            listOf("introAboutTitle", "introFamilyTitle", "tutorialSpeakTitle", "tutorialPickupTitle", "tutorialUberTitle"),
            onboardingSlides().map { it.titleKey }
        )
        assertEquals("tutorialSpeakTitle", tutorialLessonSlides().first().titleKey)
    }
}
