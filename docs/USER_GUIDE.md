# FFZ Sync — User Guide

**Version: 1.5.0-beta.20-diag.17**

Originally created and developed by **SnowmanDK**.

## 1. Introduction

FFZ Sync integrates Zmod-enabled Flashforge printers with Orca Slicer, Moonraker and Spoolman.

Its primary functions are:

- Filament preset synchronization.
- Installed filament information.
- Physical nozzle management.
- Nozzle and extruder usage tracking.
- Component maintenance management.
- Diagnostics and troubleshooting.

This guide assumes that FFZ Sync has already been installed and configured.

For installation instructions, see the [Installation Guide](INSTALLATION.md).

For current limitations, see [Known Issues](../KNOWN_ISSUES.md).

## 2. FFZ Sync Control Panel

The main control panel provides access to filament information, synchronization controls, component management and diagnostic information.

![FFZ Sync control panel in dark theme](images/main-panel-dark.png)

*FFZ Sync diag.17 running on a Creator 5 Pro in Orca Slicer.*

[View the control panel in light theme](images/main-panel-light.png).

The available information depends on the connected printer, its configuration and the availability of Moonraker and Spoolman.

### Active Filament Channels

Each detected filament channel may display:

- Physical tool or channel position.
- Assigned filament spool.
- Filament manufacturer.
- Filament name and material.
- Filament color.
- Remaining filament weight.
- Remaining filament percentage.
- Corresponding Orca Slicer filament preset.
- Physical nozzle information.

On the Creator 5 Pro, the four physical tool positions are identified as S1, S2, S3 and S4.

The corresponding AFC lanes are normally identified as E0, E1, E2 and E3.

Always verify that the displayed spool assignments correspond to the physically installed spools.

## 3. Spoolman Integration

Spoolman provides information about registered filament spools.

FFZ Sync retrieves spool information using the spool IDs reported by the printer's AFC interface.

### Remaining Filament

The remaining filament weight and percentage are based on information supplied by Spoolman.

The accuracy of this information depends on:

- Correct initial spool weight.
- Correct spool assignments.
- Accurate filament consumption reporting.
- Correct Spoolman configuration.

FFZ Sync cannot independently measure the actual remaining filament on a spool.

### Changing a Filament Spool

When replacing a spool:

1. Install the new physical spool.
2. Update the spool assignment using the printer's AFC interface or Fluidd.
3. Verify that the correct spool is registered in Spoolman.
4. Allow FFZ Sync to retrieve the updated information.
5. Verify the resulting filament preset in Orca Slicer.

If Auto Apply is enabled, FFZ Sync can automatically apply an appropriate filament preset.

Otherwise, use **Sync All Channels**.

Incorrect spool assignments can result in incorrect filament information and consumption being attributed to the wrong spool.

### Edit Spool

The Edit Spool control provides quick access to the corresponding spool in Spoolman.

Use this function when you need to review or correct spool information.

## 4. Manual Filament Synchronization

The **Sync All Channels** function performs a manual reconciliation between the detected filament spools and Orca Slicer's filament presets.

Use manual synchronization:

- After initial installation.
- After changing multiple spools.
- After creating or modifying filament presets.
- After changing printer profiles.
- When Auto Apply is disabled.
- When investigating synchronization problems.

FFZ Sync attempts to update only the channels requiring an appropriate preset change.

Channels without a suitable matching preset may be skipped.

Always verify the selected presets before slicing or printing.

## 5. Automatic Filament Synchronization

### Auto Apply

Auto Apply monitors filament information and automatically applies appropriate filament preset changes.

When enabled, FFZ Sync establishes a baseline and monitors subsequent changes.

The automatic polling interval can be configured in Settings.

### Recommended Usage

Enable Auto Apply only after confirming that manual synchronization works correctly.

If you are creating, renaming or testing filament presets, temporarily disabling Auto Apply may make troubleshooting easier.

### Sync on Printer Profile Change

When this option and Auto Apply are enabled, FFZ Sync can perform a reconciliation after detecting a change to the selected Orca Slicer printer profile.

This helps restore appropriate filament selections when switching between compatible printer profiles.

A printer profile change does not automatically identify a physical nozzle replacement.

Physical component assignments must still be maintained manually.

## 6. Filament Preset Matching

FFZ Sync attempts to match filament information from Spoolman with available Orca Slicer filament presets.

### Matching Priority

Manufacturer-specific filament presets are evaluated in the following order:

1. Exact user preset.
2. Exact system preset.
3. Normalized user preset.
4. Normalized system preset.

Normalization accommodates supported naming variations, including differences involving hyphens.

If no manufacturer-specific match is available, FFZ Sync may consider generic presets of the same material type using the same matching priority.

### Example

If Spoolman reports:

- Manufacturer: eSUN
- Filament: PLA-HS

FFZ Sync attempts to locate a corresponding eSUN PLA-HS preset.

If an appropriate manufacturer-specific preset is unavailable, a compatible generic material preset may be considered.

### User and System Presets

An exact user preset has priority over an exact system preset.

However, an exact system preset has priority over a user preset that only matches after normalization.

### Unsupported Materials

Unknown materials must not silently fall back to PLA.

If no suitable preset exists, the affected channel may be skipped.

Create or install an appropriate Orca Slicer filament preset before attempting synchronization again.

### Mixed Filament Channels

Mixed filament channels are intentionally protected from automatic replacement.

This prevents FFZ Sync from unintentionally overwriting manually configured mixed filament selections.

A skipped mixed channel is not necessarily an error.

## 7. Physical Nozzle Manager

The Nozzle Manager maintains a registry of individual physical nozzles.

![Physical Nozzle Manager](images/nozzle-manager.png)

*Physical nozzle registry and individual maintenance reminders, grouped by nozzle diameter.*

A physical nozzle has its own identity and recorded lifetime, independently of the tool position in which it is installed.

### Creating a Physical Nozzle

Create a separate registry entry for each nozzle you want to track.

Where applicable, specify:

- A recognizable nozzle name.
- Nozzle diameter.
- Existing accumulated operating hours.
- Maintenance interval.

Use unique names to distinguish physically different nozzles of the same diameter.

For example:

| Physical nozzle | Diameter |
|---|---|
| Nozzle A | 0.4 mm |
| Nozzle B | 0.4 mm |
| Nozzle C | 0.6 mm |
| Nozzle D | 0.25 mm |

These names are examples only.

### Assigning Nozzles

Assign each installed physical nozzle to its actual tool position.

For example:

| Tool position | Assigned nozzle |
|---|---|
| S1 | Nozzle A |
| S2 | Nozzle B |
| S3 | Nozzle C |
| S4 | Nozzle D |

Correct assignments are essential for meaningful usage tracking.

### Moving a Nozzle

If Nozzle A is moved from S1 to S3, update its assignment accordingly.

Its previously accumulated operating hours remain associated with Nozzle A.

Do not create a new physical nozzle entry simply because an existing nozzle has been moved.

### Replacing a Nozzle

When installing a new physical nozzle:

1. Create a new nozzle entry.
2. Enter its existing lifetime, normally zero for an unused nozzle.
3. Assign it to the correct tool position.
4. Verify the updated assignment.

Retain the old nozzle entry if the nozzle may be reinstalled later.

### Reinstalling a Used Nozzle

Select the existing physical nozzle entry and assign it to the correct tool position.

Its previously recorded lifetime should remain associated with that nozzle.

### Edit Nozzle

The Edit Nozzle control provides quick access to the relevant nozzle configuration.

Use it to review or correct physical nozzle information.

### Important Limitation

FFZ Sync cannot automatically detect which physical nozzle is installed.

The user is responsible for recording all physical nozzle replacements, movements and reinstallation.

Incorrect assignments can result in usage being credited to the wrong nozzle.

## 8. Nozzle Usage Tracking

FFZ Sync estimates nozzle usage using available G-code, Moonraker print history and physical nozzle assignment information.

### What Is Measured?

The recorded nozzle hours are estimates of nominal positive-extrusion motion time.

They are not direct measurements of:

- Total time at operating temperature.
- Physical nozzle wear.
- Heating time.
- Printer power-on time.
- Total print duration.

Acceleration, firmware motion planning and real-time speed overrides are not fully represented.

### Completed Prints

Completed print jobs may contribute to the accumulated lifetime of the physical nozzles used during the job.

Successful registration depends on sufficient G-code and valid physical nozzle assignment information.

### Multi-tool Prints

When sufficient information is available, usage can be attributed separately to the physical nozzles involved in a multi-tool print.

A nozzle that is not used for extrusion should not receive the entire print duration as nozzle usage.

### Live Usage Estimates

During active printing, FFZ Sync may display provisional nozzle usage estimates.

These estimates can change as the print progresses.

Live estimates are not final confirmed usage records and may differ from the final recorded values.

### Interrupted and Cancelled Prints

Interrupted or cancelled print jobs may contribute to usage tracking when sufficient valid checkpoint and G-code information is available.

Usage registration is not guaranteed for every interrupted job.

Missing checkpoints, unavailable G-code or incomplete physical component assignment history may prevent registration.

### Printing While Orca Slicer Is Closed

FFZ Sync cannot collect new live progress observations while Orca Slicer is closed.

Completed jobs may be recovered later from Moonraker history when the required information remains available.

Recovery of interrupted jobs depends on the availability of previously recorded checkpoints.

For the most complete tracking information, keep Orca Slicer and FFZ Sync running and connected during printing.

### Manual Corrections

Recorded nozzle lifetime can be corrected manually when necessary.

Use manual corrections carefully, as changes to lifetime values can also affect maintenance calculations.

## 9. Extruder Manager

Extruder tracking is separate from physical nozzle tracking.

![Extruder Manager](images/extruder-manager.png)

*Physical extruder assignments, lifetime and independent maintenance tasks. This diag.17 screenshot also illustrates the known initial gear baseline and automatic fan interval limitations described in section 12.*

Replacing a nozzle does not replace the physical extruder.

### Physical Extruder Lifetime

The extruder lifetime represents the accumulated usage recorded or estimated for that physical extruder.

Existing operating hours can be entered manually.

A printer's total operating time should not automatically be assigned in full to every individual extruder.

Different extruders may have substantially different usage histories.

### Existing Printer Operating Hours

Moonraker history may not contain the printer's complete lifetime.

The native printer Device Info may provide a more complete total operating time.

Use this information as a reference when estimating historical extruder usage.

Where a total estimate is distributed between extruders, review the individual values before accepting them.

The distribution is an estimate, not a reconstruction of actual historical extruder activity.

### Decimal Input

Applicable operating-hour fields accept both commas and periods as decimal separators.

To convert hours and minutes into decimal hours:

Decimal hours = Hours + Minutes / 60

| Hours and minutes | Decimal hours |
|---|---|
| 30 minutes | 0.50 |
| 1h 15m | 1.25 |
| 1h 30m | 1.50 |
| 1h 45m | 1.75 |
| 10h 6m | 10.10 |
| 274h 57m | 274.95 |

Both `274.95` and `274,95` represent the same decimal value.

Do not enter `274.57` to represent 274 hours and 57 minutes.

## 10. Maintenance Manager

The Maintenance Manager provides maintenance reminders and service information for physical printer components.

Its purpose is to assist with preventive maintenance.

It does not replace official Flashforge maintenance instructions or physical inspection.

### Understanding Maintenance Information

The following values represent different concepts:

| Value | Meaning |
|---|---|
| Lifetime | Total recorded or estimated component usage |
| Tracking usage | Usage recorded since FFZ Sync began tracking |
| Since service | Usage or elapsed time since the relevant service baseline |
| Maintenance interval | Configured period between maintenance operations |
| Maintenance status | Progress toward the configured maintenance interval |

These values should not be assumed to be interchangeable.

The current release has known limitations affecting certain initial service baselines.

### Maintenance Status Colors

The Maintenance Manager uses color-coded indications to help identify components approaching or exceeding their configured maintenance intervals.

Always consider the displayed values and the actual physical condition of the component.

A component may require maintenance even if its configured interval has not been reached.

### Recording Maintenance

Record maintenance only after the relevant physical maintenance operation has been performed.

A service record should represent the completion of a particular maintenance task.

Recording service is intended to begin a new maintenance interval without resetting the component's total lifetime.

Different maintenance tasks should retain independent service records.

Do not reset component lifetime merely to remove a maintenance warning.

## 11. Nozzle Maintenance

Physical nozzles may have configurable maintenance intervals.

These intervals are intended as reminders to inspect or service the nozzle.

A configured interval of zero disables the corresponding nozzle maintenance reminder.

Actual nozzle wear depends on several factors, including:

- Filament material.
- Abrasive additives.
- Printing temperature.
- Extrusion conditions.
- Nozzle material.
- Physical damage or contamination.

A nozzle may require replacement before its configured maintenance interval has been reached.

## 12. Extruder Component Maintenance

The Maintenance Manager includes maintenance information for extruder-related components.

### Cooling Fan

Cooling Fan maintenance is based on a time interval.

Automatic interval calculation depends on sufficient printer usage history.

Inspect and maintain the fan according to the manufacturer's recommendations.

### Heatsink Fan

Heatsink Fan maintenance is also based on a time interval.

Its maintenance history should be treated independently of the Cooling Fan.

### Automatic Fan Maintenance Intervals

The automatic interval calculation uses average daily printer usage.

| Average daily print time | Maintenance interval |
|---|---|
| Less than 5 hours | 9 months |
| 5 to less than 10 hours | 6 months |
| 10 hours or more | 3 months |

In diag.17, automatic calculation depends on sufficient usable Moonraker history.

A configurable printer commissioning date has not yet been implemented.

If the available history is insufficient, use a manual maintenance interval where available and follow official maintenance recommendations.

### Feed Motor Gear

The Feed Motor Gear maintenance interval is based on 3,000 operating hours.

This interval is a maintenance reminder, not a guarantee of component lifetime.

**Known issue in diag.17:** Previously accumulated extruder lifetime may not be correctly reflected in the initial Feed Motor Gear service baseline.

For example, an extruder with 1,000 existing operating hours should already have consumed approximately one-third of its initial 3,000-hour maintenance interval if no previous gear service has been performed.

The current implementation may not display this correctly.

Always consider the actual component history before relying on the maintenance percentage.

See [Known Issues](../KNOWN_ISSUES.md) for additional information.

### Maintenance Guides

The Maintenance Manager provides access to relevant maintenance guide links where available.

Use **Copy Guide Link** to copy the corresponding guide address.

Always verify that the maintenance instructions apply to your exact printer model and component.

## 13. Settings

FFZ Sync settings provide access to configuration options for synchronization, component management and diagnostics.

![FFZ Sync settings](images/settings.png)

*Synchronization, Spoolman, refresh interval, low-stock threshold, display and diagnostic settings. The private server address has been obscured.*

Depending on the available configuration, these may include:

- Spoolman URL.
- Network permission verification.
- Auto Apply.
- Automatic polling interval.
- Synchronization on printer profile changes.
- Physical nozzle management.
- Extruder tracking.
- Maintenance intervals.
- Diagnostic log levels.
- Checkpoint retention settings.

Save changes using the relevant controls.

After changing important settings, verify that the expected configuration has been retained.

## 14. Diagnostics & Logs

The Diagnostics & Logs section helps investigate communication, synchronization and usage tracking problems.

![FFZ Sync diagnostics and logs](images/diagnostics.png)

*Debug Log alongside the read-only Orca preset API diagnostic panel.*

### Debug Log

The debug log may contain information about:

- Plugin initialization.
- Network connection failures.
- Restored network connections.
- Spoolman information.
- Filament preset matching.
- Manual synchronization.
- Automatic synchronization.
- Usage tracking.
- Maintenance information.
- Checkpoint management.

### Log Levels

FFZ Sync provides configurable logging levels.

| Log level | Purpose |
|---|---|
| ERROR ONLY | Significant errors |
| WARN & ERROR | Warnings and errors |
| ALL EVENTS | Detailed diagnostic information |

Use ALL EVENTS when investigating a reproducible problem.

For ordinary daily operation, a less verbose logging level may be preferable.

### Clear Log

Use Clear Log to clear the displayed diagnostic log when starting a new troubleshooting session.

Do not assume that clearing the displayed log also removes persisted diagnostic files or tracking data.

### API Diagnostics

API diagnostics can help identify problems involving communication with the printer, Moonraker or Spoolman.

Use the diagnostic information to determine which service is failing before changing unrelated settings.

## 15. Checkpoint Management

FFZ Sync may save print progress observations to support usage estimation and recovery.

These checkpoints are particularly relevant to interrupted or cancelled print jobs.

### Automatic Cleanup

Checkpoint cleanup helps prevent unnecessary accumulation of old diagnostic files.

Retention settings can be configured where available.

Active and pending checkpoints are intended to remain protected from automatic cleanup.

### Clean Up Now

Use the manual cleanup function when you want to apply the configured retention policy immediately.

Do not manually delete active or pending tracking files while a print is running.

### Privacy

Checkpoint files may contain printer filenames, timestamps, component identifiers and other diagnostic information.

Review their contents before sharing them publicly.

## 16. Recommended Daily Workflow

### Before Printing

1. Verify that the correct Orca Slicer printer profile is selected.
2. Verify the physical filament spools.
3. Verify the AFC and Spoolman assignments.
4. Verify the selected Orca Slicer filament presets.
5. Verify physical nozzle assignments.
6. Review any relevant maintenance warnings.
7. Slice and print using the appropriate printer configuration.

### During Printing

- Keep FFZ Sync connected when practical.
- Treat live usage estimates as provisional.
- Avoid changing physical component assignments during an active print unless the actual hardware configuration requires it.

### After Printing

- Allow FFZ Sync to process the completed job.
- Review component usage information when necessary.
- Investigate warnings if usage appears to be missing or incorrectly assigned.

### After Changing a Spool

- Update the spool assignment.
- Verify Spoolman information.
- Confirm the selected filament preset.

### After Changing a Nozzle

- Update the physical nozzle assignment.
- Verify the nozzle diameter and selected printer profile.
- Preserve the existing lifetime of previously used physical nozzles.

### After Performing Maintenance

- Record the relevant maintenance task.
- Verify that the appropriate service information has been updated.
- Preserve unrelated service records and component lifetime values.

## 17. Data Backup

FFZ Sync stores its settings and tracking information separately from Orca Slicer's global configuration.

On Windows, the data directory is:

`%APPDATA%\OrcaSlicer\FFZ Sync\`

Regularly back up this directory, especially before:

- Updating FFZ Sync.
- Removing the plugin.
- Reinstalling Orca Slicer.
- Reinstalling Windows.
- Making significant manual corrections to component lifetime values.

The WHL installation package does not contain your accumulated personal tracking data.

## 18. Troubleshooting

| Problem | Recommended action |
|---|---|
| Incorrect spool displayed | Verify AFC and Spoolman assignments |
| Incorrect filament preset | Check manufacturer, material and available Orca presets |
| Mixed channel not updated | Verify whether mixed-channel protection applies |
| Auto Apply not working | Check settings, connectivity and diagnostic logs |
| Missing nozzle hours | Check assignment history, G-code availability and checkpoints |
| Incorrect extruder lifetime | Review historical estimates and manual input |
| Fan interval unavailable | Check available Moonraker history and manual interval options |
| Incorrect Feed Motor Gear status | Review the known initial baseline issue |
| Network errors | Verify service availability and Orca network permissions |
| Excessive diagnostic messages | Select a less verbose logging level |

For installation-related problems, see the [Installation Guide](INSTALLATION.md).

For unresolved technical limitations, see [Known Issues](../KNOWN_ISSUES.md).

## 19. Community Support

Use GitHub Discussions for:

- General questions.
- Configuration assistance.
- Printer compatibility experiences.
- Community troubleshooting.
- Development discussions.

https://github.com/SnowmanDK/FFZ-Sync/discussions

Use GitHub Issues for reproducible bugs and feature requests.

https://github.com/SnowmanDK/FFZ-Sync/issues

Remove passwords, API keys, private network information and other sensitive information before submitting diagnostic logs.

Active development by the original author has been discontinued.

Future updates, bug fixes and technical support are not guaranteed.

## 20. Important Disclaimer

FFZ Sync is experimental software.

Filament information, operating-hour estimates and maintenance reminders must be verified by the user.

FFZ Sync cannot guarantee the physical condition of printer components.

Always follow official Flashforge operating, maintenance and safety instructions.

## 21. License and Attribution

FFZ Sync is licensed under the GNU General Public License v3.0.

See the [LICENSE](../LICENSE) file for the complete license terms.

Copyright © 2026 SnowmanDK.

Originally created and developed by **SnowmanDK**.

---

**FFZ Sync — Created by SnowmanDK**