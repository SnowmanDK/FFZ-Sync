<p align="center">
  <img src="docs/images/ffz-sync-logo.svg" alt="FFZ Sync logo" width="320">
</p>

<h1 align="center">FFZ Sync</h1>
<p align="center"><strong>Flashforge Zmod Integration for Orca Slicer</strong></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPLv3-blue.svg" alt="GPLv3 license"></a>
  <img src="https://img.shields.io/badge/version-1.5.0--beta.20--diag.17-orange" alt="Version 1.5.0-beta.20-diag.17">
  <img src="https://img.shields.io/badge/status-experimental-orange" alt="Experimental status">
</p>

Originally created and developed by **SnowmanDK**.

## Overview

FFZ Sync is an independently developed Orca Slicer plugin for Zmod-enabled Flashforge 3D printers.

The project integrates AFC, Moonraker and Spoolman with Orca Slicer, providing automatic filament preset synchronization, physical component usage tracking and maintenance management.

FFZ Sync is designed to simplify daily printer operation while providing useful information about installed filament spools, physical nozzles and extruder maintenance.

## Screenshots

![FFZ Sync main control panel in dark theme](docs/images/main-panel-dark.png)

*FFZ Sync v1.5.0-beta.20-diag.17 running on a Flashforge Creator 5 Pro configuration.*

Additional screenshots: [Light theme](docs/images/main-panel-light.png) · [Settings](docs/images/settings.png) · [Nozzle Manager](docs/images/nozzle-manager.png) · [Extruder Manager](docs/images/extruder-manager.png) · [Diagnostics & Logs](docs/images/diagnostics.png).

The Extruder Manager screenshot illustrates the known maintenance baseline and automatic fan interval limitations in diag.17.

## Features

### Filament Synchronization

- Automatic filament preset synchronization using Auto Apply.
- Manual synchronization using Sync All Channels.
- AFC and Spoolman integration.
- Manufacturer-specific filament preset matching.
- Support for user and system filament presets.
- Generic material matching when appropriate.
- Protection of mixed filament channels.
- Synchronization on printer profile changes.
- Remaining filament weight and percentage.
- Quick access to spool editing.

### Nozzle Manager

- Individual physical nozzle identification.
- Configurable nozzle diameters.
- Manual assignment of physical nozzles to tool positions.
- Independent lifetime tracking for each physical nozzle.
- G-code-based usage estimates.
- Completed and interrupted print tracking when sufficient data is available.
- Live provisional nozzle usage estimates.
- Manual lifetime corrections.
- Configurable nozzle maintenance intervals.
- Independent service history.

### Extruder Manager

- Independent physical extruder usage tracking.
- Separate nozzle and extruder lifetime values.
- Manual entry of existing operating hours.
- Decimal input supporting both commas and periods.
- Component-specific maintenance tracking.

### Maintenance Manager

- Physical nozzle maintenance reminders.
- Extruder component maintenance reminders.
- Independent service records.
- Color-coded maintenance status.
- Cooling Fan maintenance.
- Heatsink Fan maintenance.
- Feed Motor Gear maintenance.
- Access to relevant maintenance guides.

### Diagnostics and Reliability

- Diagnostic logging with configurable log levels.
- API diagnostics.
- Moonraker connection monitoring.
- Spoolman connection monitoring.
- Print progress checkpoints.
- Automatic checkpoint cleanup.
- Protection of active and pending checkpoints.
- Protection against duplicate usage registration.
- Separate plugin configuration without modifying Orca Slicer's global configuration.

## Printer Compatibility

| Printer | Compatibility status |
|---|---|
| Flashforge Creator 5 Pro | Primary development and hardware testing platform |
| Flashforge Creator 5 | Expected compatibility; additional testing required |
| Flashforge Adventurer 5M | Experimental; model-specific testing required |
| Flashforge Adventurer 5M Pro | Experimental; model-specific testing required |
| Flashforge AD5X | Experimental; model-specific testing required |

Four-channel operation has been the primary development focus.

Modified eight-channel configurations remain experimental and are not officially supported.

Compatibility depends on the printer's Zmod configuration, available AFC interfaces and Moonraker functionality.

## Requirements

- Orca Slicer 2.5.0 or newer with Python plugin support.
- A compatible Zmod-enabled Flashforge printer.
- Moonraker access.
- Compatible AFC lane and spool information for filament synchronization.
- Spoolman 0.27.0 or newer for filament synchronization.
- Network connectivity between the computer, printer and Spoolman server.

The primary development environment was Windows with Orca Slicer 2.5.3 and a Flashforge Creator 5 Pro.

The exact minimum compatible Zmod version has not been fully established.

### Experimental Nozzle Manager-only mode

Spoolman is required for filament synchronization but is not necessarily required for physical nozzle management and Moonraker-based usage tracking.

Operation without Spoolman and operation on single-tool printers without AFC data remain experimental and require additional hardware verification.

## Installation

1. Download the WHL installation package from the [Releases](https://github.com/SnowmanDK/FFZ-Sync/releases) section.
2. Open the Orca Slicer plugin manager.
3. Install FFZ Sync using the downloaded WHL file.
4. Activate FFZ Sync for the appropriate printer profile.
5. Restart Orca Slicer if requested.
6. Select your Zmod-enabled Flashforge printer.
7. Open the FFZ Sync panel.
8. Configure the required connections and approve legitimate network permission requests.

Do not extract the WHL installation package.

If you previously installed OrcAFC or an older version of FFZ Sync, disable the old plugin before activating the new version.

Do not run multiple versions simultaneously.

## First-time Configuration

Configure the Spoolman URL in FFZ Sync settings.

Orca Slicer may request permission to access the printer or Spoolman server. These permissions are controlled by Orca Slicer.

FFZ Sync does not bypass Orca Slicer's permission system.

If permission verification is unsuccessful, use the available verification controls or reactivate the plugin if required by Orca Slicer.

Before enabling Auto Apply:

- Verify that the correct printer is selected.
- Verify Moonraker connectivity.
- Verify Spoolman connectivity.
- Check the detected AFC channels.
- Confirm that the assigned spools match the physically installed spools.
- Perform a manual synchronization.
- Verify the resulting Orca Slicer filament presets.

Always verify filament assignments before starting a print.

## Filament Preset Matching

FFZ Sync uses the following matching priority for manufacturer-specific filament presets:

1. Exact user preset.
2. Exact system preset.
3. Normalized user preset.
4. Normalized system preset.

Normalization accommodates supported naming variations, including hyphens.

If no manufacturer-specific match is available, generic presets of the same material type may be considered using the same priority.

Unknown materials must not silently fall back to PLA.

Mixed filament channels are protected from automatic replacement.

## Physical Component Tracking

FFZ Sync distinguishes between physical nozzles and physical extruders.

A nozzle can be moved between tool positions while retaining its own recorded lifetime.

Physical nozzle replacements and assignments must be managed manually. FFZ Sync cannot automatically identify which physical nozzle is installed.

Nozzle and extruder operating-hour estimates are recorded independently.

### Usage Estimation

Nozzle usage estimates are based on available G-code, Moonraker history and recorded physical component assignments.

The estimates represent nominal positive-extrusion motion time rather than measured hot-nozzle operating time.

Heating, idle time, acceleration, firmware behavior and real-time speed overrides are not fully represented.

Live usage estimates are provisional.

Interrupted or cancelled print jobs may be credited when sufficient valid checkpoint and G-code information is available.

Missing G-code, incomplete assignment history or unavailable checkpoints may prevent accurate usage registration.

## Maintenance Manager

The Maintenance Manager provides estimated maintenance information based on recorded component usage and configured service intervals.

Recording maintenance starts a new service interval for the relevant component or maintenance task.

Maintenance information must not be treated as a replacement for official Flashforge maintenance instructions.

### Existing Printer and Component Lifetime

Moonraker history may not contain the printer's complete operating lifetime.

Existing operating hours can be entered manually where supported.

Decimal input accepts both commas and periods.

For example:

- 274 hours and 57 minutes = 274.95 decimal hours.
- Both `274.95` and `274,95` represent the same value.
- `274.57` does not represent 274 hours and 57 minutes.

## Known Limitations

This release is experimental and has several known limitations.

- Automatic fan maintenance intervals require sufficient Moonraker history.
- A configurable printer commissioning date has not yet been implemented.
- Initial Feed Motor Gear maintenance calculations may not correctly reflect extruder operating hours accumulated before FFZ Sync was installed.
- Physical nozzle replacements cannot be detected automatically.
- G-code-based operating hours are estimates, not direct measurements.
- Missing historical information may affect usage calculations.
- Updating Orca Slicer channel swatch colors without modifying filament presets is not exposed by the inspected plugin API.
- Printer models other than the Creator 5 Pro require additional hardware testing.
- Experimental eight-channel configurations require further validation.

The planned diag.18 improvements were not implemented.

## Configuration and Data Storage

On Windows, FFZ Sync stores its configuration and tracking information separately from Orca Slicer's global configuration.

The plugin data directory is:

`%APPDATA%\OrcaSlicer\FFZ Sync\`

This directory may contain configuration, component registries, maintenance information and diagnostic checkpoints.

Back up important tracking and maintenance data before updating, uninstalling or replacing the plugin.

Automatic migration from older OrcAFC installations is not supported.

## Privacy and Diagnostic Information

Diagnostic information may include printer addresses, service addresses, printer filenames, spool information and component identifiers.

Always remove passwords, API keys, private network information and other sensitive information before sharing diagnostic logs publicly.

## Documentation

| Document | Description |
|---|---|
| [Installation Guide](docs/INSTALLATION.md) | Installation and initial configuration |
| [User Guide](docs/USER_GUIDE.md) | Daily operation, synchronization, component management and troubleshooting |
| [Development Guide](docs/DEVELOPMENT.md) | Source structure, regression tests and package building |
| [Development Roadmap](docs/ROADMAP.md) | Unfinished diag.18 work and possible future improvements |
| [Known Issues](KNOWN_ISSUES.md) | Current limitations and known defects |
| [Contributing](CONTRIBUTING.md) | Community contribution guidelines |
| [Version History](VERSIONS.md) | Development history and version changes |
| [License](LICENSE) | GNU General Public License v3.0 |

## Community

Use [Issues](https://github.com/SnowmanDK/FFZ-Sync/issues) to report bugs or submit feature requests.

Use [Discussions](https://github.com/SnowmanDK/FFZ-Sync/discussions) for general questions, community support, experiences and development discussions.

Community contributions, pull requests and independent forks are welcome under the project license.

## Project Status

**Experimental public beta**

Current version: **1.5.0-beta.20-diag.17**

Active development by the original author has been discontinued.

The project is being made publicly available so that the community can benefit from the existing functionality and potentially continue its development.

Future releases, bug fixes and technical support from the original author are not guaranteed.

## Disclaimer

FFZ Sync is an independent community project.

It is not officially affiliated with, endorsed by or supported by Flashforge, Orca Slicer, Zmod, Moonraker or Spoolman.

Use this experimental software at your own discretion.

Always verify filament assignments, component usage estimates and maintenance requirements.

Follow the printer manufacturer's official operating, maintenance and safety instructions.

## License and Attribution

Copyright © 2026 SnowmanDK.

FFZ Sync is licensed under the GNU General Public License v3.0 (GPL-3.0).

Originally created and developed by **SnowmanDK**.

FFZ Sync is intended to remain freely available to the community. Private and commercial use, modification and redistribution are permitted under the terms of the GPLv3.

Community contributions and further development are welcome.

Please preserve the original copyright notices and acknowledge the original developer.

See the [LICENSE](LICENSE) file for the full license terms.

---

**FFZ Sync — Created by SnowmanDK**