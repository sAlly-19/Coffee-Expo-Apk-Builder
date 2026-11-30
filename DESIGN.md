---
name: Coffe Expo Apk Builder
description: Dense, calm Windows workspace for preparing local Expo Android release builds.
colors:
  primary: "#e3b37e"
  primary-hover: "#ecc496"
  background: "#12171d"
  sidebar: "#12191e"
  topbar: "#131a20"
  surface: "#1a2127"
  surface-raised: "#1f282f"
  surface-hover: "#253038"
  input: "#141b21"
  console: "#10171c"
  project-banner: "#1c2824"
  border: "#263038"
  border-strong: "#33404a"
  text: "#f0eee9"
  text-secondary: "#a9b4ba"
  text-muted: "#77858c"
  success: "#74c9a1"
  warning: "#e3b37e"
  error: "#e58881"
  info: "#8cb2d4"
  light-background: "#eef2f0"
  light-sidebar: "#f6f8f7"
  light-surface: "#ffffff"
typography:
  display:
    fontFamily: "Segoe UI, sans-serif"
    fontSize: "19pt"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "0em"
  body:
    fontFamily: "Segoe UI, sans-serif"
    fontSize: "9.5pt"
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: "0em"
  code:
    fontFamily: "Cascadia Code, Consolas, monospace"
    fontSize: "8.5pt"
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: "0em"
rounded:
  sm: "7px"
  md: "8px"
  lg: "12px"
spacing:
  sm: "8px"
  md: "14px"
  lg: "26px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#1c150e"
    rounded: "{rounded.md}"
    padding: "8px 16px"
  panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.lg}"
    padding: "16px 18px"
  project-banner:
    backgroundColor: "{colors.project-banner}"
    textColor: "{colors.text}"
    rounded: "{rounded.lg}"
    padding: "15px 20px"
  status-chip:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.text-secondary}"
    rounded: "9px"
    padding: "2px 8px"
---

# Colors

**The Warm Signal Rule.** Amber (`#e3b37e`) carries the primary action, selected architecture, active navigation item, and active build stage. Green (`#74c9a1`) means ready, integral, or successful; red (`#e58881`) means incompatible, critical volume, or failed; blue (`#8cb2d4`) marks neutral diagnostic info. In light theme these roles shift to darker accessible values while preserving identical semantic mapping.

Dark surfaces form a restrained charcoal workspace (`#12171d` base, `#1a2127` cards, `#10171c` Gradle console). Light theme uses soft sage-gray surfaces (`#eef2f0`) with white cards (`#ffffff`) and accessible dark amber (`#9a5c1d`).

# Typography

**The Utility Rule.** Segoe UI is used for navigation, labels, and readable operating instructions. Cascadia Code (with Consolas fallback) is reserved for paths, process output, tabular timers, and diagnostic values.

# Shape

**The Quiet Container Rule.** Panels use `12px` corners, nested subpanels and segmented rails use `9px`, and controls use `8px`. Borders stay hairline (`1px`) and separate dense areas without visual noise.

# Spacing

**The Dense Workspace Rule.** Use an `8px` base rhythm, `14px` grid spacing, and `26px` page insets. Keep the persistent sidebar fixed at `232px` alongside the `50px` integrated frameless title bar.

# Components

**The Action Clarity Rule.** Primary buttons use the amber accent and carry the next consequential action. Architecture choices use custom radio indicators and vector icons. Feedback uses a non-blocking floating toast overlay (`ToastOverlay`) and custom `ConfirmDialog` modals without native browser/OS alerts.

# Layout

**The Persistent Workspace Rule.** Keep the left navigation (`Visão geral`, `Ambiente`, `Compilações`, `Histórico` with count badge, `Dispositivos`, `Configurações`), selected-project box, local-execution indicator, and discreet `Café - Sistemas & Softwares` footer visible while switching views. The Overview mirrors the four-state reference (`Configuração`, `Compilando`, `Falha`, `Concluído`) in a `7:4` column split.

# Motion

**The Feedback Rule.** Build and setup work run outside the UI thread. Use a `3px` progress bar (`ThinProgressBar`) and incremental log streaming, respecting the user's `Reduzir animações` preference.

# Avoid

- Do not use emoji, celebratory decoration, or marketing-style hero imagery.
- Do not hide required toolchain problems behind a single green success state.
- Do not use native generic confirmation dialogs where the app's custom dialog is available.
- Do not show `ProjectActiveBanner` or idle `Cancelar build` controls outside their appropriate states.
