# FFZ Sync — Development Guide

> **Development update (diag.25):** Automatic activity calculations use the previous 30 completed calendar days, including idle days. The current day is excluded. FFZ refreshes the calculation daily when Moonraker is reachable and sufficient history is available. If refresh fails, the last valid result is retained; manual intervals remain available. No lifetime-average fallback is used. The 90-day descriptions below refer to the released diag.20 baseline, not the current development implementation.


**Version: 1.5.0-beta.20-diag.20**

Originally created and developed by **SnowmanDK**.

## 1. Introduction

This document provides technical information for developers who wish to maintain, modify or continue the development of FFZ Sync.

Development by the original author continues on a low-activity basis as time permits. There is no fixed release schedule, and response times or future support cannot be guaranteed.

The complete source code is being made publicly available under the GNU General Public License v3.0 to allow further community development.

Before making changes, please read:

- [README.md](../README.md)
- [CONTRIBUTING.md](../CONTRIBUTING.md)
- [KNOWN_ISSUES.md](../KNOWN_ISSUES.md)
- [VERSIONS.md](../VERSIONS.md)

## 2. Development Environment

The primary development environment was:

| Component | Environment |
|---|---|
| Operating system | Windows |
| Orca Slicer | 2.5.3 |
| Primary printer | Flashforge Creator 5 Pro |
| Printer firmware environment | Zmod / Klipper |
| Printer API | Moonraker |
| Filament management | Spoolman 0.27.1 or newer for filament synchronization (optional for component management) |
| Backend language | Python |
| Frontend | HTML, CSS and JavaScript |
| Distribution format | Python WHL |

The Python package declares Python 3.8 or newer as its minimum requirement.

Compatibility with every Python version, operating system and Orca Slicer release has not been independently verified.

## 3. Development Tools

Recommended tools:

- Python 3.
- pip.
- setuptools.
- wheel.
- build.
- Node.js.
- Git.
- A suitable source code editor.
- Orca Slicer with Python plugin support.
- Access to a compatible Zmod-enabled Flashforge printer for integration testing.

Node.js is used for JavaScript validation and regression testing. It is not required for normal FFZ Sync operation inside Orca Slicer.

## 4. Repository Structure

The main source structure is:

```text
FFZ-Sync/
├── FFZSync/
│   ├── __init__.py
│   ├── extruders.py
│   ├── config.json
│   └── ui.html
├── tests/
│   ├── test_diag5.py
│   ├── test_diag6.py
│   ├── test_diag7.py
│   ├── test_diag8.py
│   ├── test_diag9.py
│   ├── test_diag10.py
│   ├── test_diag16.py
│   ├── test_decimal_locale.py
│   └── test_reconnect.js
├── docs/
├── config.json
├── index.html
├── ui.html
├── setup.py
├── MANIFEST.in
├── README.md
├── CONTRIBUTING.md
├── KNOWN_ISSUES.md
├── VERSIONS.md
└── LICENSE
```

Additional GitHub configuration files and documentation may also be present.

## 5. Main Source Files

### FFZSync/__init__.py

The main Python implementation.

Its responsibilities include:

- Orca Slicer plugin integration.
- Plugin capability registration.
- Printer communication.
- Moonraker communication.
- AFC information retrieval.
- Spoolman integration.
- Filament preset resolution.
- Manual and automatic synchronization.
- Physical nozzle management.
- Print history processing.
- G-code usage estimation.
- Progress checkpoint management.
- Configuration persistence.
- Diagnostic logging.
- Backend communication with the user interface.

The main plugin integration classes include:

- `FFZSyncCapability`
- `FFZSyncPage`
- `FFZSyncPlugin`

The module imports Orca Slicer's plugin API and is not intended to operate as a standalone application outside Orca Slicer.

### FFZSync/extruders.py

Contains the extruder tracking and related maintenance implementation.

Its responsibilities include:

- Extruder registry management.
- Persistent extruder information.
- Operating-hour calculations.
- Historical usage retrieval.
- Numeric input handling.
- Fan maintenance interval calculations.
- Component maintenance information.

The main registry class is:

`ExtruderRegistry`

The unresolved maintenance baseline and printer commissioning date improvements planned for diag.18 are relevant to this module and its integration with the main plugin.

### FFZSync/ui.html

Contains the packaged FFZ Sync user interface, including HTML, CSS and JavaScript.

Its responsibilities include:

- Active filament channel presentation.
- Synchronization controls.
- Settings.
- Physical component management.
- Maintenance information.
- Diagnostics.
- Responsive layout.
- Theme-aware presentation.

### Root ui.html

A second copy of the FFZ Sync user interface.

In the original diag.17 source distribution, this file is byte-for-byte identical to `FFZSync/ui.html`.

When modifying the user interface, keep both copies synchronized unless their roles are deliberately redesigned and documented.

### index.html

An additional HTML file retained in the source distribution.

It is not identical to the two ui.html files.

Review its purpose and references before modifying or removing it.

### config.json

Plugin metadata is present in two locations:

- `config.json`
- `FFZSync/config.json`

Keep both metadata files consistent.

The historical diag.17 metadata contained:

```json
{
  "name": "FFZ Sync",
  "version": "1.5.0-beta.20-diag.17",
  "main": "FFZSync/__init__.py",
  "type": "ui_tab"
}
```

### setup.py

Defines Python package metadata and distribution settings.

Important values include:

- Package name: FFZSync.
- Author: SnowmanDK.
- Python package version: 1.5.0b20.dev17.
- Minimum Python version: 3.8.
- Packaged UI and configuration files.

### MANIFEST.in

Defines additional files included in the source distribution.

The historical diag.17 manifest explicitly included:

```text
include FFZSync/config.json
include FFZSync/ui.html
```

Review distribution contents whenever new runtime files or documentation are introduced.

## 6. Plugin Architecture

FFZ Sync operates inside Orca Slicer using its Python plugin interface.

The general data flow is:

```text
Flashforge Printer
        |
        v
Zmod / Klipper / Moonraker
        |
        v
FFZ Sync Python Backend <----> Spoolman
        |
        v
FFZ Sync HTML / JavaScript UI
        |
        v
Orca Slicer Plugin Integration
```

The printer supplies AFC information, printer status, print history and other available tracking information.

Spoolman supplies filament spool and material information. It is required for filament synchronization, but not for component management alone. Clean setup without Spoolman was exercised on the Creator 5 Pro; full tracking without Spoolman and single-tool configurations still require additional validation.

The FFZ Sync backend processes these data sources and interacts with Orca Slicer's plugin API.

The user interface presents information and provides configuration and synchronization controls.

## 7. Configuration and Persistent Data

FFZ Sync stores its own configuration and tracking data separately from Orca Slicer's global configuration.

On Windows, the data directory is:

```text
%APPDATA%\OrcaSlicer\FFZ Sync\
```

Do not introduce modifications to Orca Slicer's global config.json.

Changes to persistent data structures should:

- Preserve existing user information.
- Preserve physical component identities.
- Preserve accumulated lifetime values.
- Preserve maintenance records.
- Avoid duplicate usage registration.
- Handle incomplete or invalid data safely.
- Include appropriate migration logic when necessary.

Never include personal runtime configuration, tracking registries or diagnostic logs in public source packages.

## 8. Filament Preset Resolution

Preserve the established manufacturer-specific matching priority:

1. Exact user preset.
2. Exact system preset.
3. Normalized user preset.
4. Normalized system preset.

Generic same-material fallback should follow the same priority.

Preset suffixes identifying user or system presets must be handled separately from the material name.

Use the actual preset identifier expected by the Orca Slicer API.

Unknown materials must never silently fall back to PLA.

Mixed filament channels must remain protected from automatic replacement.

The inspected Orca Slicer plugin API does not expose independent channel swatch color updates without modifying presets. FFZ Sync displays the Spoolman color, but users must set the Orca channel color manually. This is an external API limitation, not a filament resolver defect.

## 9. Component Tracking Principles

Physical nozzle usage and extruder usage are separate concepts.

Physical nozzle lifetime follows the individual nozzle when it is moved between tool positions.

Nozzle replacement does not reset extruder lifetime.

Maintenance operations must not unintentionally reset unrelated component lifetime values.

Individual maintenance tasks should maintain independent service records.

### Usage Estimation

Nozzle usage estimates represent nominal positive-extrusion motion time derived from available G-code and tracking information.

They must not be presented as directly measured physical operating time or nozzle wear.

Live estimates remain provisional until the relevant job has been processed.

### Interrupted Prints

Interrupted and cancelled print recovery depends on available checkpoint information, G-code and valid physical component assignments.

The reported G-code file position is not guaranteed to represent physically executed motion.

Changes to checkpoint handling must preserve protection against duplicate usage registration and accidental deletion of active or pending records.

### History checkpoint initialization defect (historical diag.17 issue)

**Status:** Fixed for clean installations in diag.18; verified on Creator 5 Pro. This section preserves the original diagnosis and manual recovery notes for historical context.

The relevant implementation is `update_nozzle_usage_from_history(printer_ip)` in `FFZSync/__init__.py` (approximately lines 749–863 in the original diag.17 source). The helpers `_history_checkpoint` and `_checkpoint_after` are near lines 353–374.

The scanner retrieves `/server/history/list?limit=50`, filters eligible completed, cancelled and error jobs, and orders them by `(end_time, job_id)`. A fresh registry without a checkpoint or legacy credited jobs treats every eligible job as a candidate. Assignment coverage requires an event for the same printer at or before the job start. If `_estimate_history_job` returns `None`, the scanner emits `nozzle_history_scan_blocked` with reason `no_assignment_coverage_or_unsupported_gcode` and breaks out of the loop. An `OSError` while retrieving G-code also stops advancement. This deliberately avoids skipping potentially creditable jobs, but an older job predating tracking can indefinitely block newer valid jobs. The duplicate-job check occurs after estimation, so inserting a dummy `usage_jobs` entry is not a reliable remedy.

The nozzle registry is stored in `nozzle_registry.json` under the plugin data directory. Its top-level `history_checkpoints` object is keyed by printer IP. Each entry contains a numeric `last_processed_end_time` (Moonraker Unix timestamp in seconds) and a string `last_processed_job_id`. For example, the following is an illustrative schema, not a usable checkpoint for another printer:

```json
{
  "history_checkpoints": {
    "192.0.2.10": {
      "last_processed_end_time": 1796122776.183595,
      "last_processed_job_id": "0000A0"
    }
  }
}
```

The existing writer commits nozzle-hour increments, per-job usage records and the checkpoint in the same registry snapshot. Preserve this property, the registry lock, and the pending/backup recovery mechanism (`.nozzle_registry.pending.json`, `nozzle_registry.backup.json`). Extruder tracking has a separate registry and checkpoint; do not assume a shared transaction across both registries.

#### Observed recovery

On the clean Creator 5 Pro installation, older jobs `00006F` and subsequently `000070` blocked the nozzle history scan. The new four-tool job `0000A1` was completed but not permanently credited. With Orca Slicer closed and the registry backed up, a per-printer checkpoint was established at the actual preceding completed job `0000A0`, which ended before tracking began. After restart, job `0000A1` was credited, and the checkpoint advanced. A subsequent restart did not replay the job. The next four-tool job `0000A2` was credited without further manual intervention.

| Tool | Estimated hours per test job | Positive-extrusion moves |
|---|---:|---:|
| S1 | 0.018199 | 673 |
| S2 | 0.029568 | 799 |
| S3 | 0.020006 | 692 |
| S4 | 0.018300 | 642 |

The first recovery was confirmed in the nozzle and extruder registries. The second job's log reported matching provisional and final nozzle estimates. These are nominal G-code estimates, not measured operating time. The manual recovery did not require editing the extruder registry. This was a historical diag.17 manual recovery procedure, not the recommended procedure for diag.20. The clean-install fix is documented in [Known Issues](../KNOWN_ISSUES.md). Never copy a checkpoint from another printer or manually advance past legitimate uncredited jobs.

#### Additional regression coverage

- Establish an explicit per-printer tracking boundary for a genuinely new registry, without crediting jobs predating reliable physical assignments.
- Preserve existing checkpoints and legacy migration behavior; never replace an established checkpoint with the latest job merely because the scanner encounters an error.
- Distinguish pre-tracking jobs from recoverable or ambiguous jobs within the tracking period. Preserve unresolved records and provide an explicit recovery path rather than silently discarding them.
- Deduplicate repeated warnings while retaining meaningful state changes and retrying recoverable failures.
- Test clean installation with old history, a first valid multi-tool print, repeated scans, restart, equal end timestamps, missing G-code, incomplete assignments, assignment changes during printing, interrupted jobs, history-window gaps and failed registry writes.
- Verify that historical baseline hours, nozzle and extruder lifetime, and independent maintenance records are preserved; confirm that live estimates are not credited twice.

The clean-install baseline fix was implemented in diag.18 and has regression coverage plus Creator 5 Pro hardware verification. The additional edge cases listed above remain useful future test coverage; they are not evidence that the original clean-install defect remains open.

### Spoolman connection test discrepancy (P1)

On the same clean installation, Save URL, Orca network approval and Verify URL enabled normal spool retrieval and synchronization. Test Connection continued to report that the host required plugin reactivation and network approval, even after restarting Orca Slicer. Investigate the diagnostic path versus the normal retrieval path; the underlying cause has not been established. Do not weaken or bypass Orca's permission checks. Add regression coverage for approved and unapproved hosts, URL verification, restart and genuine connection failures.

### Maintenance and input follow-up

`FFZSync/extruders.py` uses a 90-day history window for automatic fan interval calculations. Insufficient coverage can prevent automatic calculation; the proposed commissioning-date and historical lifetime fallback remains unimplemented. In the clean setup test, 274.95 printer hours were distributed across four extruders as 68.7375 hours each, while the initial Feed Motor Gear usage since service remained zero. Preserve the distinction between historical lifetime, tracked usage and service baselines. Pressing Enter in the initial extruder setup saves immediately; future UI changes should make that behavior explicit and regression-test dependent calculations.

## 10. Obtain the Source Code

Clone the repository:

```bash
git clone https://github.com/SnowmanDK/FFZ-Sync.git
cd FFZ-Sync
```

Alternatively, download the source archive from GitHub.

Create a separate development branch before making changes:

```bash
git checkout -b feature/my-change
```

## 11. Prepare the Build Environment

On Windows, create a Python virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install or update the required build tools:

```powershell
python -m pip install --upgrade pip setuptools wheel build
```

If PowerShell prevents activation, the virtual environment's Python executable can be invoked directly:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel build
```

The standalone Python environment is suitable for package building and supported regression tests.

It does not replace the Orca Slicer runtime environment.

## 12. Python Syntax Validation

Run syntax validation from the repository root:

```bash
python -m compileall FFZSync tests setup.py
```

This checks whether the Python source can be compiled.

It does not verify runtime behavior, hardware compatibility or Orca Slicer API compatibility.

Resolve all syntax errors before building a release.

## 13. Python Regression Tests

Run the existing Python regression suite:

```bash
python -m unittest discover -s tests -v
```

The original diag.17 source distribution contained the following Python test files:

```text
test_diag5.py
test_diag6.py
test_diag7.py
test_diag8.py
test_diag9.py
test_diag10.py
test_diag16.py
test_decimal_locale.py
```

The suite includes tests for selected tracking, maintenance and input-handling functionality.

Some tests load individual modules or extract functions from the main implementation without requiring a running Orca Slicer instance.

### Historical diag.17 Test Result

The original diag.17 source distribution was tested on December 2, 2026; this result is historical and is not the diag.20 CI result.

Result:

```text
Ran 24 tests
OK
```

This confirms that the discovered Python regression tests passed in the test environment.

It does not establish complete test coverage or verify every plugin feature.

## 14. JavaScript Regression Test

The existing JavaScript reconnect regression test can be executed using Node.js:

```bash
node tests/test_reconnect.js
```

The expected successful result is:

```text
Reconnect test passed
```

This test passed against the original diag.17 source distribution on December 2, 2026.

The test contains an isolated synchronization availability implementation and simulated UI elements.

It does not execute the complete packaged user interface directly.

When changing reconnect behavior, review both the actual UI implementation and the regression test.

## 15. Embedded JavaScript Syntax Validation

JavaScript is embedded in the HTML user interface.

Node.js cannot directly syntax-check an HTML document as JavaScript.

The inline JavaScript must first be extracted into JavaScript files.

For example, the following Python script can extract inline script blocks from the packaged UI:

```python
from html.parser import HTMLParser
from pathlib import Path


class ScriptExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            attributes = dict(attrs)
            script_type = attributes.get("type", "").lower()
            self.active = (
                "src" not in attributes
                and script_type in (
                    "",
                    "text/javascript",
                    "application/javascript",
                    "module",
                )
            )
            if self.active:
                self.scripts.append([])

    def handle_endtag(self, tag):
        if tag.lower() == "script":
            self.active = False

    def handle_data(self, data):
        if self.active:
            self.scripts[-1].append(data)


source = Path("FFZSync/ui.html")
parser = ScriptExtractor()
parser.feed(source.read_text(encoding="utf-8"))

output = Path("build/js-check")
output.mkdir(parents=True, exist_ok=True)

for index, script in enumerate(parser.scripts, start=1):
    destination = output / f"script_{index}.js"
    destination.write_text(
        "".join(script),
        encoding="utf-8",
    )
    print(destination)
```

Save this as a temporary development script and run it from the repository root.

Then validate each extracted JavaScript file.

For example:

```bash
node --check build/js-check/script_1.js
```

Repeat for all extracted scripts.

If ES module scripts are introduced, validate them using the appropriate Node.js module configuration.

Syntax validation does not replace testing inside Orca Slicer.

## 16. Version Numbering

FFZ Sync uses separate human-readable and Python-compatible version identifiers.

For diag.20:

| Location | Version |
|---|---|
| FFZ Sync control panel | 1.5.0-beta.20-diag.20 |
| Plugin metadata (`FFZSync/config.json`) | 1.5.0-beta.20-diag.20 |
| Python package metadata | 1.5.0b20.dev20 |
| Release tag | v1.5.0-beta.20-diag.20 |

The Python package version must comply with PEP 440. Previous diag.17–diag.19 identifiers in this guide describe historical builds and must not be used for diag.20 packaging.

When preparing a new release, search the complete source tree for previous version identifiers and update all applicable references.

Do not overwrite previously published packages with modified builds using the same version identifier.

## 17. Building the WHL Package

From the repository root, execute:

```bash
python -m build --wheel
```

Alternatively, use:

```bash
python -m pip wheel . --no-deps --wheel-dir dist
```

The resulting WHL file should be placed in the `dist` directory.

For diag.20, the expected filename is:

```text
ffzsync-1.5.0b20.dev20-py3-none-any.whl
```

The actual filename is generated from Python package metadata.

Do not manually rename the WHL file to an invalid Python wheel filename.

## 18. Verify the WHL Contents

A WHL file is a ZIP-format archive.

Inspect its contents using:

```bash
python -m zipfile -l dist/ffzsync-1.5.0b20.dev20-py3-none-any.whl
```

Verify that the archive includes the required runtime files:

```text
FFZSync/__init__.py
FFZSync/extruders.py
FFZSync/config.json
FFZSync/ui.html
```

Also verify:

- Python distribution metadata.
- Correct package version.
- Correct author information.
- Appropriate license information.
- Required license notices.
- Absence of private runtime data.
- Absence of unintended development files.

A successfully built WHL package is not proof that the plugin will load or operate correctly inside Orca Slicer.

## 19. Source Distribution

A complete FFZ Sync release should provide both:

- An installable WHL package.
- Corresponding source code.

The original experimental source archive naming convention is:

```text
FFZ_Sync_1.5.0-beta.20-diag.20_Experimental_Source.zip
```

The complete source archive should include:

- Python source files.
- HTML, CSS and JavaScript source.
- Plugin metadata.
- Build configuration.
- Regression tests.
- Documentation.
- Version history.
- License information.

Exclude:

- Virtual environments.
- Python cache files.
- Temporary build directories.
- Personal configuration files.
- Personal component registries.
- Diagnostic logs.
- Credentials.
- Private network information.

The GitHub repository snapshot may also be used as a corresponding source archive when it contains everything required to reproduce the distributed build.

The standard Python source distribution generated by `python -m build --sdist` should not automatically be assumed to contain every file in the complete development source archive.

## 20. Hardware Integration Testing

Before publishing a new release, test the plugin inside a compatible Orca Slicer installation.

Recommended test scenarios include:

### Installation and Configuration

- Clean plugin installation.
- Upgrade from an earlier version.
- Existing configuration preservation.
- Printer-specific plugin activation.
- Printer and Spoolman network permissions.
- Orca Slicer restart.

### Filament Synchronization

- Initial manual synchronization.
- Auto Apply.
- Spool replacement.
- Printer profile changes.
- Exact user preset matching.
- Exact system preset matching.
- Normalized preset matching.
- Generic material fallback.
- Unknown material handling.
- Mixed filament channel protection.

### Physical Component Tracking

- Single-tool print.
- Multi-tool print.
- Physical nozzle reassignment.
- Completed print recovery.
- Cancelled print recovery.
- Interrupted print recovery.
- Orca Slicer restart during printing.
- Printer restart.
- Duplicate usage prevention.
- Manual lifetime corrections.

### Maintenance Manager

- Independent component lifetime values.
- Independent maintenance records.
- Manual service registration.
- Fan maintenance interval calculation.
- Feed Motor Gear maintenance baseline.
- Existing historical operating hours.
- Decimal input using commas and periods.

### Network Reliability

- Temporary Moonraker outage.
- Temporary Spoolman outage.
- Connection restoration.
- Repeated connection failures.
- Diagnostic log behavior.
- Preservation of pending tracking information.

### User Interface

- Light theme.
- Dark theme.
- Narrow windows.
- Wide windows.
- Collapsed diagnostics.
- Expanded diagnostics.
- Different supported channel counts.

### December 2, 2026 — Creator 5 Pro clean-install validation

The December 2 diag.17 hardware session confirmed local WHL installation and activation, initial network permission approval, component setup without Spoolman, subsequent Spoolman URL verification, manual synchronization, Auto Apply after a spool change, and Spool Quick Edit updating the remaining weight in Spoolman. Physical nozzle assignment and independent nozzle tip cleaning service registration were also exercised. Two four-tool prints confirmed usage registration after the manual history checkpoint recovery used during diag.17 investigation; the second required no manual intervention. The clean-install history baseline fix was subsequently implemented in diag.18 and verified separately. Diag.20 resolver hardware tests are documented in the project handover and release validation records. The false Spoolman Test Connection failure, initial gear baseline defect and insufficient fan history remain unresolved. These results do not validate other printer models or every interrupted-print recovery scenario.

Clearly distinguish actual hardware testing from automated or simulated testing.

## 21. Release Checklist

Before publishing a new version:

- [ ] Review all source code changes.
- [ ] Update the human-readable version.
- [ ] Update the Python package version.
- [ ] Update both plugin metadata files.
- [ ] Verify both ui.html copies are consistent.
- [ ] Update VERSIONS.md.
- [ ] Update relevant documentation.
- [ ] Validate Python syntax.
- [ ] Validate embedded JavaScript syntax.
- [ ] Run Python regression tests.
- [ ] Run JavaScript regression tests.
- [ ] Verify existing data compatibility.
- [ ] Perform relevant hardware integration tests.
- [ ] Review known issues.
- [ ] Review license compatibility.
- [ ] Review source code for sensitive information.
- [ ] Build the WHL package.
- [ ] Inspect the WHL contents.
- [ ] Prepare the corresponding source archive.
- [ ] Verify package filenames and version consistency.
- [ ] Prepare release notes.
- [ ] Publish the GitHub release.

Do not describe a release as stable solely because automated regression tests pass.

## 22. Future Development

The current experimental development build is **1.5.0-beta.20-diag.20** (Python package `1.5.0b20.dev20`). The first-install history baseline fix was implemented in diag.18 and verified on the Creator 5 Pro. The remaining maintenance improvements originally planned for diag.18 are deferred and documented in [Known Issues](../KNOWN_ISSUES.md).

Future work can address the maintenance baselines, printer lifetime limitations, Spoolman Test Connection discrepancy and additional hardware compatibility. The project is maintained on a low-activity basis as time permits; see the [Development Roadmap](ROADMAP.md) for suggested priorities.

See [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) for details.

## 23. License and Attribution

FFZ Sync is licensed under the GNU General Public License v3.0.

Private use, commercial use, modification and redistribution are permitted under the terms of the GPLv3.

When distributing modified versions, comply with the applicable corresponding-source and license-notice requirements.

Preserve existing copyright notices and attribution.

Copyright © 2026 SnowmanDK.

Originally created and developed by **SnowmanDK**.

See the [LICENSE](../LICENSE) file for the complete license terms.

---

**FFZ Sync — Created by SnowmanDK**