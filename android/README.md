# Ride Saathi Android

Open this directory in Android Studio. Use JDK 17 or 21 and install Android
SDK 36 and Build Tools 35.0.0. Set the SDK path in Android Studio or through
`ANDROID_HOME`. The app supports API 26 and higher.

## Build and check

```sh
./gradlew :app:assemblePilot
./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleQaAndroidTest
node --test app/src/test/js/map-preview.test.cjs
```

The installable pilot APK is `app/build/outputs/apk/pilot/app-pilot.apk`.
The pilot uses release settings with a separate application ID and a local
debug signature. Use a production signing key for a store release.

## Test on a device

```sh
./gradlew :app:connectedQaAndroidTest
```

Device tests clear data in the isolated `com.ridesaathi.app.qa` package.
They exercise screens and inject transcripts, search results and location
callbacks. Use the [pilot checklist](../docs/PILOT_TESTING.md) for real speech,
location, map and Uber checks. To test large type, add
`-Pandroid.testInstrumentationRunnerArguments.fontScale=2.0`.

See [architecture](ARCHITECTURE.md) for feature ownership and lifecycle rules.
