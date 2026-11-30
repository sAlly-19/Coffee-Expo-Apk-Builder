# Main Window

## Surface
Windows desktop application window. Mode: Operate.

## Audience and task
An Expo developer chooses a project, verifies local Android readiness, configures a release APK build, follows its progress, and recovers from a failure without leaving the app. Real project configuration and process output are the product evidence. Demo states must be labeled as simulated.

## Constraints
Use Python and PySide6. Keep the app independent from the Ciborgue repository. First real validation is the existing Ciborgue Expo SDK 57 Android project. Do not run tests against external SDK/JDK installs or compile an APK in this delivery; all SDKs, caches, logs, preferences, and APKs belong on C:. No EAS, Android Studio, production-key management, Play Store publication, or iOS builds.

## Direction contract
THESIS: This is a working local build console that keeps diagnosis, configuration, and the current build visible together; it refuses to imply success from simulated progress or stale APKs.
OWN-WORLD: Inherit the approved dark, compact reference with charcoal surfaces (`#12171d` / `#1a2127`) and amber (`#e3b37e`) for active build work, green (`#74c9a1`) for verified success, red (`#e58881`) for failure, and blue (`#8cb2d4`) for neutral information. Offer an accessible light theme using the same semantic roles. Use restrained borders, compact density, readable system typography, and crisp QPainter vector icons.
STORY: The user selects a project, sees prerequisite status and its source paths, chooses architecture, starts or cancels a build, reads actionable output, then validates and exports a real artifact or selects an authorized device for installation.
FIRST VIEWPORT: Follow the user's four-state reference image closely. Integrated frameless `50px` title bar (`Workspace / Compilação Android`, dynamic `BUILD LOCAL` / `MODO SIMULADO` pill, compact theme toggle, `— □ ✕` controls) paired with a `232px` six-item sidebar (`Visão geral`, `Ambiente`, `Compilações`, `Histórico`, `Dispositivos`, `Configurações`), `PROJETO SELECIONADO` card, and `Café - Sistemas & Softwares` footer. In Overview, show dynamic state eyebrow/title/subtitle, segmented 4-state pill rail, state-specific hero banner (`ProjectActiveBanner` only in state 01, `StateHeroBanner` in states 02–04), and `7:4` grid.
FORM: Frameless Windows desktop workspace following the exact 4-state reference composition (`01 Configuração`, `02 Compilando`, `03 Falha`, `04 Concluído`). Seed: none (pinned).
FINISH: unreviewed and undocumented is unfinished; this build ends with automated tests, visual screenshot comparison across dark/light themes and viewports, and updated DESIGN.md.
