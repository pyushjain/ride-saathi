# Android onboarding flow

The existing illustrations and the references in this directory guide the native Compose screens: navy headings, warm backgrounds, emerald actions, rounded cards, and large touch targets. Text and controls remain native, with scrolling for larger fonts and the keyboard. No screenshot is used as an interactive screen.

## Screen sequence

1. Choose English, Hindi, or Telugu.
2. Introduction: welcome, family setup, voice search, current pickup, and finishing a ride in Uber. Installing Uber is offered but does not block setup.
3. **Authentication:** Continue with Google uses Credential Manager and Firebase Auth. The Firebase ID token authenticates backend requests. A cancelled sign-in stays on this screen; the action retries. Existing accounts resume their backend onboarding step.
4. **Name:** required, up to 80 characters. Save the profile before advancing the server to `home`.
5. **Permissions:** explain location and microphone independently before invoking Android permission dialogs. Location is required before Home search. Microphone is optional; typing and tapping remain available. Denial shows an app-settings action. Returning from Settings refreshes the displayed grants.
6. **Home:** search with a fresh device location, select a complete Ola autocomplete result, review the address, and save it. The server must confirm the save before Continue can advance to `saved_places`.
7. **Everyday places:** optional Doctor, Family, and Favorite spot shortcuts prefill the place label. Each selection is reviewed and saved through the existing place editor. Finish setup and Skip for now both request server completion; skipping never deletes saved places.
8. Open Home only after the backend confirms `completed` (or bootstrap reports a previously completed account).

## Backend integration

| UI action | API |
| --- | --- |
| Connect or resume account | `POST /v1/user`, then saved places and Home reads |
| Save name | `PATCH /v1/user/profile` |
| Persist language for an existing account | `PATCH /v1/user/preferences` |
| Advance or go back between saved steps | `PUT /v1/user/onboarding` |
| Search an address | `GET /v1/places/autocomplete` with mandatory latitude, longitude, and `radius_m=50000` |
| Save Home | `PUT /v1/user/home` |
| Add or update an everyday place | `POST /v1/user/saved-places` or `PATCH /v1/user/saved-places/{id}` |

The autocomplete `formatted_address`, coordinates, provider, and provider place ID are retained together when saving. There is no place-details request or place session.

Permission grants belong to Android, not the backend. A device-local flag records that the explanation has been reviewed; actual grants are always checked separately. The backend steps remain `profile`, `home`, `saved_places`, and `completed`. The permissions UI is part of the `home` step and requires no schema migration.

Writes remain serialized. Failed transitions reconcile server state before another transition. An uncertain place creation is read back rather than silently repeated. Loading blocks duplicate submissions, and errors remain visible with the screen's action available to retry.

## Device acceptance checks

- New account: complete introduction, sign in, enter name, grant location, search and save Home, skip optional places, reach Home.
- Cancel sign-in or disconnect the backend: stay in setup, display feedback, retry successfully.
- Deny location: stay on permissions; grant it in Settings and return to continue.
- Deny microphone: continue using touch; request it again when voice input is chosen.
- Close and reopen after saving name or Home: restore the server step and saved places.
- Add a Doctor place: keep the suggested label, save the selected full address, and show it in the list.
- Repeat in Hindi and Telugu, with large text and the keyboard visible.

Live authentication and provider checks require the configured Firebase project, running backend, and Ola credentials supplied to the backend through Doppler.

## Validation performed

Android Kotlin compilation succeeded. The six focused API-client and localization unit tests passed. Four onboarding previews were rendered, including a Hindi permissions screen at 1.4× font scale; the normal permissions layout was visually checked after reducing its vertical space. Firebase sign-in, Android permission dialogs, and live Ola/backend requests still require the device acceptance checks above.
