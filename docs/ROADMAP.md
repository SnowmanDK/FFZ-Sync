# FFZ Sync — Development Roadmap

> **Development update (diag.25):** Automatic activity calculations use the previous 30 completed calendar days, including idle days. The current day is excluded. FFZ refreshes the calculation daily when Moonraker is reachable and sufficient history is available. If refresh fails, the last valid result is retained; manual intervals remain available. No lifetime-average fallback is used. The 90-day descriptions below refer to the released diag.20 baseline, not the current development implementation.


**Current version: 1.5.0-beta.20-diag.20**

Originally created and developed by **SnowmanDK**.

## 1. Project Status

Development by the original author continues on a low-activity basis as time permits. There is no fixed release schedule, and response times or future support cannot be guaranteed.

FFZ Sync is being released as an open-source project under the GNU General Public License v3.0, allowing the community to maintain, improve and continue its development.

The current experimental development build is:

**v1.5.0-beta.20-diag.20**

Diag.18 and diag.19 were intermediate development builds. The first-install history baseline fix was implemented in diag.18; remaining maintenance work is deferred.

This roadmap documents unfinished development tasks, known technical limitations and possible future improvements.

It is not a commitment to future releases, implementation dates or continued development by the original author.

## 2. Development Priorities

| Priority | Description |
|---|---|
| P0 | Data integrity and prevention of incorrect usage registration |
| P1 | Known functional defects and deferred maintenance improvements |
| P2 | Hardware compatibility and reliability |
| P3 | User experience and additional functionality |
| P4 | Long-term improvements and stable release preparation |

These priorities are suggested guidelines for future contributors.

## 3. P0 — Data Integrity

Preserving existing user data should remain a fundamental development requirement.

### Required Principles

- [ ] Prevent duplicate print usage registration.
- [ ] Preserve physical nozzle identities.
- [ ] Preserve existing nozzle lifetime values.
- [ ] Preserve existing extruder lifetime values.
- [ ] Preserve independent maintenance records.
- [ ] Protect active and pending print checkpoints.
- [ ] Prevent historical usage from being counted twice.
- [ ] Handle incomplete or invalid persistent data safely.
- [ ] Introduce migration logic when changing persistent data structures.
- [ ] Verify backward compatibility before releasing updates.

Physical component lifetime and maintenance history may represent hundreds or thousands of operating hours.

Incorrectly resetting or duplicating these values can significantly reduce the usefulness of the Maintenance Manager.

### Safe History Checkpoint Initialization

**Status:** Fixed in diag.18 — verified on Creator 5 Pro

A historical job predating physical nozzle assignment can block chronological history processing indefinitely. The original diag.17 scanner could stop when reliable assignment coverage or a valid G-code estimate was unavailable, preventing newer completed jobs from being credited even when live estimates were displayed.

The clean-install baseline handling was corrected in diag.18. On the Creator 5 Pro, a fresh installation established its baseline automatically, registered subsequent jobs and avoided duplicate credit after restart. Further validation on other printer models and legacy installations remains useful.

See [Known Issues](../KNOWN_ISSUES.md) for the verified fix scope and remaining precautions.

#### Requirements

- [x] Establish a per-printer history baseline safely on first-time tracking initialization (implemented in diag.18; Creator 5 Pro verified).
- [x] Distinguish pre-tracking jobs from eligible but temporarily uncreditable jobs for clean first-install baseline initialization (diag.18).
- [ ] Do not attribute historical usage to newly assigned physical nozzles without valid assignment coverage.
- [ ] Do not silently advance past eligible uncredited jobs; retain a recoverable record of unresolved jobs.
- [ ] Preserve existing checkpoints, usage records, component lifetimes and service baselines during upgrades.
- [ ] Ensure nozzle and extruder registration remains consistent and recoverable after interrupted writes.
- [ ] Suppress repeated identical warnings while retaining actionable diagnostics and appropriate retries.
- [x] Test clean first-install baseline with existing history, subsequent jobs, restart recovery, multiple tools and duplicate prevention on Creator 5 Pro. Additional edge cases and other printer models remain open.
- [ ] Verify that manually entered historical lifetime is not credited again.

## 4. P1 — Deferred Maintenance Improvements

The following improvements remain open and are not included in diag.20.

### 4.1 Printer Commissioning Date

**Status:** Not implemented

Add a user-configurable date representing when the printer was originally put into service.

Moonraker history may only cover the period since Zmod was installed or since historical records were last reset.

Consequently, the oldest available Moonraker print record cannot always be treated as the printer's commissioning date.

#### Requirements

- [ ] Add a printer commissioning date field.
- [ ] Persist the selected date.
- [ ] Allow the date to be corrected.
- [ ] Reject invalid dates and future dates.
- [ ] Handle missing commissioning dates safely.
- [ ] Ensure the date belongs to the correct physical printer.
- [ ] Use the date when calculating historical average daily printer usage where appropriate.

The commissioning date must not reset existing printer, nozzle or extruder lifetime values.

### 4.2 Automatic Fan Maintenance Intervals

**Status:** Incomplete

Affected maintenance tasks:

- Cooling Fan.
- Heatsink Fan.

The intended maintenance interval policy is:

| Average daily print time | Maintenance interval |
|---|---|
| Less than 5 hours | 9 months |
| 5 to less than 10 hours | 6 months |
| 10 hours or more | 3 months |

The current implementation relies on available Moonraker print history and requires at least 90 days of usable history for automatic fan interval calculation.

When the history does not cover the printer's actual lifetime, the calculated daily average may be misleading.

#### Proposed Improvement

Use reliable Moonraker history when sufficient information is available.

When historical coverage is insufficient, support a fallback based on:

- The printer's commissioning date.
- The printer's recorded or manually established total operating hours.
- Additional usage recorded after establishing the historical baseline.

The fallback calculation should represent:

Average daily usage = Total printer operating hours / Days since commissioning

#### Example

A printer has:

- 1,000 accumulated operating hours.
- 100 days since commissioning.

Its average daily usage is 10 hours.

The corresponding automatic fan maintenance interval is 3 months.

#### Requirements

- [ ] Define when Moonraker history is considered sufficient.
- [ ] Implement the historical lifetime fallback.
- [ ] Prevent division by zero.
- [ ] Handle missing or invalid dates.
- [ ] Prevent double-counting historical and newly tracked hours.
- [ ] Clearly identify the source of the calculated average.
- [ ] Preserve manually selected maintenance intervals.
- [ ] Preserve independent fan maintenance records.
- [ ] Add regression tests for all interval boundaries.

The automatic calculation must not silently produce a misleading result when required information is unavailable.

### 4.3 Historical Printer Lifetime

**Status:** Requires improvement

The printer's native Device Info may report operating hours accumulated before Zmod or FFZ Sync was installed.

These hours must be distinguished from usage subsequently recorded through Moonraker.

#### Requirements

- [ ] Support an existing printer lifetime baseline.
- [ ] Record the point at which the baseline was established.
- [ ] Add only subsequent usage not already included in that baseline.
- [ ] Preserve the baseline across application restarts.
- [ ] Allow manual corrections.
- [ ] Prevent overlapping Moonraker history from being counted twice.
- [ ] Handle Moonraker history resets safely.

Historical printer lifetime must remain separate from individual nozzle and extruder lifetime.

### 4.4 Feed Motor Gear Maintenance Baseline

**Status:** Known issue

The Feed Motor Gear maintenance interval is based on 3,000 operating hours.

Previously accumulated extruder lifetime may not be correctly reflected in the initial Feed Motor Gear maintenance calculation.

#### Expected Behavior

For an extruder with 1,000 existing operating hours and no previous gear service:

| Value | Expected result |
|---|---|
| Extruder lifetime | 1,000 hours |
| Gear maintenance interval | 3,000 hours |
| Usage since initial service baseline | 1,000 hours |
| Maintenance interval consumed | Approximately 33.3% |
| Remaining interval | 2,000 hours |

The maintenance calculation must not incorrectly assume that the gear is unused simply because FFZ Sync was installed recently.

#### Requirements

- [ ] Establish a correct initial service baseline.
- [ ] Include existing extruder lifetime when no previous service has been recorded.
- [ ] Preserve explicitly recorded service history.
- [ ] Support components serviced before FFZ Sync installation where historical information is available.
- [ ] Ensure manual lifetime corrections are reflected appropriately.
- [ ] Prevent service registration from resetting total extruder lifetime.
- [ ] Preserve independent Cooling Fan and Heatsink Fan service records.
- [ ] Add regression tests for existing and newly installed extruders.

### 4.5 Lifetime, Tracking and Service Usage

**Status:** Requires clarification and validation

The following concepts must remain clearly distinguishable:

| Concept | Meaning |
|---|---|
| Lifetime | Total accumulated component usage |
| Historical baseline | Usage accumulated before tracking began |
| Tracking usage | Usage recorded by FFZ Sync |
| Since service | Usage accumulated since the relevant maintenance baseline |
| Live estimate | Provisional usage from an active print |

Lifetime should account for historical usage and subsequently tracked usage without duplication.

Service calculations should use the relevant component lifetime and service baseline rather than assuming that tracking began when the component was new.

#### Requirements

- [ ] Review the relationship between lifetime and tracking usage.
- [ ] Review historical usage initialization.
- [ ] Review manual lifetime corrections.
- [ ] Review independent service baselines.
- [ ] Improve user-interface terminology.
- [ ] Prevent misleading maintenance percentages.
- [ ] Add regression tests covering historical and newly tracked usage.

### 4.6 Decimal Input and Historical Hour Distribution

**Status:** Requires additional validation

Applicable operating-hour fields support both commas and periods as decimal separators.

Further testing should verify that manually entered values are correctly propagated to all relevant component records and maintenance calculations.

#### Requirements

- [ ] Verify comma-separated decimal input.
- [ ] Verify period-separated decimal input.
- [ ] Verify persistence after application restart.
- [ ] Verify recalculation of individual extruder values.
- [ ] Verify historical lifetime distribution where applicable.
- [ ] Verify maintenance calculations after manual corrections.
- [ ] Improve guidance explaining decimal hours.

A value being saved successfully does not necessarily establish that all dependent calculations have been updated correctly.

Clean-install testing confirmed that entering `274,95` hours distributed 68.7375 hours to each of four extruders. The initial Feed Motor Gear service usage nevertheless remained zero. Pressing Enter during initial setup saves immediately; clearer confirmation and input guidance should be considered.

### 4.7 Spoolman Test Connection False Failure

**Status:** Known issue observed during diag.17 validation; root cause not established

After Save URL, network permission approval and Verify URL, spool retrieval and filament synchronization worked correctly. Test Connection nevertheless reported that plugin reactivation and network approval were required. Restarting Orca Slicer did not resolve the false failure.

- [ ] Investigate discrepancies between the diagnostic connection test and the working spool retrieval path.
- [ ] Ensure Test Connection reports the actual connectivity and permission state.
- [ ] Preserve Orca Slicer's network permission requirements.
- [ ] Add regression tests for initial approval, verification, restart and genuine connection failures.

## 5. P2 — Hardware Compatibility

The Creator 5 Pro was the primary development and hardware testing platform.

### Creator 5 Pro

- [ ] Continue regression testing.
- [ ] Verify maintenance calculations after any future maintenance improvements.
- [ ] Verify long-term component tracking.
- [ ] Verify existing data compatibility.

### Creator 5

- [ ] Verify printer detection.
- [ ] Verify AFC lane information.
- [ ] Verify filament synchronization.
- [ ] Verify multi-tool usage tracking.
- [ ] Verify Maintenance Manager compatibility.

### Adventurer 5M and Adventurer 5M Pro

- [ ] Verify single-tool operation.
- [ ] Verify operation without AFC data where applicable.
- [ ] Verify Nozzle Manager-only operation on these models. Initial component setup without Spoolman has been demonstrated on the Creator 5 Pro; single-tool operation remains experimental.
- [ ] Verify Moonraker history processing.
- [ ] Review model-specific maintenance requirements.

### AD5X

- [ ] Verify native AFC integration.
- [ ] Verify filament channel detection.
- [ ] Verify filament preset synchronization.
- [ ] Review the distinction between filament channels and physical nozzles.
- [ ] Verify usage attribution to the actual physical nozzle.
- [ ] Review model-specific maintenance requirements.

Multiple filament channels must not automatically be interpreted as multiple physical nozzles.

### Experimental Eight-Channel Configurations

- [ ] Verify channel detection.
- [ ] Verify filament preset mapping.
- [ ] Verify responsive user-interface behavior.
- [ ] Verify physical component assignments.
- [ ] Verify tracking and maintenance compatibility.

Modified eight-channel configurations should remain experimental until validated on actual hardware.

## 6. P2 — Tracking Reliability

### Completed Print Recovery

- [ ] Verify recovery after Orca Slicer has been closed.
- [ ] Verify recovery after computer restart.
- [ ] Verify recovery after printer restart.
- [ ] Verify behavior when historical G-code is unavailable.
- [ ] Verify duplicate registration protection.

### Interrupted and Cancelled Prints

- [ ] Improve validation of available progress observations.
- [ ] Review discrepancies between reported file position and executed motion.
- [ ] Verify recovery following unexpected printer shutdown.
- [ ] Verify recovery following network interruption.
- [ ] Verify behavior when Orca Slicer is closed during an active print.
- [ ] Clearly identify jobs that cannot be credited reliably.

Do not treat reported G-code file position as verified executed motion without supporting evidence.

### Live Usage Estimates

- [ ] Verify long-duration prints.
- [ ] Verify large G-code files.
- [ ] Extend multi-tool testing beyond the two successful four-tool Creator 5 Pro prints following the history checkpoint workaround.
- [ ] Verify estimates after temporary network outages.
- [ ] Extend reconciliation testing between provisional and final usage; matching estimates were confirmed for the second four-tool test.
- [ ] Prevent provisional usage from being credited twice.

## 7. P2 — Network Reliability

FFZ Sync depends on communication with external services.

Potential improvements include:

- [ ] Improve recovery from temporary Moonraker outages.
- [ ] Improve recovery from temporary Spoolman outages.
- [ ] Preserve synchronization state during connection interruptions.
- [ ] Avoid repetitive identical error messages.
- [ ] Clearly identify the affected network endpoint.
- [ ] Verify behavior during printer reboot.
- [ ] Verify behavior during Spoolman restart.
- [ ] Avoid unnecessary network requests.
- [ ] Preserve Orca Slicer's network permission requirements.

FFZ Sync must not bypass Orca Slicer's permission system.

## 8. P3 — Component Manager Improvements

Possible future improvements include:

- [ ] Improve organization of physical component registries.
- [ ] Improve maintenance history presentation.
- [ ] Improve historical lifetime initialization.
- [ ] Improve manual correction workflows.
- [ ] Provide clearer explanations of usage estimates.
- [ ] Improve identification of components approaching maintenance.
- [ ] Consider export and import of component information.
- [ ] Consider additional maintainable printer components.

Additional components should only be introduced when their usage can be tracked meaningfully and their maintenance requirements can be documented.

Avoid presenting estimated component condition as a direct physical measurement.

## 9. P3 — User Interface Improvements

Future user-interface development should preserve:

- Light and dark theme compatibility.
- Responsive layouts.
- Readable filament information.
- Consistent terminology.
- Accessible maintenance information.
- Clear diagnostic messages.

Possible improvements:

- [ ] Improve explanatory tooltips.
- [ ] Improve decimal-hour input guidance.
- [ ] Improve historical lifetime configuration.
- [ ] Improve maintenance baseline presentation.
- [ ] Improve narrow-window layouts.
- [ ] Review persistence of expanded and collapsed sections.
- [ ] Improve first-time configuration guidance.
- [ ] Review accessibility and keyboard navigation.

Decorative branding should not interfere with functional controls or reduce usability.

## 10. P3 — Filament Synchronization Improvements

The established preset matching behavior should remain protected by regression tests.

### Matching Priority

1. Exact user preset.
2. Exact system preset.
3. Normalized user preset.
4. Normalized system preset.

Generic same-material fallback should follow the same priority.

### Future Improvements

- [ ] Expand regression coverage for manufacturer-specific presets.
- [ ] Expand regression coverage for naming variations.
- [ ] Verify handling of preset suffixes.
- [ ] Verify user and system preset conflicts.
- [ ] Verify mixed filament channel protection.
- [ ] Improve explanations when synchronization is skipped.
- [ ] Investigate independent filament swatch color updates if supported by a future Orca Slicer API. The current API limitation is external to FFZ Sync; users must set Orca channel colors manually.

Unknown materials must never silently fall back to PLA.

## 11. P4 — Automated Testing

Expand the existing regression suite to cover more of the actual plugin implementation.

Potential improvements:

- [ ] Automated Python syntax validation.
- [ ] Automated embedded JavaScript syntax validation.
- [ ] Expanded filament resolver tests.
- [ ] Expanded component tracking tests.
- [ ] Expanded maintenance calculation tests.
- [ ] Persistent data migration tests.
- [ ] Network failure and recovery tests.
- [ ] Version consistency checks.
- [ ] UI file consistency checks.
- [ ] Automated WHL package inspection.
- [ ] GitHub Actions integration.

Automated tests should complement, not replace, real hardware integration testing.

## 12. P4 — Documentation

Future documentation improvements may include:

- [x] Installation screenshots added to the revised documentation.
- [ ] Annotated control panel screenshots.
- [ ] Printer-specific configuration guides.
- [x] Nozzle Manager examples documented.
- [x] Extruder Manager examples documented.
- [x] Maintenance Manager examples documented.
- [ ] Frequently asked questions.
- [ ] Additional troubleshooting examples.
- [ ] Compatibility information based on community testing.

Documentation should remain in English unless translations are maintained separately.

Clearly distinguish implemented features from planned functionality.

## 13. P4 — Stable Release Preparation

A stable release should only be considered after the major known functional issues have been resolved and the relevant hardware configurations have been validated.

Suggested release criteria:

- [x] Resolve the first-install history checkpoint initialization defect (diag.18; Creator 5 Pro verified).
- [ ] Resolve the Spoolman Test Connection false failure.
- [ ] Resolve or explicitly accept the remaining deferred maintenance limitations.
- [ ] Verify historical lifetime calculations.
- [ ] Verify independent service baselines.
- [ ] Verify data integrity across upgrades.
- [ ] Expand automated regression coverage.
- [ ] Complete relevant hardware integration testing.
- [ ] Establish verified software requirements.
- [ ] Establish a verified printer compatibility matrix.
- [ ] Complete a source code security and privacy review.
- [ ] Complete a license compatibility review.
- [ ] Verify corresponding source distribution.
- [ ] Update installation and user documentation.
- [ ] Publish accurate release notes.
- [ ] Clearly document remaining limitations.

Passing automated regression tests alone is not sufficient justification for declaring a release stable.

## 14. Suggested Development Sequence

The recommended sequence for continuing development is:

1. Preserve the verified diag.20 baseline and regression suite.
2. Run the existing regression tests.
3. Review persistent data structures.
4. Continue validation of history checkpoint integrity on legacy installations and additional printer models.
5. Correct the Spoolman Test Connection diagnostic failure.
6. Implement printer commissioning date support.
7. Correct historical printer lifetime handling.
8. Implement automatic fan interval fallback calculations.
9. Correct Feed Motor Gear maintenance baselines.
10. Verify manual extruder lifetime distribution and dependent calculations.
11. Add regression tests for all changes.
12. Perform Creator 5 Pro hardware validation.
13. Publish a new experimental release.
14. Expand testing to additional Flashforge printer models.
15. Prepare a stable release when justified by the available evidence.

Future contributors may choose a different implementation sequence where technically appropriate.

## 15. Versioning

Current development version:

`1.5.0-beta.20-diag.20`

Python package version:

`1.5.0b20.dev20`

Use a new unique diagnostic build identifier for subsequent experimental builds. Never overwrite an existing package using the same version identifier.

These are suggested continuation identifiers, not existing releases.

Do not overwrite previously published packages with modified builds using the same version identifier.

## 16. Community Development

Community members are welcome to:

- Continue development through forks.
- Submit bug fixes.
- Submit pull requests.
- Improve hardware compatibility.
- Maintain documentation.
- Share testing results.
- Develop additional functionality.
- Distribute modified versions under the GPLv3.

Use GitHub Issues and Discussions to coordinate development where practical.

Future development should preserve the original copyright notices and comply with the applicable license requirements.

## 17. Final Notes from the Original Project

FFZ Sync was created to improve the integration between Zmod-enabled Flashforge printers, Orca Slicer, Moonraker and Spoolman.

Its development focused on practical daily printer operation, reliable filament synchronization, physical component tracking and preventive maintenance.

The project is being made publicly available so that the work already completed can remain useful and provide a foundation for further community development.

## 18. License and Attribution

FFZ Sync is licensed under the GNU General Public License v3.0.

See the [LICENSE](../LICENSE) file for the complete license terms.

Copyright © 2026 SnowmanDK.

Originally created and developed by **SnowmanDK**.

---

**FFZ Sync — Created by SnowmanDK**

**The next chapter belongs to the community.**