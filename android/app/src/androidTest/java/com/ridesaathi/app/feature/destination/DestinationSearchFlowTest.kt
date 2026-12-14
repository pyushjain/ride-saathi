package com.ridesaathi.app.feature.destination

import android.content.Context
import android.content.Intent
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.ridesaathi.app.MainActivity
import com.ridesaathi.app.data.local.LocalStore
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.model.Profile
import com.ridesaathi.app.domain.model.SavedPlace
import com.ridesaathi.app.domain.search.PlaceSearchException
import com.ridesaathi.app.domain.search.PlaceSearchFailure
import com.ridesaathi.app.domain.search.PlaceSearchProvider
import com.ridesaathi.app.feature.destination.DestinationSearchState
import com.ridesaathi.app.localization.Words
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Fake search/location and injected transcripts; never books a ride or calls the device geocoder. */
@RunWith(AndroidJUnit4::class)
class DestinationSearchFlowTest {
    @get:Rule
    val ui = createEmptyComposeRule()
    private lateinit var scenario: ActivityScenario<MainActivity>
    private lateinit var context: Context
    private val home = SavedPlace("home", "Home", emptyList(), "Home address", 17.38, 78.48, true)
    private val candidates = listOf(
        PlaceCandidate("Apollo Hospital, Jubilee Hills", 17.4, 78.4),
        PlaceCandidate("Apollo Hospital, Secunderabad", 17.5, 78.5),
        PlaceCandidate("City Clinic, Hyderabad", 17.6, 78.6),
        PlaceCandidate("Fourth Clinic, Hyderabad", 17.7, 78.7)
    )
    private val releases = mutableListOf<CountDownLatch>()

    @Before
    fun prepare() {
        context = InstrumentationRegistry.getInstrumentation().targetContext
        check(context.packageName.endsWith(".qa"))
        context.getSharedPreferences("ride_saathi", Context.MODE_PRIVATE).edit().clear().commit()
        LocalStore(context).apply {
            saveProfile(Profile("Search tester", "en", true)); savePlaces(
            listOf(home)
        )
        }
        scenario = ActivityScenario.launch(MainActivity::class.java)
        scenario.onActivity { activity ->
            activity.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
        location(PlaceCandidate("", 17.38, 78.48))
        provider { _, _ -> candidates }
    }

    @After
    fun cleanup() {
        releases.forEach { it.countDown() }; scenario.close()
    }

    private fun location(candidate: PlaceCandidate?) {
        val lookup: ((PlaceCandidate?) -> Unit) -> (() -> Unit) =
            { callback -> callback(candidate); {} }
        scenario.onActivity { it.session.dependencies.destinationLocationLookup = lookup }
    }

    private fun provider(search: (String, String) -> List<PlaceCandidate>) {
        val factory: (PlaceCandidate) -> PlaceSearchProvider = {
            object : PlaceSearchProvider {
                override fun search(query: String, language: String) = search(query, language)
            }
        }
        scenario.onActivity { it.session.dependencies.destinationSearchProvider = factory }
    }

    private fun say(text: String) {
        scenario.onActivity { activity ->
            activity.session.voice.handleSpeech(text)
        }
    }

    private fun waitText(text: String) {
        ui.waitUntil(8_000) { ui.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }
    }

    private fun tap(text: String) {
        ui.onNodeWithText(text).performScrollTo().performClick()
    }

    private fun start() {
        say("take me to Apollo Hospital"); waitText("1. ${candidates[0].address.substringBefore(',')}")
    }

    @Test
    fun manualSearchStartsWithoutAnErrorAndWaitsForASelection() {
        tap(Words.get("en", "manualDestination"))
        ui.onNodeWithText(Words.get("en", "searchClearer")).assertDoesNotExist()
        ui.onNode(hasSetTextAction()).performTextInput("Apollo Hospital")
        tap(Words.get("en", "search"))
        waitText("Jubilee Hills")
        ui.onNodeWithText(Words.get("en", "confirm")).assertDoesNotExist()
        tap("Secunderabad")
        waitText(Words.get("en", "confirm"))
        scenario.onActivity { assertEquals(candidates[1].address, it.session.ride.state.selected?.address) }
    }

    @Test
    fun savedMatchAndSavedAmbiguityBypassSearch() {
        val calls = AtomicInteger()
        provider { _, _ -> calls.incrementAndGet(); candidates }
        say("Home")
        waitText(Words.get("en", "confirm"))
        say("no")
        scenario.onActivity {
            it.session.places =
                listOf(home, home.copy(id = "other", name = "Other Home", isHome = false))
        }
        say("Home or Other Home")
        waitText(Words.get("en", "ambiguous"))
        assertEquals(0, calls.get())
    }

    @Test
    fun numberedSelectionRequiresConfirmationAndDoesNotSave() {
        start()
        ui.onNodeWithText(Words.get("en", "confirm")).assertDoesNotExist()
        say("second one")
        waitText(Words.get("en", "confirm"))
        scenario.onActivity {
            assertEquals(
                candidates[1].address,
                (it.session.ride.state.selected as SavedPlace).address
            )
        }
        assertEquals(listOf(home), LocalStore(context).places())
        say("no")
        waitText("1. ${candidates[0].address.substringBefore(',')}")
        say("cancel")
        waitText(Words.get("en", "rideTo"))
    }

    @Test
    fun singletonStillRequiresTapAndBackRestoresChoices() {
        provider { _, _ -> candidates.take(1) }
        start()
        ui.onNodeWithText(Words.get("en", "confirm")).assertDoesNotExist()
        tap("1. ${candidates[0].address.substringBefore(',')}")
        waitText(Words.get("en", "confirm"))
        ui.onNodeWithContentDescription(Words.get("en", "back")).performClick()
        waitText("1. ${candidates[0].address.substringBefore(',')}")
    }

    @Test
    fun ambiguousAndOutOfRangeAnswersDoNotSelectAndPagesRenumber() {
        start()
        say("Apollo Hospital")
        waitText(Words.get("en", "searchChoiceUnclear"))
        ui.onNodeWithText(Words.get("en", "confirm")).assertDoesNotExist()
        say("more results")
        waitText("1. ${candidates[3].address.substringBefore(',')}")
        say("two")
        waitText(Words.get("en", "searchChoiceUnclear"))
        say("one")
        waitText(Words.get("en", "confirm"))
        scenario.onActivity {
            assertEquals(
                candidates[3].address,
                (it.session.ride.state.selected as SavedPlace).address
            )
        }
    }

    @Test
    fun hindiQueriesAndChoicesReachTheSameFlow() {
        scenario.onActivity { it.session.profile = Profile("परीक्षक", "hi", true) }
        provider { query, language ->
            assertEquals("अपोलो अस्पताल", query); assertEquals("hi", language); candidates
        }
        say("मुझे अपोलो अस्पताल जाना है")
        waitText("1. ${candidates[0].address.substringBefore(',')}")
        say("दूसरा")
        waitText(Words.get("hi", "confirm"))
        say("नहीं")
        waitText("1. ${candidates[0].address.substringBefore(',')}")
    }

    @Test
    fun currentLocationSetsBoundaryEvenWhenSavedHomeIsInAnotherCity() {
        val captured = mutableListOf<PlaceCandidate?>()
        val current = PlaceCandidate("", 19.076, 72.8777)
        val local = PlaceCandidate("Apollo Hospital, Mumbai", 19.08, 72.89)
        val factory: (PlaceCandidate) -> PlaceSearchProvider = { center ->
            captured.add(center)
            object : PlaceSearchProvider {
                override fun search(query: String, language: String) = candidates + local
            }
        }
        scenario.onActivity { it.session.dependencies.destinationSearchProvider = factory }
        location(current)
        say("Apollo Hospital")
        waitText("Mumbai")
        ui.onNodeWithText("Jubilee Hills").assertDoesNotExist()
        assertEquals(listOf(current), captured)
    }

    @Test
    fun unavailableLocationNeverFallsBackToHomeOrCallsProvider() {
        val calls = AtomicInteger()
        provider { _, _ -> calls.incrementAndGet(); candidates }
        location(null)
        say("Apollo Hospital")
        waitText(Words.get("en", "searchLocationRequired"))
        assertEquals(0, calls.get())
        location(PlaceCandidate("", 17.38, 78.48))
        tap(Words.get("en", "retry"))
        waitText("1. ${candidates[0].address.substringBefore(',')}")
        assertEquals(1, calls.get())
    }

    @Test
    fun distantCitiesAreExcludedAndNoNearbyMatchesDoNotWidenSearch() {
        val distant = listOf(
            PlaceCandidate("Clinic, Delhi", 28.61, 77.21),
            PlaceCandidate("Clinic, Mumbai", 19.076, 72.8777)
        )
        provider { _, _ -> distant + candidates.take(1) }
        start()
        ui.onNodeWithText("2. ${distant[0].address.substringBefore(',')}").assertDoesNotExist()
        scenario.onActivity {
            assertEquals(
                candidates.take(1),
                (it.session.destination.destinationSearch as DestinationSearchState).candidates
            )
        }
        say("cancel")
        provider { _, _ -> distant }
        say("Clinic, Delhi")
        waitText(Words.get("en", "searchNoResults"))
        scenario.onActivity { assertTrue((it.session.destination.destinationSearch as DestinationSearchState).candidates.isEmpty()) }
    }

    @Test
    fun searchAgainSupportsSpokenAndTypedReplacementQueries() {
        val queries = mutableListOf<String>()
        provider { query, _ -> synchronized(queries) { queries.add(query) }; candidates }
        start()
        say("search again")
        ui.onNodeWithContentDescription(Words.get("en", "searchQuery")).assertExists()
        say("City Clinic jaana hai")
        waitText("City Clinic")
        waitText("1. ${candidates[0].address.substringBefore(',')}")
        say("search again")
        ui.onNodeWithContentDescription(Words.get("en", "searchQuery")).assertExists()
        ui.onNode(hasSetTextAction()).performTextReplacement("Hospital, Chennai")
        tap(Words.get("en", "search"))
        waitText("1. ${candidates[0].address.substringBefore(',')}")
        assertEquals(
            listOf("Apollo Hospital", "City Clinic", "Hospital, Chennai"),
            synchronized(queries) { queries.toList() })
        say("search again")
        say("Home")
        waitText(Words.get("en", "confirm"))
        assertEquals(3, synchronized(queries) { queries.size })
    }

    @Test
    fun spokenCorrectionReplacesResultsAndStillRequiresSelection() {
        val queries = mutableListOf<String>()
        val corrected = PlaceCandidate("City Clinic, Hyderabad", 17.42, 78.51)
        provider { query, _ ->
            synchronized(queries) { queries.add(query) }
            if (query == "City Clinic, Hyderabad") listOf(corrected) else candidates
        }
        start()
        say("more results")
        waitText("1. ${candidates[3].address.substringBefore(',')}")
        say("No, sorry, actually I want to go to City Clinic, Hyderabad")
        waitText("1. ${corrected.address.substringBefore(',')}")
        ui.onNodeWithText("1. ${candidates[3].address.substringBefore(',')}").assertDoesNotExist()
        ui.onNodeWithText(Words.get("en", "confirm")).assertDoesNotExist()
        assertEquals(
            listOf("Apollo Hospital", "City Clinic, Hyderabad"),
            synchronized(queries) { queries.toList() })
        say("one")
        waitText(Words.get("en", "confirm"))
        scenario.onActivity {
            assertEquals(corrected.address, (it.session.ride.state.selected as SavedPlace).address)
        }
    }

    @Test
    fun spokenCorrectionsMatchSavedAliasesAndClarifyAmbiguityBeforeSearching() {
        val calls = AtomicInteger()
        val clinic = home.copy(
            id = "clinic",
            name = "Family Clinic",
            aliases = listOf("my doctor"),
            isHome = false
        )
        scenario.onActivity { it.session.places = listOf(home, clinic) }
        provider { _, _ -> calls.incrementAndGet(); candidates }
        start()
        say("No, sorry, actually I want to go to my doctor")
        waitText(Words.get("en", "confirm"))
        scenario.onActivity { assertEquals(clinic, it.session.ride.state.selected) }
        assertEquals(1, calls.get())

        say("no")
        waitText(Words.get("en", "rideTo"))
        start()
        say("No, sorry, actually I want to go to Home or my doctor")
        waitText(Words.get("en", "ambiguous"))
        scenario.onActivity { assertEquals(listOf(home, clinic), it.session.ride.state.choices) }
        assertEquals(2, calls.get())
    }

    @Test
    fun emptyQueryAndNoResultsOfferRefinement() {
        val calls = AtomicInteger()
        provider { _, _ -> calls.incrementAndGet(); emptyList() }
        say("take me to")
        waitText(Words.get("en", "searchClearer"))
        assertEquals(0, calls.get())
        say("Missing Clinic")
        waitText(Words.get("en", "searchNoResults"))
        ui.onNodeWithContentDescription(Words.get("en", "speak")).assertIsDisplayed()
        say("search again")
        ui.onNodeWithContentDescription(Words.get("en", "searchQuery")).assertExists()
    }

    @Test
    fun unavailableGeocoderAndOfflineSearchCanRetry() {
        provider { _, _ -> throw PlaceSearchException(PlaceSearchFailure.UNAVAILABLE) }
        say("Missing Clinic")
        waitText(Words.get("en", "searchUnavailable"))
        ui.onNodeWithText(Words.get("en", "retry")).assertExists()
        say("cancel")
        provider { _, _ -> throw java.io.IOException() }
        say("Missing Clinic")
        waitText(Words.get("en", "offline"))
        provider { _, _ -> candidates }
        tap(Words.get("en", "retry"))
        waitText("1. ${candidates[0].address.substringBefore(',')}")
    }

    @Test
    fun cancelledSearchCannotReplaceNewerResults() {
        val release = CountDownLatch(1).also { releases.add(it) }
        val started = CountDownLatch(1)
        val finished = CountDownLatch(1)
        provider { query, _ ->
            if (query == "Old Clinic") {
                started.countDown()
                while (release.count > 0) try {
                    release.await(1, TimeUnit.SECONDS)
                } catch (_: InterruptedException) {
                }
                finished.countDown()
                listOf(PlaceCandidate("Old result", 1.0, 2.0))
            } else candidates
        }
        say("Old Clinic")
        assertTrue(started.await(5, TimeUnit.SECONDS))
        ui.onNodeWithContentDescription(Words.get("en", "back")).performClick()
        start()
        release.countDown()
        assertTrue(finished.await(5, TimeUnit.SECONDS))
        InstrumentationRegistry.getInstrumentation().waitForIdleSync()
        ui.onNodeWithText("1. Old result").assertDoesNotExist()
        ui.onNodeWithText("1. ${candidates[0].address.substringBefore(',')}").assertExists()
    }

    @Test
    fun cancelledLocationAndSharedDestinationCannotBeReplacedByLateCallback() {
        var callback: ((PlaceCandidate?) -> Unit)? = null
        val cancelled = AtomicInteger()
        val lookup: ((PlaceCandidate?) -> Unit) -> (() -> Unit) =
            { callback = it; { cancelled.incrementAndGet(); Unit } }
        scenario.onActivity { it.session.dependencies.destinationLocationLookup = lookup }
        say("Some Clinic")
        scenario.onActivity { activity ->
            activity.session.acceptIntent(
                Intent(Intent.ACTION_SEND).setType("text/plain")
                    .putExtra(Intent.EXTRA_TEXT, "https://maps.google.com/?q=17.4,78.5")
            )
            callback?.invoke(PlaceCandidate("", 1.0, 2.0))
        }
        waitText(Words.get("en", "confirm"))
        assertEquals(1, cancelled.get())
        scenario.onActivity {
            assertEquals(
                "shared-location",
                (it.session.ride.state.selected as SavedPlace).id
            )
        }
    }

    @Test
    fun backgroundingLoadingSearchOffersRetryAndIgnoresLocationResponse() {
        var callback: ((PlaceCandidate?) -> Unit)? = null
        val lookup: ((PlaceCandidate?) -> Unit) -> (() -> Unit) = { callback = it; {} }
        scenario.onActivity { it.session.dependencies.destinationLocationLookup = lookup }
        say("Some Clinic")
        scenario.moveToState(Lifecycle.State.CREATED)
        scenario.moveToState(Lifecycle.State.RESUMED)
        scenario.onActivity { callback?.invoke(null) }
        waitText(Words.get("en", "searchInterrupted"))
        ui.onNodeWithText(Words.get("en", "retry")).assertExists()
    }

    @Test
    fun utteranceCompletionRunsOnceAndStaleOrStoppedPlaybackNeverListens() {
        val completed = AtomicInteger()
        scenario.onActivity { activity ->
            fun finish(id: String, success: Boolean = true) {
                activity.session.speechOutput.finishUtterance(id, success)
            }

            fun arm() {
                activity.session.speechOutput.pendingUtterance =
                    "current"; activity.session.speechOutput.afterUtterance =
                    { completed.incrementAndGet(); Unit }
            }
            arm(); finish("old"); assertEquals(0, completed.get())
            finish("current"); finish("current"); assertEquals(1, completed.get())
            arm(); activity.session.voice.stopListening(); finish("current"); assertEquals(
            1,
            completed.get()
        )
            arm(); finish("current", false); assertEquals(1, completed.get())
            arm(); activity.session.foreground = false; finish("current"); assertEquals(
            1,
            completed.get()
        )
        }
    }
}
