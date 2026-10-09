# Ride Saathi Android

> Account, onboarding, places and voice sessions use Firebase-authenticated APIs.
> See [Android voice testing](../docs/api/voice-android.md) for phone setup.

Open this directory in Android Studio. The single `:app` module uses Kotlin and
Jetpack Compose. See [ARCHITECTURE.md](ARCHITECTURE.md) for feature ownership,
state, navigation and platform boundaries.

## Build and test

Use the Gradle wrapper from this directory with Android SDK 36 installed.
Java compilation targets 17; `gradle.properties` currently selects the local
JDK 21 installation. Override `org.gradle.java.home` for a different machine.

```sh
./gradlew test
./gradlew assembleDebug
./gradlew assembleQa
./gradlew :app:assembleRelease :app:lintDebug :app:lintQa
./gradlew :app:assembleQaAndroidTest
node --test app/src/test/js/map-preview.test.cjs
# Requires a connected device/emulator:
./gradlew :app:connectedQaAndroidTest
```

JVM tests cover matching, queries/choices, boundaries, shared-link parsing and
resolution, persistence, localization and navigation. Instrumentation tests cover
address/destination/shared-location flows, providers and the family pilot flow.
They inject controlled providers/location callbacks through `activity.session`
and its feature controllers, rather than reflect on private Activity fields.

`qa` uses `com.ridesaathi.app.qa`, protecting normal installed app data. The test
runner remains `com.ridesaathi.app.PilotTestRunner`; its optional `fontScale`
argument changes only the QA process. Real-device checks remain necessary for
speech/TTS timing, permissions, location quality, map tiles and Uber handoff.

## Configuration

Firebase client configuration is environment-specific and ignored by Git. Download
`google-services.json` from Firebase and place it in `app/` (or the matching
`app/src/<buildType>/` directory). Register `com.ridesaathi.app.qa` for QA and
`com.ridesaathi.app` for debug/release; the configuration must include the package
being built. Supply the same configuration in CI. These client identifiers are
not service-account credentials; never add service-account private keys here.

`API_BASE_URL` resolves from the environment, then `local.properties`, then the
build-type default. Debug and QA default to `http://10.0.2.2:8000`; release defaults
to blank/unconfigured and stays HTTPS-only. Debug/QA network-security overrides
are unchanged. The upstream provider key stays on the backend, never in the APK.

Minimum SDK is 26, target SDK is 35 and compile SDK is 36. Application ID,
SharedPreferences file/keys/JSON and language behavior are unchanged by the
package refactor. The architectural refactor itself adds no runtime or build
dependencies.

## Online speech

Profile, Home, saved places and onboarding are persisted through `data/api`.
Configure Google sign-in in Firebase, register the signing certificate for each
application ID, and supply `google-services.json` with a Web OAuth client so
`default_web_client_id` is generated. Credential Manager signs into Firebase;
only Firebase ID tokens are sent to the backend. After bootstrap, the stored
language and onboarding screen are authoritative. Permissions remain device-local.

Data saves precede explicit onboarding transitions. Navigation is serialized;
failed/ambiguous step writes require bootstrap recovery before another transition.
Custom-place creation is never automatically retried. On an ambiguous create,
refresh the list and review it before trying again. Android retains backend UUIDs
and opaque provider IDs. Predictions resolve details only when selected. The old
installation uploader is no longer started. Local records are not auto-imported.

Home voice conversations use native Daily WebRTC for microphone input and assistant
audio. The backend runs Azure STT, the ride agent and Azure TTS, and saves turns and
recordings. The voice journey has three views: booking (including inline connection, listening
and processing), location choices, and destination confirmation. Pickup refresh
and Uber handoff remain within destination confirmation. Existing choices stay
visible but disabled while an action or new utterance is processed. Completed
accounts refresh without a blocking startup dialog; permitted GPS lookup starts
on Home and reuses only accurate fixes up to 30 seconds old at admission.
Conversation reads run before status/transcript recovery on a separate poll worker
so those reads do not queue ahead of user actions. Back or End conversation closes the session. Backgrounding ends
the session. Onboarding/manual-screen prompts use device TTS.

See [Android voice testing](../docs/api/voice-android.md) for USB/Wi-Fi builds,
credentials, lifecycle behavior and the physical-device checklist. No provider
API keys belong in the APK.
