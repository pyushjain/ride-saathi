# Ride Saathi

This branch archives the V1 Android app, backend, and design plans. The active
Android pilot is on `main`.

| Archived material | Where to find it |
| --- | --- |
| Full V1 backend and streaming voice | [Backend setup](backend/README.md) and [API documentation](docs/api/) |
| V1 design plans | [Design documentation](docs/design/) |
| Lean MVP account and place-search implementation | Commit `5bff752` and the [execution plan](docs/lean-mvp/EXECUTION_PLAN.md) |
| Original place-search proxy and waitlist website | Commit `0559ffa` |

Ride Saathi is an Android app for helping older family members start an Uber ride with as little friction as possible. It keeps the rider inside a simple voice-and-touch flow, confirms the destination, gets the current pickup location, and then hands off to Uber with pickup/drop-off details prefilled.

The app does not book the ride itself. Uber still owns ride selection, pricing, payment, confirmation, tracking, and cancellation.

## Current State

Ride Saathi currently includes:

- A standalone product showcase website in `website/`
- Jetpack Compose Android app in `android/app/`
- One-time onboarding with language, rider name, mandatory Home, and optional saved destinations
- Firebase Google sign-in, server-persisted onboarding/profile/places, and a local Android cache
- English, Hindi, and Telugu UI text support
- Large touch targets for saved destinations
- Speech input and text-to-speech prompts for destination selection and confirmation
- Saved-place destination matching with aliases, bilingual matching, ambiguity handling, and conservative substring rejection
- Unsaved destination search through a backend-backed place autocomplete flow
- Address confirmation with map preview
- Shared text/location handling from other apps for supported map links and addresses
- Current-location lookup before Uber handoff
- Uber deep-link handoff using `uber://riderequest`
- Debug/QA network security config for local backend testing
- JVM, JavaScript, backend, and Android instrumentation test coverage for the core flows

The backend implements the V1 onboarding, account, saved-place and places APIs with
PostgreSQL and Firebase authentication.
The backend also includes private Daily voice sessions and a self-hosted Pipecat
worker with location context, optional Azure streaming STT, and private R2 recordings.
The optional Azure OpenAI ride agent adds text replies, confirmed Uber handoffs, and pgvector memory.
Optional [streaming TTS](docs/api/voice-tts.md) adds assistant speech and recordings. The [Android voice integration](docs/api/voice-android.md) connects native Daily audio, transcripts, destination confirmation and Uber handoff.
See [backend setup](backend/README.md) and the [voice session guide](docs/api/voice-sessions.md).

## What It Does Not Do

Ride Saathi intentionally does not:

- Book, cancel, or track Uber rides
- Choose Uber cab/auto/bike options
- Handle fares, ETAs, driver details, payment, or ride history
- Replace Uber's final confirmation screen
- Guarantee live speech accuracy without pilot testing on the target phones and speakers

## Architecture

```mermaid
flowchart TD
    user["Rider / Family member"] -->|"Touch, voice, shared location"| android["Android app"]

    subgraph mobile["Android app"]
        onboarding["Onboarding"]
        home["Home / saved places"]
        resolver["Destination resolver"]
        search["Unsaved destination search"]
        confirm["Confirmation + map preview"]
        handoff["Uber handoff"]
        store["Local SharedPreferences"]
    end

    android --> onboarding
    android --> home
    home --> resolver
    resolver --> confirm
    resolver --> search
    onboarding --> store
    home --> store
    confirm --> handoff

    search -->|"Firebase ID token"| backend["FastAPI + PostgreSQL + Places adapters"]
    handoff -->|"uber://riderequest"| uber["Uber app"]
```

## Repository Layout

Product code is grouped by the thing it runs: the public-facing website, the
Android app, and the API service. The complete Android Studio/Gradle project
lives in `android/`.

| Path | Purpose |
| --- | --- |
| `website/` | Responsive Ride Saathi showcase site (plain HTML, CSS, and JavaScript) |
| `android/` | Complete Android Studio/Gradle project, including the app module and wrapper |
| `android/app/` | Android app, Compose UI, domain logic, map assets, JVM and instrumentation tests |
| `backend/` | FastAPI V1 account/onboarding/places/voice API, Pipecat worker, migrations and tests |
| `docs/` | Product, pilot-testing, validation, and codebase guides |

## Website

The site is a static showcase with no package install or build step. Open
`website/index.html` directly, or serve the repository root locally:

```sh
python -m http.server 8080
```

Then visit `http://localhost:8080/website/`. The website is informational; the
Android app remains the product experience and the backend remains a separate
service.

## Android Setup

Requirements:

- JDK 17
- Android SDK with API 36 compile SDK available
- Android device or emulator for connected tests
- Uber installed on the test phone for real handoff checks

Build the app:

```sh
./android/gradlew -p android :app:assembleDebug
```

Run JVM tests:

```sh
./android/gradlew -p android :app:testDebugUnitTest
```

Run the map preview JavaScript regression test:

```sh
node --test android/app/src/test/js/map-preview.test.cjs
```

Run connected QA instrumentation tests:

```sh
./android/gradlew -p android :app:connectedQaAndroidTest
```

The `qa` build type uses the separate package `com.ridesaathi.app.qa`, so device tests do not overwrite normal app data in `com.ridesaathi.app`.

## Backend Setup

See [backend/README.md](backend/README.md) for credentials, migrations, and deployment configuration.

```sh
doppler login
doppler setup
just install
just dev
just lint
just test
```

The API runs at `http://localhost:8000`; `/docs` describes the V1 API.
For the Docker development stack, run from the repository root:

```sh
doppler login
doppler setup
just up
```

Compose starts PostgreSQL, applies migrations, and runs the API with source reload.
See [Docker configuration](backend/README.md#docker-compose) for Firebase credentials
and provider keys. Android emulators reach the API at `http://10.0.2.2:8000`.

## API Base URL Configuration

`API_BASE_URL` is not secret; it is the public URL of the Ride Saathi backend. Firebase credentials, PostgreSQL and a server-side places key are required for the V1 flows.

The Android build resolves `API_BASE_URL` in this order:

1. `API_BASE_URL` environment variable
2. `API_BASE_URL` in `android/local.properties`
3. Build-type fallback

Current fallbacks:

| Build type | Fallback |
| --- | --- |
| `debug` | `http://10.0.2.2:8000` |
| `qa` | `http://10.0.2.2:8000` |
| `release` | blank/unconfigured |

For a real QA or release build, provide an HTTPS backend URL:

```sh
API_BASE_URL=https://your-backend.example.com ./android/gradlew -p android :app:assembleRelease
```

Release builds should not use cleartext HTTP.

## Validation

Useful full-check command set:

```sh
./android/gradlew -p android :app:testDebugUnitTest :app:assembleDebug :app:assembleRelease :app:lintDebug
node --test android/app/src/test/js/map-preview.test.cjs
cd backend && uv run --locked --extra voice pytest -q
```

Connected tests and live checks still matter because speech recognition, TTS timing, device permissions, GPS behavior, map tile loading, and the final Uber screen depend on the phone and environment.

Before a real pilot, follow `docs/PILOT_TESTING.md`. The latest known validation status and remaining gaps are in `docs/VALIDATION.md`.

## License

Ride Saathi source code is available under the MIT License. See `LICENSE` for
the project license and `THIRD_PARTY_NOTICES.md` for bundled asset and
dependency notices.

## Product Scope

V0 is aimed at a supervised family pilot: configure Home and trusted destinations with a family member, let the rider choose by touch or voice, confirm clearly, and hand the trip to Uber. Success means a small group of older users can repeat the flow comfortably without needing someone else to start every ride for them.
