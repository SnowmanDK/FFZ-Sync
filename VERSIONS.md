# FFZ Sync — Version History

## 1.5.0-beta.26-diag.26 (development)

- Confirm printer hardware and legacy ownership from Settings and migrate the component registry with a recovery journal.
- Manage nozzles and extruders in the global inventory while keeping their IDs and maintenance history across printer moves.
- List unresolved print jobs and retry verification from Diagnostics Display.
- Reuse downloaded G-code for live estimates and interrupted-print checkpoints when Moonraker confirms the same active job and file revision.
- Retain diagnostic checkpoints for unresolved jobs. Cleanup for migrated printers requires matching nozzle and extruder accounting.

## 1.5.0-beta.25-diag.25 (development)

- Corrected current activity labels and requirements to 30 completed calendar days.

## 1.5.0-beta.24-diag.24 (development)

- Begin model-specific maintenance profiles and physical printer isolation.

## 1.5.0-beta.23-diag.23

- Development version.

## 1.5.0-beta.22-diag.22

- Work in progress: daily persisted 30-day maintenance activity calculation.

## 1.5.0-beta.21-diag.21 (Experimental)

- Correct the initial Feed Motor Gear cleaning baseline for extruders without recorded service history: accumulated extruder lifetime is counted from commissioning rather than from FFZ Sync installation.
- Preserve an existing recorded service baseline when migrating older extruder registries; lifetime corrections retain the amount consumed since a recorded service.
- Clarify the Feed Motor Gear counter label when no service has been recorded.
- Display elapsed and remaining calendar time in whole days, and operating-time values in hours and minutes rather than decimal hours.
- Add regression coverage for new installations, legacy migration and manual lifetime corrections.
- Hardware validation pending.

## 1.5.0-beta.20-diag.20 (Experimental)

- Resolve Orca preset source using preset metadata when preset names omit the `@User`, `@System` or `@Orca` suffix.
- Preserve exact and normalized manufacturer-specific matching priority.
- Add nearest-nozzle-diameter fallback across branded User presets when an exact diameter is unavailable; log the fallback clearly.
- Restrict generic fallback to appropriate System/Orca presets and avoid selecting mismatched generic nozzle diameters.
- Add Nylon-to-PA fallback, preferring Generic Nylon when available and using Generic PA only when no Nylon preset exists.
- Preserve material identity boundaries; unknown materials do not silently fall back to PLA.
- Add regression coverage for source-less preset names and Nylon/PA fallback.
- Verified on Creator 5 Pro: startup profile preservation, nearest branded nozzle fallback, exact nozzle profile restoration, Generic PETG System selection and Nylon-to-Generic PA fallback.

## 1.5.0-beta.20-diag.19 (Experimental)

- Resolve filament presets using the active Orca printer's per-channel nozzle diameter.
- Preserve the established resolver hierarchy: exact spelling first (User before System/Orca), then hyphen/space-normalized spelling (User before System/Orca). Within each tier, prefer a matching explicit nozzle diameter over a profile without a diameter.
- Retain actual Orca API preset names and never select a profile declaring a different nozzle diameter; use same-material generic fallback only after branded matching fails.
- Keep material identities separate, including PLA, PLA+, PLA-HS and PLA-Lite; unknown materials never fall back to Generic PLA.
- No printer/nozzle history, maintenance UI, Feed Motor Gear, Spoolman or other UI changes.

## 1.5.0-beta.20-diag.18 (Experimental)

- Initialize the nozzle history checkpoint from terminal jobs ending strictly before the first recorded assignment for the printer. Preserve existing checkpoints and credited usage; do not skip overlapping or potentially eligible jobs.
- Add first-install baseline regression coverage. Real-printer validation pending.

## 1.5.0-beta.20-diag.17 (Experimental)

- Fixed initial extruder-hour distribution after entering the printer's total hours with a comma decimal separator.
- Clarified conversion of the printer display value 274 h 57 min to 274.95 decimal hours.

## 1.5.0-beta.20-diag.16 (Experimental)

- Let users enter the Creator 5's displayed total print hours for the initial extruder estimate when Moonraker job totals are incomplete. Keep the chosen source with the initialization reference.

- Added a per-printer Extruder Manager with physical inventories, permanent IDs, manual slot assignments, and editable lifetime estimates. Nozzle and extruder accounting use the same G-code estimator and maintain separate records.
- Initial setup proposes an equal share of Moonraker's total print time per installed extruder, with manual review and correction. A saved reference excludes jobs already started at the time of the estimate. Record the physical assignments whenever extruders are moved or replaced.
- Added independent service reminders and histories for feed motor gear, cooling fan, and heatsink fan cleaning. The feed gear starts with a 3,000-hour interval. Fans default to automatic calendar intervals based on active print hours over the previous 90 days and can be set manually when history is unavailable.
- Centralized Creator 5 maintenance guide links and applied theme-aware colors to physical component and service headings.
- Preserved progress observations needed by either usage tracker during checkpoint cleanup.

## 1.5.0-beta.20-diag.15 (Experimental)

- Replace clickable maintenance links with Copy Guide Link to avoid navigating away from the plugin panel.
- Centralize model-specific maintenance guide URLs; Creator 5 series cold pull uses the direct guide URL. Tip cleaning has no official guide link.
- Preserve clipboard fallback, approved theme colors, synchronization and maintenance accounting. Guide destination and clipboard behavior require host validation.

## 1.5.0-beta.20-diag.14 (Experimental)

- Soft pastel orange light-theme buttons with dark text and distinct hover/pressed states.
- Remove external browser execution and its local bridge endpoint. Use native new-window link handling with a separate Copy Link action; clipboard fallback offers a selectable URL in a prompt.
- Orca host new-tab and clipboard behavior still require validation. Dark theme, synchronization and maintenance accounting unchanged.

## 1.5.0-beta.20-diag.13 (Experimental)

- Select numeric input values on focus; Enter saves existing settings and Escape restores the prior value. New nozzle fields do not submit on Enter.
- Slightly lighter light-theme buttons.
- Open the fixed Creator 5 maintenance wiki URL through the default browser using the authenticated local bridge.
- Reapply saved API diagnostic visibility after initial layout.
- No changes to nozzle accounting or service storage. Orca host keyboard, browser and startup behavior require validation.

## 1.5.0-beta.20-diag.12 (Experimental)

- Retry postponed maintenance rendering on subsequent polls.
- Independent cold pull and nozzle tip cleaning intervals and histories; legacy service fields remain cold pull fields. Missing cold pull interval defaults to 400 hours; explicit zero is preserved. Tip cleaning is optional (50-hour user guideline).
- Five-pixel service meters with percentages and threshold colors.
- Collapsed diameter groups by default; remember expansion in webview local storage where available.
- Light-theme styling and Creator 5 wiki index link; direct model-specific maintenance links and Orca host validation pending.
- No changes to nozzle accounting or filament resolution.

## 1.5.0-beta.20-diag.11 (Experimental)

- Group nozzle maintenance cards dynamically by diameter, with collapsible groups and responsive full-width grids.
- Compact aligned card rows, conditional service progress and retained group/history expansion during refresh.
- No changes to nozzle accounting, service storage, filament mapping or checkpoint cleanup.
- Orca host visual validation pending.

## 1.5.0-beta.20-diag.8 (Experimental)

- Estimate interrupted job usage from persisted matching G-code prefixes, with existing atomic history checkpoints.
- Add checkpoint retention controls, manual cleanup, recovery and channel layout events.
- Add display-only log filtering and persistent section state.
- Move Auto Apply into responsive Settings and add a compact synchronization panel and Maintenance Manager placeholder.
- Skip unresolved filament presets without replacing the current selection.
- Physical printer and Orca host integration validation pending.

## 1.5.0-beta.20-diag.7 (live display and mixed slots)

- Show provisional nozzle minutes in the mounted nozzle selector without changing stored hours or filament cards.
- Optional verbose live estimates, off by default; retain final comparison and checkpoint data.
- Recognize verified physical-prefix / mixed-suffix slot layouts; reject malformed or interleaved flags.
- Hardware validation pending. Checkpoint cleanup remains deferred.

## 1.5.0-beta.20-diag.6 (diagnostic fixes)

- Deduplicate channel mismatch warnings and report restoration.
- Read-only mixed filament API probe; synchronization remains blocked for unverified mappings.
- Clear Log resumes display; manual Refresh Log works while paused.
- Log first successful history scan per printer, including empty scans.
- Replace AFCLite wording with AFC.
- Checkpoint retention and mixed-channel synchronization deferred pending further validation.

## 1.5.0-beta.20-diag.5 (reconnect fix and live diagnostic preview)
- Restore the previous sync message when readiness returns; clear obsolete availability warnings without a manual sync.
- Log provisional per-slot G-code prefix estimates using the existing completed-job estimator and complete lines only. Cache one bounded G-code file per observed session.
- Include observed physical nozzle IDs, suppress IDs after observed assignment changes, and compare the last in-memory estimate with matching completed jobs.
- Diagnostic only: file position is not executed motion; observed assignments are not historical proof. No cancelled-job credit, registry changes, or live UI counters.
- Offline validation only; hardware testing required.

## 1.5.0-beta.20-diag.4 (responsive settings fix)
- Balance settings rows using visible cards only; retain the original 320 px minimum and 14 px gap.
- Reflow when Spoolman-dependent cards change visibility, even without a window resize.
- Preserve hidden cards and their controls in the DOM. No changes to nozzle accounting or synchronization logic.

## 1.5.0-beta.20-diag.3 (UI preview)
- Move Auto Apply guidance inside its card and wrap long text.
- Hide synchronization and dependent settings until Spoolman is connected; preserve saved preferences.
- Rename the layout in Nozzle Manager-only mode and update Nozzle Manager beta wording.
- Format refreshed update timestamps using the browser locale.
- Align package manifests with the displayed version. No changes to permanent nozzle accounting.
- Hardware/UI validation pending. Live estimation remains a separate prototype.

## 1.5.0-beta.20-diag.2 (diagnostic hotfix)
- Fix missing `hashlib` import causing `checkpoint_history_write_failed` (NameError).
- No changes to nozzle tracking, filament synchronization, or existing checkpoint calculations.
- Verified by a local diagnostic function test; not yet hardware tested.

## 1.5.0-beta.20-diag.1 (diagnostic preview)
- Append each changed print-progress checkpoint to per-session JSONL files; preserve existing checkpoint and nozzle usage behavior.
- Not yet validated on hardware. No cancelled-print accounting or live nozzle hours in this preview.

## 1.5.0-beta.19 (experimental)
- Allow Nozzle Manager UI without Spoolman onboarding.
- Show physical nozzle cards without filament data, including an experimental single-tool fallback.
- Disable filament synchronization without configured Spoolman; keep completed-job tracking via Moonraker.
- Preserve existing nozzle registry and settings paths.
- Requires real-device testing before RC1.

## v1.5.0-beta.18 (Experimental)
- Refresh the printer access empty-state immediately after successful audited Verify; do not retain stale permission warnings in the channel-card cache.
- Preserve real filament cards during transient network failures, without preserving stale empty-state warnings.
- Use PEP 440 beta version `1.5.0b18` in Orca Plugin Manager (no `.post` suffix).
- No changes to filament matching, Auto Apply, or nozzle usage accounting.

## v1.5.0-beta.17.11 (Experimental)
- Show authoritative printer connection failures immediately, including after F5; do not temporarily display Connected for a failed Moonraker endpoint.
- Show the active printer IP and Moonraker port in the permission-required message.
- Clear stale log fetch errors after a successful refresh without modifying stored log events.
- No changes to filament mapping, Auto Apply, or nozzle usage accounting.

## 1.5.0-beta.17.11 (Experimental)

- Prevent a stale CONNECTED badge during active printer profile changes by bypassing the visual disconnect grace period for identity changes.
- Attribute Moonraker recovery to the correct endpoint; when switching hosts, close the previous outage as an endpoint change rather than falsely claiming recovery.
- Update plugin and HTTP User-Agent version strings.
- No changes to filament mapping, Auto Apply policy, or nozzle usage accounting.

## 1.5.0-beta.17.9 (Experimental) — Channel quick edits and connection diagnostics
- Add compact Edit Spool and Edit Nozzle actions to S1–S4 without changing channel card heights. Edit Nozzle reuses the existing physical nozzle editor.
- Edit Spool changes the active Spoolman spool's remaining weight only; shared filament definitions are deliberately not modified.
- Validate active spool identity before writing and use the existing Spoolman host permission and authenticated loopback API.
- Log Moonraker and Spoolman connection failures by service, host and exception type. Suppress repeated errors during the same outage and report elapsed time and suppressed count on recovery.
- Network error types are observations, not a diagnosis of Wi-Fi or router behavior.

## 1.5.0-beta.17.8 (Experimental) — Multi-tool nozzle history import
- Attribute nominal positive-extrusion G-code motion time to each used physical nozzle for completed 1–4 tool jobs.
- Validate per-tool physical nozzle assignments and reject uncertain jobs without advancing history checkpoints.
- Record per-job usage entries for idempotent imports; update hours and checkpoint in one registry write.
- Do not automatically replay jobs already skipped by beta.17.7 checkpoints; job 00007A requires the separately validated backfill.
- Estimates are NOT measured nozzle-active hours; thermal waits, macros and acceleration are excluded.

## 1.5.0-beta.17.7 (Experimental) — Diagnostic print progress checkpoints
- While Orca and the printer are connected, save the latest printing position, channel, duration and filament use to a separate UTF-8 JSON file at the existing polling interval (at least 15 seconds).
- Retain the last checkpoint after a print ends or a connection is lost. Checkpoints are diagnostic only and are not yet used to credit interrupted jobs.
- Preserve the existing completed-job estimator, nozzle registry, assignments and filament synchronization unchanged.
- Orca must remain open to collect checkpoints. File positions may include buffered commands and must not be treated as exact executed-motion boundaries.

## 1.5.0-beta.17.6.1 (Experimental)
- Restore equal card heights within each responsive Settings row, while keeping row heights independent.
- Preserve the compact nozzle registry and all beta.17.6 behavior.

## 1.5.0-beta.17.6 (Experimental)
- Replace the scrolling nozzle registry list with a compact native dropdown and Edit button.
- Sort nozzle choices by Unicode-aware natural alphanumeric name order in both the registry and S1–S4.
- Prevent Settings cards from stretching vertically to match taller neighboring cards.
- Clear stale nozzle fetch errors after a successful refresh.
- Preserve backend nozzle records, assignments, usage tracking and filament synchronization.

## 1.5.0-beta.17.5 (2026-11-13) — Clear nozzle assignment diagnostics

- Log a single `nozzle_assignment_changed` INFO event for each successful change of a nozzle slot.
- Include the slot, previous and current nozzle names, and their stable nozzle IDs; use null for unassigned positions.
- Do not write assignment history or log an event when an assignment is unchanged.
- Leave nozzle-hour estimation, print history scanning, checkpoints, and filament synchronization unchanged.

## 1.5.0-beta.17.4 (2026-11-12) — Quiet history scans and responsive settings

- Suppress routine `nozzle_history_checked` INFO messages when no new candidates or recordings exist.
- Preserve history summaries when candidates or recorded jobs exist; retain other diagnostic states.
- Balance Settings cards across rows based on available width, respecting a preferred 320px minimum card width.
- Stretch cards equally to use each row's available width; respond to window resizing.
- No changes to filament mapping, nozzle-hour calculations, registry, or checkpoints.

## 1.5.0-beta.17.3 (2026-11-12) — Nozzle Edit dialog and diagnostics startup
- Replace sequential browser prompts with a single in-panel modal for nozzle name, diameter, accumulated hours, and minutes.
- Save Changes commits all edits together; Cancel or Escape discards the unsaved form.
- Preserve the exact stored fractional-hour value when the user has not touched either time field.
- Add persistent "Start Diagnostics & Logs collapsed" preference (off by default), independent of API diagnostics visibility.
- Preserve beta.17.1 checkpoint and usage calculation behavior.

## 1.5.0-beta.17.2 (Experimental)
- Increased nozzle name limit to 40 characters in the UI and backend, for both Add and Edit.
- Edit supports name, diameter, whole hours, and minutes; manual hour corrections are logged as `nozzle_hours_corrected`.
- Preserve the original fractional-hour precision when editing only the nozzle name or diameter.
- Validate edited nozzle diameter before submitting the change.
- Preserve nozzle IDs, assignments, print-history checkpoints, and beta.17.1 tracking behavior.

## 1.5.0-beta.17.1 (Experimental)
- Persist a migrated per-printer history checkpoint from legacy `usage_jobs` immediately, even when no new print jobs are available.
- Preserve existing nozzle hours, assignments, assignment history, and legacy job records without re-crediting print time.
- Keep the fixed-path staging and backup approach from beta.17.
- Log `nozzle_history_checkpoint_migrated` after successful persistence.

## 1.5.0-beta.17 (Experimental)
- Fixed-path nozzle registry staging and backup; no randomly named temporary nozzle files.
- Per-printer Moonraker history checkpoint replaces growing job tracking.
- Migration from beta.16 usage_jobs to checkpoints; preserve existing nozzle hours.
- Persist nozzle hours and checkpoint together; halt on G-code fetch failures.
- Retained beta.15 UI stability improvements.

## 1.5.0-beta.17 (Experimental)
- Display nozzle time as `5h30m` in registry and channel selectors.
- Add compact single-row nozzle creation with separate hours/minutes; remove arbitrary 1,000,000-hour limit.
- Collapse nozzle registry by default with count and per-nozzle Edit buttons.
- Add rate-limited `nozzle_history_checked` diagnostics to distinguish idle scans from successful usage imports.
- Preserve beta.15 status-line layout stability fix and filament synchronization behavior.
- G-code timing remains experimental and unvalidated.

## 1.5.0-beta.15 (experimental status layout stability)
- Remove an intermediate clearing of the Orca slots/AFC lanes summary on every one-second status poll.
- Update the summary DOM text only when its complete content has changed.
- Keep filament synchronization, nozzle tracking, and network behavior unchanged from beta.14.
- Fix is based on source inspection and requires validation in Orca Slicer.

## 1.5.0-beta.14 (experimental UI stability)
- Publish lane status JSON atomically to avoid partial reads.
- Preserve last valid filament cards during transient/empty snapshots for the same printer.
- Keep prior printer cards cleared on a genuine printer switch.
- Identify local status read failures separately from printer disconnections.
- No changes to filament mapping or experimental nozzle usage calculations.

## 1.5.0-beta.13.2 (experimental UI stabilization)
- Prevented one-second channel-card redraws by removing unconditional nozzle-registry cache invalidation.
- Only re-render nozzle registry controls when registry contents actually change.
- Preserve existing filament channel cards during transient local status HTTP failures.
- Extended the visual disconnect grace to local status errors; sync safety checks still fail immediately.
- Retained experimental nozzle-hours estimation from beta.13.1 unchanged.
- Requires validation inside Orca Slicer; not a confirmed production fix.

## 1.5.0-beta.13.1 (experimental test revision)
- Added a three-second visual grace period for transient printer disconnects; safety and sync checks remain immediate.
- Limited nozzle names to 20 characters in the UI and backend; clipped the channel selector to protect narrow layouts.
- Added experimental automatic import of completed single-tool jobs from Moonraker history and G-code.
- Credits nominal positive-extrusion motion time only when a physical nozzle was assigned before the job and unchanged until completion.
- Skips cancelled, multi-tool, unsupported, and ambiguous jobs; deduplicates using printer host and Moonraker job ID.
- Estimated extrusion hours are not measured hours. Nozzle history API access and Orca permission behavior require real-world validation.
- Existing beta.13 nozzle data remains in nozzle_registry.json; no filament synchronization changes.

## 1.5.0-beta.13 (experimental preview)
- Added a persistent physical nozzle inventory in Settings, with nozzle name, diameter, manual accumulated hours and editing.
- Added a compact nozzle selector in each filament channel header.
- Nozzle assignment changes are timestamped; a nozzle cannot be assigned to two slots.
- Automatic extrusion-hour tracking is NOT implemented in this preview. No changes to filament sync logic.

# FFZ Sync — Version History

## 1.5.0-beta.12 (2026-11-11)
- Added **Sync on Printer Profile Change** (enabled by default in Settings).
- Reconciles filament presets once per detected Orca printer preset change, only when Auto Apply is enabled.
- Waits for two complete channel/Spoolman snapshots; avoids unnecessary preset writes.
- Manual Sync All Channels remains independent and supersedes pending profile-change sync.
- Physical nozzle replacements or moves are not detectable and must be recorded manually (future Nozzle Manager).

## 1.5.0-beta.11 (2026-11-08)
- Add a focused first-time Spoolman setup view; hide channels, synchronization, other settings, and diagnostics until host access is verified.
- Reuse the existing Save URL / Verify URL controls without duplicating the input or changing the network-permission implementation.
- Reveal the complete control panel immediately after successful verification; do not hide it for transient Spoolman connectivity failures.
- Preserve the existing background polling, filament matching, Auto Apply, and manual synchronization behavior.

## 1.5.0-beta.10 (2026-11-08)
- Add contextual Save URL / Verify URL button during first-time Spoolman permission approval.
- Replace technical host-probe HTTP error text with user-facing connection guidance.
- Correct the backend/control-panel version to beta.10.
- Retain the existing FFZSync distribution identifier to prevent duplicate plugin registrations.
- No changes to filament mapping, Auto Apply, or Sync All Channels.

# FFZ Sync — Version History

## 1.5.0-beta.9 (2026-11-08)
- Change the first-time Spoolman permission probe from a path-and-port-specific URL to a bare scheme-and-host URL. Orca states that URLs containing a path, query, or port are exact-URL grants.
- Keep the host permission check explicitly separate from Spoolman health checking; a host-only probe does not prove access to individual spool endpoints.
- Preserve beta.8 printer access, settings and beta.7 synchronization behavior.
- Note: Whether Orca grants host-wide permission for an audited bare-host request must be confirmed in a fresh-install test. If not, plugin reactivation remains necessary.

# FFZ Sync — Version History

## 1.5.0-beta.9 (2026-11-08)
- Rename plugin and distribution to FFZ Sync (FlashForge Zmod Sync).
- Use isolated settings and status paths for a true fresh-install test; no automatic migration from the previous plugin.
- Attempt an audited Spoolman connection immediately after saving a previously undeclared server URL.
- Attempt a one-time audited printer connection when a new printer host is detected in the UI; manual retry remains available.
- Preserve the beta.7 preset matching and synchronization logic.
- Clarify that Orca may require reactivation when permissions cannot be granted during a running session.

## 1.5.0-beta.7
- Avoid misleading printer-changed message on first printer identity initialization.

## Earlier versions
See the earlier OrcAFC source releases for historical development details.

## 1.5.0-beta.20-diag.9 (Experimental)

- Rank exact user/system presets before separator-normalized matches; resolve actual API names and try same-material generic fallback.
- Report unavailable presets without changing the existing selection; publish terminal Auto Apply results.
- Allow authenticated cleanup and diagnostic refresh CORS requests; log cleanup counts including zero.
- Update channel status, log filtering, registry layout and responsive SVG branding.
- Preserve existing persistent data paths and checkpoint accounting.
- Local regression tests only; Orca/Windows/printer integration and theme checks remain pending.

## 1.5.0-beta.20-diag.10 (Experimental)

- Move the existing Nozzle Manager into Maintenance Manager, with Nozzles and Extruders views.
- Add optional per-nozzle service intervals (disabled until configured), lifetime/since-service display and manually recorded service history. Recording service does not reset lifetime hours.
- Reserve the Extruders view for future verified usage tracking; no extruder hours are estimated yet.
- Remove the Beta label from Nozzle Manager. Creator 5 Pro hardware validation completed in diag.9; Creator 5 compatibility is inferred from the shared platform. Other models remain unverified.
- Add Sync to the responsive FFZ SVG and center it in the available space below synchronization controls.
- Preserve the existing preset resolver, nozzle usage engine, checkpoint cleanup and persistent data paths.
- Local regression tests; new UI and service controls require Orca/Windows integration testing.
