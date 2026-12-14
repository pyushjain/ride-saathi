# Ride Saathi

Ride Saathi helps an older family member start a trip in Uber. Set up Home once,
then tap a saved place or say “Take me home”. Check the address and choose
**Yes, open Uber**. The rider chooses the vehicle, checks the fare and books in Uber.

## Try it with family

Use an Android 8.0+ phone with Google Play services and Uber installed.
Choose English, Hindi or Telugu, enter a name and save Home. You can search
for an address or use a fresh pin while at home. Check the map before saving.
Other places are optional. **Manage** opens saved places and settings, including
the voice tutorial.

Build from this checkout with JDK 17 or 21, Android SDK 36 and Build Tools 35.0.0.

```sh
cd android
./gradlew :app:assemblePilot
adb install -r app/build/outputs/apk/pilot/app-pilot.apk
```

The pilot package (`com.ridesaathi.app.pilot`) installs separately from earlier
builds. It uses the local debug signing key for supervised testing. Keep using
the same key for updates. Uninstalling clears the places saved in that installation.

## What runs where

- The app saves names, language and places on the phone. No account, Firebase
  configuration, Ride Saathi server or API key is required.
- Android supplies speech recognition, spoken prompts and address search.
  Availability and network use depend on the phone. Nearby search uses the
  current area and filters results to 50 km. Tapping a saved place skips search.
- Map previews use OpenStreetMap tiles. Location and address data may reach
  device services and map providers. Confirming sends pickup and destination to Uber.
- The [waitlist website](website/README.md) runs separately from the app.

See [Android development](android/README.md), [the code guide](docs/CODEBASE_GUIDE.md)
and [the family pilot checklist](docs/PILOT_TESTING.md).

## Earlier versions

| Branch | Snapshot |
| --- | --- |
| `codex/archive-main` | Original main at `0559ffa`, including the FastAPI place proxy and website |
| `codex/archive-v1` | V1 at `eb36892`, including accounts, backend and streaming voice |

The pilot uses the local ride flow and illustrations from the pre-account UI
revision `cbeb04c`. The original branches remain intact.

[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
