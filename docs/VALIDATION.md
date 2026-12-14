# Pilot validation

Run the [build and test commands](../android/README.md) on the revision being
distributed. Verify the APK signature and package name before sharing a build.

| Check | What it establishes |
| --- | --- |
| JVM tests | Saved-name matching, voice commands, radius filtering, storage, navigation, translations and shared links |
| Map JavaScript test | Bundled map behavior with test inputs |
| QA APK compilation | Device tests compile against the current screens |
| Connected QA tests | Screen behavior with controlled locations, transcripts and provider results |
| [Family pilot](PILOT_TESTING.md) | Actual speech, geocoder coverage, map tiles, location accuracy and Uber handoff |

Record the build, phone model, language, task and outcome. Keep addresses and
raw recordings out of feedback notes. Older service validation records remain
in the archive branches.
