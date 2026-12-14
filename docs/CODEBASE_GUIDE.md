# Following a ride through the app

Start in [AppSession](../android/app/src/main/java/com/ridesaathi/app/AppSession.kt).
It holds the profile and saved places from LocalStore and gives the screens
access to speech, location and Uber.

1. **Setup** asks for language, name and Home. The editor lets the family
   review an address or current pin before saving. Adding other places is optional.
2. **Home** sends a tap straight to RideController. VoiceController first
   matches a transcript against saved names and aliases. It asks the rider to
   choose if multiple places match.
3. **Search** uses AndroidPlaceSearchProvider on a worker thread when a name
   is unfamiliar or the rider types a destination. The phone may send the
   query and search area to its geocoding service. The app filters results
   around the phone’s location and requires a selection even for one result.
4. **Confirmation** displays the destination, address and map. Choosing No
   returns to the options. Choosing Yes requests a fresh pickup position and
   opens the Uber app with both endpoints.
5. **Uber** handles the fare, ride selection, payment and final booking.

[Android architecture](../android/ARCHITECTURE.md) maps the packages and
explains cancellation. Earlier server implementation notes are available in
`codex/archive-main` and `codex/archive-v1`.
