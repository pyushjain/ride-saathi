package com.ridesaathi.app

import android.content.Context
import android.content.pm.ActivityInfo
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.ridesaathi.app.core.deeplink.UberHandoff
import com.ridesaathi.app.data.local.LocalStore
import com.ridesaathi.app.domain.model.*
import com.ridesaathi.app.feature.places.PlaceEditorAction
import com.ridesaathi.app.localization.Words
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith

/** Platform-voice transcript and cloud-account fixture regressions in the separate .qa app. */
@RunWith(AndroidJUnit4::class)
class PilotFlowTest {
    @get:Rule val ui = createEmptyComposeRule()
    private lateinit var context: Context
    private var scenario: ActivityScenario<MainActivity>? = null
    private val home = SavedPlace(name = "Home", aliases = listOf("ghar"), address = "Test Home, Hyderabad", latitude = 17.385, longitude = 78.4867, isHome = true)
    private val son = home.copy(id = java.util.UUID.randomUUID().toString(), name = "beta ka ghar", aliases = emptyList(), isHome = false, address = "Test Son Address, Hyderabad")
    private fun word(key: String, language: String = "en") = Words.get(language, key)
    @Before fun prepare() {
        context = InstrumentationRegistry.getInstrumentation().targetContext
        check(context.packageName.endsWith(".qa"))
        context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE).edit().clear().commit()
    }
    @After fun cleanup() { scenario?.close() }
    private fun launch(language: String = "en", completed: Boolean = true, places: List<SavedPlace> = listOf(home, son)) {
        LocalStore(context).apply {
            saveProfile(Profile(name = if (completed) "Pilot tester" else "", language = language, completed = completed))
            savePlaces(places)
        }
        scenario = ActivityScenario.launch(MainActivity::class.java)
        idleAccount()
    }
    private fun idleAccount() {
        ui.waitUntil(8_000) {
            var busy = false
            scenario!!.onActivity { busy = it.session.account.busy }
            !busy
        }
        ui.waitForIdle()
    }
    private fun say(value: String) { scenario!!.onActivity { it.session.voice.handleSpeech(value) }; ui.waitForIdle() }
    private fun tap(key: String, language: String = "en") = ui.onNodeWithText(word(key, language)).performScrollTo().performClick()
    private fun settings(language: String = "en") {
        ui.onNodeWithContentDescription(word("settings", language)).performClick()
        tap("settings", language)
    }
    private fun cache() = LocalStore(context).apply { bindAccount("isolated-qa-user") }
    private fun introduction(language: String = "en") {
        tap("continue", language)
        tap("getStarted", language)
        repeat(4) { tap("continue", language); ui.waitForIdle() }
        ui.onNodeWithText(word("signInTitle", language)).assertExists()
        tap("signInAction", language)
        idleAccount()
        ui.onNodeWithText(word("onboardingNameTitle", language)).assertExists()
    }

    @Test fun hindiSpecificNameWinsAndNegativeReturnsHome() {
        launch("hi")
        say("मुझे बेटे के घर जाना है")
        ui.onNodeWithText(word("confirm", "hi")).assertExists()
        ui.onNodeWithText("beta ka ghar").assertExists()
        say("हाँ नहीं")
        ui.onNodeWithText(word("bookingTitle", "hi")).assertExists()
    }
    @Test fun touchSelectionAndVoiceCancellation() {
        launch()
        ui.onNodeWithText("beta ka ghar").performClick()
        ui.onNodeWithText(word("confirm")).assertExists()
        say("no")
        ui.onNodeWithText(word("bookingTitle")).assertExists()
        ui.onNodeWithText(word("textSearch")).performScrollTo().performClick()
        ui.onNodeWithContentDescription(word("searchQuery")).assertExists()
    }
    @Test fun separateDestinationsNeedClarification() {
        launch("hi")
        say("घर या बेटे के घर")
        ui.onNodeWithText(word("ambiguous", "hi")).assertExists()
        ui.onNodeWithText("beta ka ghar").performScrollTo().performClick()
        ui.onNodeWithText(word("confirm", "hi")).assertExists()
    }
    @Test fun languageAndProfilePersistThroughRecreation() {
        launch(places = listOf(home, son.copy(name = "Doctor")))
        settings()
        ui.onNodeWithText("తెలుగు").performScrollTo().performClick()
        idleAccount()
        assertEquals("te", cache().profile().language)
        // Dialog name field uses a distinct accessible label from saved-place search.
        ui.onNodeWithContentDescription(word("accountName", "te")).performTextReplacement("Asha")
        tap("saveProfile", "te")
        idleAccount()
        assertEquals("Asha", cache().profile().name)
        scenario!!.recreate(); idleAccount()
        ui.onNodeWithText(word("bookingTitle", "te")).assertExists()
        say("నన్ను ఇంటికి తీసుకెళ్లండి")
        ui.onNodeWithText(word("confirm", "te")).assertExists()
    }
    @Test fun onboardingRequiresNameAndHomeAndResumesServerStep() {
        launch(completed = false, places = emptyList())
        introduction()
        ui.onNodeWithText(word("continue")).assertIsNotEnabled()
        ui.onNodeWithContentDescription(word("name")).performTextInput("Ananya")
        tap("continue"); idleAccount()
        ui.onNodeWithText(word("permissionsTitle")).assertExists()
        // Text flow does not require granting microphone permission.
        tap("continue")
        tap("addHome")
        scenario!!.onActivity {
            it.session.editor.onAction(PlaceEditorAction.SelectAddress(PlaceCandidate(home.address, home.latitude, home.longitude)))
            it.session.editor.onAction(PlaceEditorAction.Save)
        }
        idleAccount(); tap("continue"); idleAccount()
        ui.onNodeWithText(word("onboardingPlacesTitle")).assertExists()
        scenario!!.recreate(); idleAccount()
        ui.onNodeWithText(word("onboardingPlacesTitle")).assertExists()
        tap("finishSetup"); idleAccount()
        ui.onNodeWithText(word("bookingTitle")).assertExists()
        assertTrue(cache().profile().completed)
        assertEquals(1, cache().places().size)
        scenario!!.recreate(); idleAccount()
        ui.onNodeWithText(word("bookingTitle")).assertExists()
    }
    @Test fun logoutClearsVisiblePlacesAndSignInRestoresCompletedAccount() {
        launch()
        settings(); tap("signOut")
        ui.onNodeWithText(word("signInTitle")).assertExists()
        scenario!!.onActivity { assertTrue(it.session.places.isEmpty()); assertFalse(it.session.profile.completed) }
        tap("signInAction"); idleAccount()
        ui.onNodeWithText(word("bookingTitle")).assertExists()
        assertEquals(2, cache().places().size)
    }
    @Test fun homeCannotBeDeletedAndCustomPlaceCrudPersists() {
        launch()
        scenario!!.onActivity { it.session.editor.openEditor(home, true); it.session.editor.onAction(PlaceEditorAction.Delete) }
        assertEquals(2, cache().places().size)
        scenario!!.onActivity {
            it.session.editor.openEditor(null, false)
            it.session.editor.onAction(PlaceEditorAction.SelectAddress(PlaceCandidate("Temple, Hyderabad", 17.4, 78.5)))
            it.session.editor.onAction(PlaceEditorAction.Rename("Temple"))
            it.session.editor.onAction(PlaceEditorAction.Save)
        }
        idleAccount()
        val temple = cache().places().first { it.name == "Temple" }
        scenario!!.onActivity { it.session.editor.openEditor(temple, false); it.session.editor.onAction(PlaceEditorAction.Delete) }
        idleAccount()
        assertEquals(2, cache().places().size)
    }
    @Test fun recreationAbandonsUnfinishedRide() {
        launch()
        say("Home")
        ui.onNodeWithText(word("confirm")).assertExists()
        scenario!!.recreate(); idleAccount()
        ui.onNodeWithText(word("bookingTitle")).assertExists()
        scenario!!.onActivity { assertNull(it.session.ride.state.selected) }
    }
    @Test fun encodedUberDestinationAndPickupArePreserved() {
        val place = son.copy(name = "बेटे का घर & clinic")
        val uri = UberHandoff.uri(place, 17.4, 78.5)
        assertEquals("uber", uri.scheme)
        assertEquals(place.name, uri.getQueryParameter("dropoff[nickname]"))
        assertEquals(place.address, uri.getQueryParameter("dropoff[formatted_address]"))
        assertEquals("17.4", uri.getQueryParameter("pickup[latitude]"))
        assertEquals(place.longitude.toString(), uri.getQueryParameter("dropoff[longitude]"))
        assertEquals(UberHandoff.packageName, UberHandoff.intent(place, 17.4, 78.5).`package`)
    }
}
