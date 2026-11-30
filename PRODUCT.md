# Product

<!-- impeccable:product-schema 1 -->

## Platform
windows desktop

## Stack
Python with PySide6, selected in the supplied product brief.

## Users
The primary user works with Expo projects and prefers a Windows graphical interface for local Android APK builds.

## Product Purpose
Coffe Expo Apk Builder diagnoses a selected Expo project's local Android build prerequisites, runs its Gradle Wrapper to create a release APK, and helps the user validate, export, and optionally install that APK. Success means a real, traceable local build with clear recovery guidance when the environment or build fails.

## Positioning
Builds run locally through the selected project's Android Gradle Wrapper and Android SDK Command-Line Tools; the workflow does not require EAS, an Expo account, or Android Studio.

## Operating Context
The app runs on Windows. Users select an existing Expo project, inspect tool and disk readiness, choose ARM64 or Universal, monitor a Gradle build, read or save logs, inspect build history and APK metadata, export the artifact, and optionally install it to a selected authorized Android device using ADB.

## Capabilities and Constraints
The product brief defines project and environment diagnosis, safe tool path selection, explicit dependency preparation, Gradle execution and cancellation, persistent history and logs, APK validation, export, and explicit ADB installation. A project without `android/` requires a separately confirmed Expo prebuild. Do not run `prebuild --clean`, alter global Windows variables, overwrite an existing export without confirmation, install paid services, or manage production signing keys. The first validation target is the supplied Ciborgue Expo SDK 57 project. The current delivery explicitly excludes running tests, installing Android SDK/JDK, and compiling an APK; those checks are deferred until the user frees space on C:.

## Brand Commitments
Use the exact product name “Coffe Expo Apk Builder”. The user selected the dark, compact dashboard direction from `expo_apk_builder_prototype.html` as the interface reference. The app must also offer a light theme.

## Evidence on Hand
The supplied HTML is an interactive visual prototype; its build, environment, history, device, and artifact data are illustrative and its build actions are simulated. The supplied Ciborgue project has Expo `~57.0.33`, an existing `android/` directory, and a Gradle Wrapper. No real APK is evidence of this implementation until a later build is run.

## Product Principles
- Show what is detected and where each tool path came from.
- Keep build work local and responsive while it runs.
- Make progress, errors, logs, and recovery actions understandable.
- Preserve user projects, existing artifacts, and global Windows settings.
- Distinguish simulated interface states from real build results.

## Accessibility & Inclusion
Support keyboard navigation and visible focus, legible contrast in both themes, clear status text in addition to color, and scalable/resizable desktop layouts.

## Assumptions
Audience, workflow, scope, and positioning above are inferred from the attached product brief and confirmed plan because the session's structured interview did not return an answer. “Windows desktop” extends Impeccable's listed platform vocabulary, which has no desktop value.