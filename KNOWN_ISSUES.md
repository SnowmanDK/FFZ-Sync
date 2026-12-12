# Known Issues and Limitations

> **Development update (diag.25):** Automatic activity calculations use the previous 30 completed calendar days, including idle days. The current day is excluded. FFZ refreshes the calculation daily when Moonraker is reachable and sufficient history is available. If refresh fails, the last valid result is retained; manual intervals remain available. No lifetime-average fallback is used. The 90-day descriptions below refer to the released diag.20 baseline, not the current development implementation.


**FFZ Sync v1.5.0-beta.20-diag.20**

Originally created and developed by **SnowmanDK**.

FFZ Sync is experimental software. This document describes known issues, technical limitations and functionality requiring further validation.

Development by the original author continues on a low-activity basis as time permits. The issues below remain open for future work or community contributions.

---

## 1. Automatic Fan Maintenance Intervals

**Status:** Known limitation — unresolved

**Affected components:**
- Cooling Fan
- Heatsink Fan

Automatic maintenance intervals are based on average daily printer usage.

The intended interval calculation is:

| Average daily print time | Maintenance interval |
|---|---|
| Less than 5 hours | 9 months |
| 5 to less than 10 hours | 6 months |
| 10 hours or more | 3 months |

The current implementation relies on available Moonraker print history and requires at least 90 days of usable history for automatic interval calculation. During the clean-install test on the Creator 5 Pro, both automatic fan intervals were unavailable; manual intervals remained available.

Moonraker history may not cover the printer's complete operating lifetime. Consequently, the calculated average may not accurately represent actual printer usage.

A configurable printer commissioning date has not been implemented.

**Workaround:** Use a manually configured maintenance interval where available, and follow the manufacturer's maintenance recommendations.

**Planned improvement:** Support a user-defined commissioning date and calculate average daily usage using the printer's total operating hours when sufficient Moonraker history is unavailable.

---

## 2. Feed Motor Gear Maintenance Baseline

**Status:** Known issue — unresolved

The Feed Motor Gear maintenance interval is based on 3,000 operating hours.

For extruders that were already in use before FFZ Sync was installed, the initial maintenance calculation may not correctly reflect previously accumulated lifetime hours.

For example, an extruder with 1,000 existing operating hours should have consumed approximately 33.3% of its initial 3,000-hour maintenance interval, assuming no previous gear service.

The current implementation may not correctly represent this initial usage. In the clean-install test, entering 274.95 total printer hours and distributing them equally across four extruders produced 68.7375 lifetime hours per extruder, but the initial Feed Motor Gear usage since service remained zero.

**Workaround:** Consider the extruder's actual operating lifetime when determining whether maintenance is required. Do not rely exclusively on the displayed maintenance percentage.

**Planned improvement:** Establish an appropriate initial service baseline from the recorded extruder lifetime while preserving independent service records and manual lifetime corrections.

---

## 3. Incomplete Moonraker Print History

**Status:** External data limitation

Moonraker may not contain the printer's complete historical print data.

This can occur when:

- Zmod was installed after the printer was originally commissioned.
- Moonraker history was reset or deleted.
- Historical print records are unavailable.
- The printer was used before FFZ Sync was installed.

The printer's native Device Info operating hours may therefore differ significantly from the total print time available through Moonraker.

Users should consider manually entering existing operating hours where supported.

Future development should ensure that manually entered historical hours and subsequently tracked usage are not counted twice.

---

## 4. Decimal Operating Hours

**Status:** User input clarification

Operating-hour fields supporting decimal input accept both commas and periods as decimal separators.

Decimal hours are not the same as hours and minutes.

For example:

| Actual operating time | Correct decimal value |
|---|---|
| 1 hour 15 minutes | 1.25 |
| 1 hour 30 minutes | 1.50 |
| 1 hour 45 minutes | 1.75 |
| 274 hours 57 minutes | 274.95 |

Entering `274.57` does not represent 274 hours and 57 minutes.

This is not a calculation error in FFZ Sync, but clearer user-interface guidance would help prevent incorrect manual entries.

**Important:** Pressing Enter in the initial extruder setup saves the entered values immediately. Review the total and individual extruder estimates before pressing Enter.

---

## 5. Nozzle Usage Estimation Accuracy

**Status:** Technical limitation

FFZ Sync estimates nozzle usage from available G-code, print history and physical nozzle assignments.

These values are not direct measurements of physical nozzle wear or total time at operating temperature.

The estimates may not fully account for:

- Acceleration and deceleration.
- Firmware motion planning.
- Real-time speed overrides.
- Heating and cooling periods.
- Idle time.
- Firmware macros.
- Material-specific nozzle wear.
- Abrasive filament usage.

Two nozzles with identical recorded operating hours may have significantly different levels of physical wear.

Maintenance reminders should therefore be treated as guidance rather than definitive measurements of component condition.

---

## 6. Interrupted and Cancelled Prints

**Status:** Data-dependent limitation

FFZ Sync can estimate usage from interrupted or cancelled prints when sufficient valid checkpoint and G-code information is available.

Accurate registration cannot be guaranteed in every situation.

Potential limitations include:

- Missing progress checkpoints.
- Unexpected printer shutdowns.
- Network interruptions.
- Missing historical G-code.
- Incomplete physical nozzle assignment history.
- FFZ Sync or Orca Slicer not running during the relevant observation period.

The reported G-code file position may be ahead of physically executed motion.

Live usage estimates are provisional and must not be interpreted as confirmed physical operating time.

---

## 7. Physical Nozzle Replacement Detection

**Status:** Design limitation

FFZ Sync cannot automatically identify which physical nozzle is installed in a tool position.

Users must manually update physical nozzle assignments whenever a nozzle is:

- Replaced.
- Removed.
- Reinstalled.
- Moved to another tool position.

Incorrect assignments may result in usage being attributed to the wrong physical nozzle.

This is particularly important on multi-tool printers such as the Flashforge Creator 5 and Creator 5 Pro.

---

## 8. Printer Compatibility

**Status:** Additional hardware testing required

The Flashforge Creator 5 Pro was the primary development and hardware testing platform.

| Printer | Validation status |
|---|---|
| Creator 5 Pro | Primary tested platform |
| Creator 5 | Expected compatibility; additional testing required |
| Adventurer 5M | Experimental |
| Adventurer 5M Pro | Experimental |
| AD5X | Experimental |

Compatibility with a particular printer depends on its Zmod configuration, available AFC interfaces and Moonraker functionality.

Support for additional printer models should not be considered fully verified until model-specific testing has been completed.

---

## 9. Experimental Eight-Channel Configurations

**Status:** Experimental

FFZ Sync primarily targets configurations with up to four filament channels.

Modified eight-channel configurations have not been fully validated.

Potential limitations include:

- Channel detection.
- Filament preset mapping.
- Physical component assignments.
- Usage tracking.
- User-interface layout.
- Maintenance calculations.

Eight-channel operation should not be considered officially supported.

---

## 10. Orca Slicer Filament Swatch Colors

**Status:** Plugin API limitation

The inspected Orca Slicer plugin API does not expose a supported method for independently updating filament channel swatch colors without modifying filament presets.

Consequently, the displayed Orca Slicer filament color may not always match the physical filament color reported by Spoolman.

FFZ Sync displays the filament color reported by Spoolman, but cannot independently synchronize the Orca Slicer channel color through the inspected API. This is an Orca Slicer plugin API limitation, not an FFZ Sync synchronization defect.

**Workaround:** Set the channel swatch color manually in Orca Slicer and verify physical filament assignments before starting a print.

---

## 11. Filament Preset Availability

**Status:** Expected behavior

FFZ Sync depends on compatible filament presets being available in Orca Slicer.

If an appropriate manufacturer-specific or generic material preset cannot be found, synchronization may be skipped for the affected channel.

Unknown materials must not silently fall back to PLA.

Users may need to create or install an appropriate filament preset manually.

Mixed filament channels are intentionally protected from automatic replacement.

---

## 12. Network Permissions

**Status:** Orca Slicer dependency

Network access permissions are controlled by Orca Slicer.

Depending on the Orca Slicer version and configuration, permission requests may appear when accessing a printer or Spoolman server.

In some circumstances, plugin reactivation may be required to complete permission verification.

FFZ Sync does not bypass Orca Slicer's permission system.

---

## 13. Network Connectivity

**Status:** External dependency

FFZ Sync requires reliable network communication with the relevant services.

Temporary connection failures may affect:

- Filament synchronization.
- Spoolman information.
- Printer status updates.
- Live usage estimates.
- Progress checkpoint collection.
- Maintenance information.

Users should verify Moonraker and Spoolman connectivity before investigating potential plugin defects.

---

## 14. Operation Without Spoolman

**Status:** Experimental

Spoolman is optional for physical component management. The clean-install test on the Creator 5 Pro confirmed that nozzle registration, assignment, maintenance configuration and initial extruder setup are available without Spoolman.

Filament synchronization requires Spoolman 0.27.1 or newer, including support for custom filament types. Without Spoolman, filament synchronization controls are unavailable.

End-to-end usage tracking without Spoolman and operation on single-tool printers without AFC data still require further hardware validation. The two completed four-tool tracking tests described below were performed after Spoolman was configured.

---

## 15. Plugin Updates and Existing Data

**Status:** Precaution

Different FFZ Sync package versions may appear as separate entries in the Orca Slicer plugin manager.

Do not run multiple FFZ Sync versions simultaneously.

Do not run OrcAFC and FFZ Sync simultaneously.

Before updating, uninstalling or replacing the plugin, back up the FFZ Sync data directory.

On Windows, the data directory is located at:

`%APPDATA%\OrcaSlicer\FFZ Sync\`

Automatic migration from older OrcAFC installations is not supported.

---

## 16. Remaining Maintenance Improvements

**Status:** Deferred — not included in diag.20

The following maintenance improvements were originally planned for diag.18 but remain outstanding:

- User-configurable printer commissioning date.
- Improved automatic fan maintenance interval calculation.
- Historical printer lifetime integration.
- Protection against double-counting manually entered and subsequently tracked printer hours.
- Correct initial Feed Motor Gear maintenance baseline.
- Improved distinction between component lifetime, usage since service and usage since tracking began.
- Additional regression tests for maintenance calculations and independent service records.
- Clearer guidance for decimal operating-hour input.

These improvements remain potential tasks for future community development.

---

## 17. Historical Job Blocks New Component Usage Registration

**Status:** Fixed for clean installations in diag.18 — verified on Creator 5 Pro

### Original symptoms

In diag.17, the history scanner could stop at an older job that predated FFZ Sync tracking or lacked sufficient physical nozzle assignment history. The scanner then failed to advance its history checkpoint, which could prevent subsequent completed jobs from being registered.

Typical diagnostic messages included:

- `nozzle_history_scan_blocked` with reason `no_assignment_coverage_or_unsupported_gcode`.
- History scans reporting `candidates:1`, `assignment_coverage:0` and `newly_recorded:0`.

### Fix and validation

The first-install history baseline handling was corrected in diag.18. On a clean installation, FFZ Sync now establishes a safe history baseline instead of allowing older, pre-tracking jobs to block the scanner.

The fix was tested on a Flashforge Creator 5 Pro using a clean FFZ Sync installation:

1. The initial history baseline was established automatically at job `0000A3`.
2. The subsequent completed job `0000A4` was detected and its component usage was registered.
3. The test confirmed that the new job was not blocked by older history.

This confirms the first-install baseline fix for the tested Creator 5 Pro configuration. It does not imply that every legacy installation with an already-existing blocked or manually edited checkpoint is automatically repaired.

### Existing installations

If an installation still reports a blocked history scan, do not manually advance or overwrite its checkpoint. Preserve the FFZ Sync data directory and diagnostic log so the existing checkpoint and assignment history can be examined safely. The old manual checkpoint-edit workaround is no longer the recommended procedure.

### Remaining validation

Additional regression coverage and testing on other supported printer configurations remain useful. The verified clean-install fix should not be confused with a general repair or migration tool for damaged or inconsistent historical data.

---

## 18. Spoolman Test Connection Reports a False Failure

**Status:** Confirmed defect — unresolved

During clean installation, the following procedure successfully enabled Spoolman integration: enter the URL, click **Save URL**, approve the Orca Slicer network permission request, then click **Verify URL**. Filament information was retrieved successfully.

However, **Test Connection** continued to report:

> Connection failed: Spoolman host requires plugin reactivation and network approval

The message persisted after restarting Orca Slicer, despite working spool retrieval, manual synchronization, Auto Apply and spool weight editing.

![False Test Connection failure](docs/images/spoolman-test-connection-failed.png)

![False failure after restart](docs/images/spoolman-test-connection-failed-after-restart.png)

**Workaround:** Use Save URL and Verify URL for setup. Confirm actual connectivity by checking current spool information and a known spool assignment change. Test Connection is not required for successful setup. Do not ignore genuine connection failures when spool retrieval also fails, and do not bypass Orca Slicer's permission system.

**Planned improvement:** Investigate the discrepancy between the connection test and the working Spoolman communication path. The exact underlying cause has not been established.

---

## Reporting Additional Issues

Use the GitHub Issues section to report reproducible problems.

Please include:

- FFZ Sync version.
- Printer model.
- Orca Slicer version.
- Zmod version.
- Spoolman version, if applicable.
- Operating system.
- Steps to reproduce the problem.
- Relevant screenshots and diagnostic logs.

Remove passwords, API keys, private network information and other sensitive information before submitting diagnostic data.

## Important Notice

FFZ Sync maintenance calculations and operating-hour estimates must not replace official Flashforge maintenance instructions or physical inspection of printer components.

The absence of a maintenance warning does not guarantee that a component is in good condition.

Future bug fixes, releases and technical support from the original author are not guaranteed.

Community contributions are welcome under the terms of the GNU General Public License v3.0.

---

Copyright © 2026 SnowmanDK.

Originally created and developed by SnowmanDK.