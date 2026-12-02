# Known Issues and Limitations

**FFZ Sync v1.5.0-beta.20-diag.17**

Originally created and developed by **SnowmanDK**.

FFZ Sync is experimental software. This document describes known issues, technical limitations and functionality requiring further validation.

Active development by the original author has been discontinued. The issues described below remain available for future community development.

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

## 16. Planned diag.18 Improvements

**Status:** Not implemented

The following improvements were planned but were not completed:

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

**Status:** Confirmed defect — unresolved; manual workaround verified

**Priority:** Critical for reliable tracking on existing printers.

### Symptoms

- Live nozzle and extruder usage estimates may appear during printing, but completed jobs do not increase stored lifetime values.
- The diagnostic log repeatedly reports `nozzle_history_scan_blocked` with reason `no_assignment_coverage_or_unsupported_gcode`.
- History scans repeatedly report `candidates:1`, `assignment_coverage:0` and `newly_recorded:0`.
- Assigning all currently installed nozzles does not resolve missing historical assignment coverage.

### Root Cause

The diag.17 history scanner processes jobs chronologically. If an older job cannot be estimated or attributed to a physical nozzle, it stops rather than advancing its history checkpoint. This protects against silently losing uncredited jobs, but can block every subsequent job when the older job predates FFZ Sync tracking. Extruder usage registration can also be affected.

### Verified Workaround for a Clean Installation

**Warning:** This is a manual data-file edit, not a general repair procedure. Advancing a checkpoint skips earlier jobs. Only use this procedure when you can establish a reliable boundary between historical jobs that should not be credited and new jobs that should be tracked. Never advance past an eligible, uncredited job. If an existing checkpoint or usage records are present, seek assistance rather than overwriting them.

1. Ensure no print is running. Close Orca Slicer completely.
2. Back up the entire `%APPDATA%\OrcaSlicer\FFZ Sync\` directory to a separate location.
3. Retrieve Moonraker history in a browser using your printer's actual Moonraker base URL, for example `http://PRINTER_IP/server/history/list?limit=50&order=desc`. Use the actual Moonraker port if required. Retrieve additional history if necessary.
4. Identify the last relevant terminal job that ended before tracking began, ensuring no eligible uncredited jobs would be skipped. Record its exact `job_id` and numeric `end_time` (Unix timestamp in seconds). Do not use the start time, the current time or the first new print's end time.
5. Open `nozzle_registry.json` in the FFZ Sync data directory using a plain-text editor. Preserve all existing nozzle entries, assignments, service records and usage records.
6. Add the top-level `history_checkpoints` object if it is absent. The key must match the printer address used in the registry's assignment history. The following is the actual example from the test installation, not a universal configuration:

```json
{
  "history_checkpoints": {
    "192.168.1.8": {
      "last_processed_end_time": 1796122776.183595,
      "last_processed_job_id": "0000A0"
    }
  }
}
```

Merge this property into the existing JSON object; do not replace the entire file with this example. Substitute your own printer key, timestamp and job ID. Ensure valid JSON syntax, including commas between adjacent properties. Do not edit the extruder registry or pending transaction files as part of this workaround. If pending transaction files exist, seek assistance before editing.

7. Save the registry and restart Orca Slicer. Check the diagnostic log using ALL EVENTS if necessary. Verify that eligible completed jobs are registered, lifetime values increase appropriately and the checkpoint advances. If the warning persists or unexpected changes occur, close Orca Slicer and investigate before continuing; retain the backup.
8. Restart again and verify that the same job is not credited twice. Complete a new test print and confirm automatic registration without further manual edits.

### Validation on Creator 5 Pro — 2 December 2026

The historical checkpoint was set to job `0000A0`, the last completed job before the clean-install tracking test. Job `0000A1`, a four-color print, was then registered successfully. The nozzle and extruder lifetime increments agreed within rounding. A restart did not register the job again. A second identical print, `0000A2`, was registered automatically, and its final per-tool estimates matched the provisional estimates in the diagnostic log.

| Tool | Estimated usage per test print (hours) |
|---|---:|
| S1 | 0.018199 |
| S2 | 0.029568 |
| S3 | 0.020006 |
| S4 | 0.018300 |

These are G-code-based estimates, not measured physical operating hours. The test verifies the workaround for this configuration, not every possible history recovery scenario.

### Planned Improvement

Initialize a safe tracking boundary for new installations without crediting jobs that predate valid physical assignments. Preserve existing checkpoints and eligible uncredited jobs. Distinguish permanently unattributable historical jobs from recoverable failures, and suppress repeated identical warnings without concealing new failures. Add regression tests for clean installation with existing history, subsequent registration, restart recovery and duplicate prevention.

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