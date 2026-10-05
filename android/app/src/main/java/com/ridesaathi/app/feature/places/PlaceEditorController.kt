package com.ridesaathi.app.feature.places

import android.os.Handler
import android.os.Looper
import com.ridesaathi.app.AppSession
import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.model.SavedPlace
import com.ridesaathi.app.domain.search.DestinationResolver
import com.ridesaathi.app.domain.search.SearchBoundary
import com.ridesaathi.app.localization.searchFailureKey
import com.ridesaathi.app.navigation.AppScreen

internal class PlaceEditorController(private val app: AppSession) {
    val state = PlaceEditorUiState()
    var returnScreen = AppScreen.Settings
        private set

    private var searchGeneration = 0
    private val searchHandler = Handler(Looper.getMainLooper())
    private var pendingSearch: Runnable? = null
    private var searchThread: Thread? = null
    private var cancelAddressLocation: (() -> Unit)? = null

    fun onAction(action: PlaceEditorAction) {
        when (action) {
            is PlaceEditorAction.Rename -> state.draftName = action.name
            is PlaceEditorAction.Query -> {
                state.searchQuery = action.query
                state.searchResults = emptyList()
                app.message = ""
                scheduleAddressSearch()
            }

            is PlaceEditorAction.SelectAddress -> {
                cancelAddressSearch()
                app.account.resolve(action.candidate) { point ->
                    state.draftPosition = point
                    state.draftAddress = point.address
                    state.searchQuery = point.address
                    state.searchResults = emptyList()
                    state.pickingAddress = false
                }
            }

            PlaceEditorAction.ChangeAddress -> {
                state.searchQuery = state.draftAddress
                state.searchResults = emptyList()
                app.message = ""
                state.pickingAddress = true
            }

            PlaceEditorAction.Search -> searchAddress()
            PlaceEditorAction.Save -> savePlace()
            PlaceEditorAction.AskDelete -> state.showDeleteConfirmation = true
            PlaceEditorAction.DismissDelete -> state.showDeleteConfirmation = false
            PlaceEditorAction.Delete -> {
                state.showDeleteConfirmation = false; deletePlace()
            }
        }
    }

    fun openEditor(place: SavedPlace?, home: Boolean): Unit = with(app) {
        returnScreen = if (screen == AppScreen.Onboarding) AppScreen.Onboarding else AppScreen.Settings
        voice.stopListening()
        state.showDeleteConfirmation = false
        state.pendingHome = home
        state.editingId = place?.id
        state.draftName = if (home) word("home") else place?.name.orEmpty()
        state.pickingAddress = place == null
        state.draftAddress = place?.address.orEmpty()
        state.draftPosition = place?.let { PlaceCandidate(it.address, it.latitude, it.longitude, it.provider, it.providerPlaceId) }
        state.searchQuery = place?.address.orEmpty()
        state.searchResults = emptyList()
        cancelAddressSearch()
        message = ""
        screen = AppScreen.PlaceEditor
    }

    fun cancelAddressSearch(): Unit = with(app) {
        searchGeneration++
        cancelAddressLocation?.invoke()
        cancelAddressLocation = null
        pendingSearch?.let { searchHandler.removeCallbacks(it) }
        pendingSearch = null
        searchThread?.interrupt()
        searchThread = null
        state.searchPending = false
        state.searching = false
    }

    fun scheduleAddressSearch(): Unit = with(app) {
        cancelAddressSearch()
        if (state.searchQuery.trim().length < 2) return
        state.searchPending = true
        pendingSearch = Runnable { searchAddress() }.also {
            searchHandler.postDelayed(it, 300)
        }
    }

    fun searchAddress(): Unit = with(app) {
        cancelAddressSearch()
        val query = state.searchQuery.trim()
        if (query.length < 2 || screen != AppScreen.PlaceEditor || isDestroyed) return
        val generation = ++searchGeneration
        state.searching = true
        state.searchResults = emptyList()
        message = ""
        val language = locale().toLanguageTag()
        cancelAddressLocation = dependencies.destinationLocationLookup { center ->
            if (generation != searchGeneration || isDestroyed || screen != AppScreen.PlaceEditor) return@destinationLocationLookup
            val provider = dependencies.searchProvider(center)
            searchThread = Thread {
                val result =
                    runCatching { provider.search(query, language) }
                runOnUiThread {
                    if (generation != searchGeneration || isDestroyed || screen != AppScreen.PlaceEditor) return@runOnUiThread
                    searchThread = null
                    state.searching = false
                    result.onSuccess {
                        state.searchResults = it
                        if (it.isEmpty()) message = word("noResults")
                    }.onFailure { message = word(searchFailureKey(it)) }
                }
            }.also { it.start() }
        }
    }

    fun savePlace(): Unit = with(app) {
        val point = state.draftPosition ?: run { message = word("invalidPlace"); return }
        val name = state.draftName.trim()
        if (name.isBlank() || state.draftAddress.isBlank()) {
            message = word("invalidPlace"); return
        }
        val old = places.firstOrNull { it.id == state.editingId }
        if (!account.ready) { account.connect(); return }
        if (account.busy) return
        cancelAddressSearch()
        account.run({
            if (old != null && !old.isHome && old.address == point.address &&
                old.latitude == point.latitude && old.longitude == point.longitude &&
                old.provider == point.provider && old.providerPlaceId == point.providerPlaceId) {
                account.api.rename(old.id, name)
            } else account.api.save(point, name, state.pendingHome, old?.id)
        }, create = old == null && !state.pendingHome) { saved ->
            places = places.filterNot { it.id == saved.id || (saved.isHome && it.isHome) } + saved
            store.savePlaces(places)
            message = ""
            screen = returnScreen
        }
    }

    fun deletePlace(): Unit = with(app) {
        if (state.pendingHome) {
            message = word("replaceHome"); return
        }
        val id = state.editingId ?: return
        account.run({ account.api.delete(id) }) {
            places = places.filterNot { it.id == id }
            store.savePlaces(places)
            message = ""
            screen = returnScreen
        }
    }
}
