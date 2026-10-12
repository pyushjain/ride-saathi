package com.ridesaathi.app.data.api

import com.ridesaathi.app.domain.model.PlaceCandidate
import com.ridesaathi.app.domain.model.SavedPlace
import org.json.JSONObject

/** Account operations only; destination search retains main's independent Ola provider. */
internal interface AccountApi {
    fun bootstrap(language: String): ServerUser
    fun profile(name: String): ServerUser
    fun preferences(language: String): ServerUser
    fun step(step: String)
    fun places(): List<SavedPlace>
    fun save(point: PlaceCandidate, label: String, home: Boolean, id: String?, clientId: String, aliases: List<String> = emptyList()): SavedPlace
    fun delete(id: String)
    fun importLegacy(snapshot: JSONObject): JSONObject
}
