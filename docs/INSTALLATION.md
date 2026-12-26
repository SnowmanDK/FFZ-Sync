# FFZ Sync — Installation Guide

> **Development update (diag.25):** Automatic activity calculations use the previous 30 completed calendar days, including idle days. The current day is excluded. FFZ refreshes the calculation daily when Moonraker is reachable and sufficient history is available. If refresh fails, the last valid result is retained; manual intervals remain available. No lifetime-average fallback is used. The 90-day descriptions below refer to the released diag.20 baseline, not the current development implementation.


**Version: 1.5.0-beta.20-diag.20**

Originally created and developed by **SnowmanDK**.

## 1. Introduction

This guide explains how to install, configure, update and uninstall FFZ Sync.

FFZ Sync is an experimental Orca Slicer plugin for Zmod-enabled Flashforge 3D printers.

Please read the [Known Issues and Limitations](../KNOWN_ISSUES.md) before installing the plugin.

## 2. System Requirements

### Required Software

| Software | Requirement |
|---|---|
| Orca Slicer | Version 2.5.0 or newer with Python plugin support |
| Zmod | Compatible version with the required printer interfaces |
| Moonraker | Accessible from the computer running Orca Slicer |
| Spoolman | Version 0.27.1 or newer for filament synchronization; optional for component-only operation |

The primary development and testing environment was Windows with Orca Slicer 2.5.3.

The exact minimum compatible Zmod version has not been fully established.

Spoolman 0.27.1 or newer is required for custom filament type support. Spoolman is not required for physical component management alone.

Zmod's native AFC integration is used for compatible filament synchronization configurations. The older AFC Lite implementation is not a mandatory requirement.

### Supported and Experimental Printers

| Printer | Compatibility status |
|---|---|
| Flashforge Creator 5 Pro | Primary tested platform |
| Flashforge Creator 5 | Expected compatibility |
| Flashforge Adventurer 5M | Experimental |
| Flashforge Adventurer 5M Pro | Experimental |
| Flashforge AD5X | Experimental |

Additional hardware testing is required for printer models other than the Creator 5 Pro.

Modified eight-channel configurations are experimental.

### Useful Resources

- [Orca Slicer](https://github.com/OrcaSlicer/OrcaSlicer)
- [Zmod](https://github.com/ghzserg/zmod)
- [Spoolman](https://github.com/Donkie/Spoolman)
- [Moonraker](https://github.com/Arksine/moonraker)
- [Fluidd](https://github.com/fluidd-core/fluidd)
- [Klipper](https://github.com/Klipper3d/klipper)

FFZ Sync does not install or configure these applications automatically.

## 3. Before Installation

Verify that:

- Your printer is running a compatible Zmod installation.
- Moonraker is accessible over your local network.
- Orca Slicer has Python plugin support.
- Spoolman is installed and accessible if filament synchronization is required.
If filament synchronization is required, also verify that:

- Filament spools are correctly registered in Spoolman.
- AFC lanes contain the correct spool assignments.
- Suitable filament presets are available in Orca Slicer.

FFZ Sync synchronizes existing information between these systems. It does not replace their original configuration procedures.

### Existing OrcAFC Installations

FFZ Sync was previously developed under the name OrcAFC.

If OrcAFC is already installed:

1. Disable the old OrcAFC plugin.
2. Remove it from the Orca Slicer plugin manager if no longer required.
3. Restart Orca Slicer if necessary.

Do not run OrcAFC and FFZ Sync simultaneously.

Automatic migration of old OrcAFC settings is not supported.

## 4. Download FFZ Sync

Visit the official GitHub Releases page:

https://github.com/SnowmanDK/FFZ-Sync/releases

Locate the release for:

**v1.5.0-beta.20-diag.20**

Download the following installation package:

`ffzsync-1.5.0b20.dev20-py3-none-any.whl`

### Which File Should I Download?

| File type | Purpose |
|---|---|
| WHL | Installation in Orca Slicer |
| Experimental Source ZIP | Complete development source package |
| GitHub Source code ZIP | Repository source snapshot |
| GitHub Source code TAR.GZ | Alternative repository source snapshot |

Most users only need the WHL file.

Do not extract or rename the WHL file before installation.

## 5. Install the Plugin

1. Start Orca Slicer.
2. Open the Orca Slicer plugin manager.
3. Select the option to install a local plugin package.
4. Browse to the downloaded FFZ Sync WHL file.
5. Install the package.
6. Activate FFZ Sync for the appropriate printer profile.
7. Restart Orca Slicer if requested.
8. Select your Zmod-enabled Flashforge printer.
9. Open the FFZ Sync control panel.

The exact appearance and terminology of the plugin manager may vary between Orca Slicer versions.

### Installation screenshots

![Install local plugin](images/install-local-plugin.png)

*Select the local plugin installation option.*

![Select WHL package](images/install-select-wheel.png)

*Select the downloaded WHL package without extracting it.*

![Installed plugin](images/plugin-installed.png)

*FFZ Sync installed but not yet activated.*

![Activated plugin](images/plugin-activated.png)

*FFZ Sync activated in Orca Slicer.*

### Printer-specific Activation

Where supported by Orca Slicer, activate FFZ Sync only for compatible printer profiles.

FFZ Sync is intended for Zmod-enabled Flashforge printers and should not be assumed to support unrelated printer ecosystems.

## 6. Network Permissions

Orca Slicer controls network access permissions for plugins.

FFZ Sync may request permission to communicate with:

- The printer's Moonraker service.
- The configured Spoolman server.

These are separate network services and may require separate permission approvals.

Only approve requests for addresses that you recognize and intend to use.

FFZ Sync does not bypass Orca Slicer's permission system.

![First activation permission request](images/plugin-permissions-first-start.png)

*Review the permissions requested during first activation. The exact addresses and permissions depend on your configuration.*

If printer access is not granted automatically, use **Request Printer Access** where available.

If Spoolman permission verification fails, use the available verification controls or reactivate the plugin if required.

## 7. Configure Spoolman

If you only intend to use component tracking and maintenance management, you may leave Spoolman unconfigured and proceed to section 11.

Open the FFZ Sync settings or initial setup screen.

![Settings before Spoolman configuration](images/settings-no-spoolman.png)

Enter the base URL of your Spoolman server.

Example:

`http://spoolman.example.local:7912`

Replace this example with the actual address and port of your Spoolman installation.

Do not append individual API endpoints such as `/api/v1/spool`.

### Save and Verify

1. Enter the Spoolman server URL.
2. Click **Save URL**.
3. Approve the Orca Slicer network permission request if displayed.
4. After approval, click **Verify URL** when it replaces Save URL.
5. Confirm that Active Filament Channels appear and that FFZ Sync retrieves the correct spool information.

A temporary Spoolman outage does not necessarily mean that the saved configuration is incorrect.

![Spoolman network permission request](images/spoolman-permission-request.png)

![Verify Spoolman URL](images/spoolman-verify-url.png)

![Completed Spoolman setup](images/spoolman-setup-complete.png)

### Known Test Connection defect

In the tested diag.17 installation, **Test Connection** continued to report `Connection failed: Spoolman host requires plugin reactivation and network approval` even after successful URL verification, spool retrieval and an Orca Slicer restart. Test Connection is not required to complete the setup. Verify actual spool retrieval and synchronization instead. Do not dismiss a connection error if spool retrieval also fails.

![False Test Connection error](images/spoolman-test-connection-failed.png)

See [Known Issues](../KNOWN_ISSUES.md) for details.

### Experimental Operation Without Spoolman

Spoolman is required for filament synchronization.

Component management without Spoolman was verified on the Creator 5 Pro during clean-install testing. Moonraker must remain accessible. Filament synchronization is unavailable until Spoolman is configured. Single-tool operation without AFC data remains experimental and requires additional hardware testing.

## 8. Verify Printer and AFC Connectivity

Before enabling automatic synchronization, verify that FFZ Sync can retrieve information from the printer.

Check:

- Moonraker connection status.
- Spoolman connection status.
- Detected AFC lanes.
- Assigned spool IDs.
- Filament manufacturer and material information.
- Remaining filament weight.
- Available Orca Slicer filament channels.

On a four-tool Creator 5 Pro, the expected physical tool positions are S1, S2, S3 and S4.

The number of detected channels depends on the printer and selected Orca Slicer configuration.

### Incorrect Spool Assignments

If FFZ Sync displays an incorrect spool, verify the spool assignment in the printer's AFC interface or Fluidd.

FFZ Sync relies on the information reported by the printer and Spoolman.

An incorrect physical spool assignment may also cause filament consumption to be recorded against the wrong spool.

Always verify spool assignments before printing.

## 9. Perform the First Manual Synchronization

Keep Auto Apply disabled during initial configuration.

1. Verify that the correct printer profile is selected.
2. Verify all detected filament channels.
3. Confirm that the reported filament matches the physically installed spool.
4. Click **Sync All Channels**.
5. Inspect the resulting Orca Slicer filament presets.
6. Review any warnings or skipped channels.

FFZ Sync will attempt to locate suitable existing filament presets.

If no appropriate preset is available, the affected channel may be skipped.

Unknown materials must not silently fall back to PLA.

Mixed filament channels are intentionally protected from automatic replacement.

FFZ Sync displays spool colors retrieved from Spoolman, but cannot change Orca Slicer filament channel colors automatically. The current Orca Slicer plugin API does not expose this operation. This is an external API limitation, not a FFZ Sync synchronization defect. Adjust the channel colors manually in Orca Slicer when necessary.

## 10. Enable Auto Apply

Once manual synchronization has been verified, Auto Apply can be enabled.

Auto Apply monitors filament information and applies supported preset changes automatically.

The polling interval can be configured in FFZ Sync settings.

Enabling Auto Apply establishes a synchronization baseline. It should not be treated as a replacement for the initial manual synchronization.

Auto Apply is disabled by default on a clean installation. Enabling it does not immediately reconcile existing filament selections; use **Sync All Channels** for that purpose. Subsequent filament identity changes can trigger automatic synchronization.

The Sync on Printer Profile Change option can also reconcile filament presets when the selected Orca Slicer printer profile changes, provided that Auto Apply is enabled.

Always verify the selected filament presets before slicing or printing.

## 11. Configure Physical Nozzles

Open the Nozzle Manager.

Create an entry for each physical nozzle you wish to track.

Where applicable, configure:

- A recognizable nozzle name.
- Nozzle diameter.
- Existing accumulated operating hours.
- Maintenance interval.
- Current physical tool assignment.

Assign the installed physical nozzles to the appropriate tool positions.

For example:

| Tool position | Physical nozzle |
|---|---|
| S1 | Nozzle A |
| S2 | Nozzle B |
| S3 | Nozzle C |
| S4 | Nozzle D |

These are example names only.

### Important

FFZ Sync cannot automatically detect physical nozzle replacements.

Whenever a nozzle is moved, replaced, removed or reinstalled, update its assignment manually.

The recorded lifetime belongs to the physical nozzle, not simply its current tool position.

![Physical nozzle assignment](images/nozzle-assignment-complete.png)

### Initial history tracking

The first-install history checkpoint issue found in diag.17 was fixed in diag.18. A clean installation on the Creator 5 Pro established a safe baseline and subsequently registered job usage without the old historical job blockage. Existing installations with previously blocked or manually edited checkpoints are not automatically repaired. See [Known Issues](../KNOWN_ISSUES.md) for details.

## 12. Configure Extruder Tracking

Open the Extruder Manager or the corresponding Maintenance Manager view.

Where supported, enter existing extruder operating hours before relying on accumulated usage information.

Moonraker history may not contain the printer's complete lifetime.

If the printer's native Device Info provides a more complete total, this information can be useful when establishing historical operating-hour estimates.

Do not assume that every extruder has operated for the printer's entire recorded print time.

During the tested initial setup, the printer lifetime of 274.95 hours was distributed equally across four installed extruders, giving 68.7375 hours each. This is an initial estimate, not measured historical usage for each extruder. Use known individual lifetime values where available.

### Decimal Operating Hours

Decimal input accepts commas and periods.

| Hours and minutes | Decimal hours |
|---|---|
| 1h 15m | 1.25 |
| 1h 30m | 1.50 |
| 1h 45m | 1.75 |
| 274h 57m | 274.95 |

Entering `274.57` does not mean 274 hours and 57 minutes.

**Important:** Pressing Enter in the initial extruder setup can immediately save the entered values. Review the total, number of installed extruders and resulting estimates before confirming.

### Known Maintenance Limitations

The initial Feed Motor Gear maintenance baseline and automatic fan maintenance interval calculations remain known limitations in diag.20.

The initial feed gear service baseline is set to the entered extruder lifetime, so the service counter starts at zero rather than reflecting earlier usage. Automatic fan intervals require at least 90 days of Moonraker history; manual interval configuration is available. A configurable printer commissioning date is not implemented in diag.20.

Review [Known Issues and Limitations](../KNOWN_ISSUES.md) before relying on these maintenance calculations.

## 13. Configuration and Data Storage

FFZ Sync stores its settings and tracking information separately from Orca Slicer's global configuration.

On Windows, the FFZ Sync data directory is:

`%APPDATA%\OrcaSlicer\FFZ Sync\`

To open this directory:

1. Press Windows + R.
2. Enter the path above.
3. Press Enter.

The directory may contain:

- Plugin settings.
- Physical nozzle information.
- Extruder tracking information.
- Component maintenance records.
- Print progress checkpoints.
- Diagnostic information.

These files may contain private information.

Do not upload your personal FFZ Sync data directory to GitHub or share it publicly without reviewing its contents.

## 14. Backing Up FFZ Sync

Before updating, uninstalling or replacing the plugin:

1. Close Orca Slicer.
2. Locate the FFZ Sync data directory.
3. Copy the complete directory to a safe backup location.
4. Keep the backup until the new installation has been verified.

Backing up only the WHL installation package does not preserve your personal tracking information.

The plugin package and your accumulated component usage data are separate.

## 15. Updating FFZ Sync

Different FFZ Sync versions may appear as separate plugin entries in Orca Slicer.

The recommended update procedure is:

1. Close Orca Slicer and back up the FFZ Sync data directory.
2. Restart Orca Slicer.
3. Disable the currently installed FFZ Sync version.
4. Remove the old plugin package through the plugin manager.
5. Install the new WHL package.
6. Activate the new version for the appropriate printer profile.
7. Restart Orca Slicer if requested.
8. Verify the displayed plugin version.
9. Verify printer and Spoolman connectivity.
10. Verify physical nozzle assignments, operating hours and maintenance records.
11. Test manual filament synchronization before enabling Auto Apply.

Do not run multiple FFZ Sync versions simultaneously.

Do not delete the separate FFZ Sync data directory unless you intentionally want to remove its stored information.

Data compatibility between future versions must be verified by their respective developers.

## 16. Uninstalling FFZ Sync

To remove the plugin:

1. Back up your FFZ Sync data directory.
2. Disable FFZ Sync in Orca Slicer.
3. Remove the plugin through the plugin manager.
4. Restart Orca Slicer if requested.

If you also want to remove personal FFZ Sync settings and tracking information, locate the separate FFZ Sync data directory and remove it manually after creating a backup.

Deleting this directory may permanently remove recorded operating hours, component assignments, maintenance history and diagnostic information.

## 17. Troubleshooting

### FFZ Sync Does Not Appear

- Verify that your Orca Slicer version supports Python plugins.
- Verify that the WHL package was installed successfully.
- Verify that FFZ Sync is activated.
- Check whether activation is restricted to a different printer profile.
- Restart Orca Slicer.

### Moonraker Connection Fails

- Verify that the printer is powered on.
- Verify network connectivity.
- Check that the correct printer profile is selected.
- Verify that Moonraker is accessible.
- Check Orca Slicer's network permissions.
- Review FFZ Sync diagnostic logs.

### Spoolman Connection Fails

- Verify that the Spoolman server is running.
- Verify the configured URL and port.
- Check network connectivity.
- Verify Orca Slicer's network permissions.
- Use the available URL verification controls.
- Review diagnostic logs.

If **Verify URL** succeeds and actual spool information is retrieved, a failing **Test Connection** alone may be the known false error described in section 7.

### Incorrect Number of Filament Channels

- Verify the selected Orca Slicer printer profile.
- Verify the printer's AFC configuration.
- Check the number of filament channels in Orca Slicer.
- Allow the plugin to complete its initial data retrieval.
- Review channel mismatch warnings.

### Filament Presets Are Not Updated

- Verify that suitable filament presets exist.
- Verify the manufacturer and material information in Spoolman.
- Check whether the channel is a protected mixed filament channel.
- Verify Auto Apply settings.
- Try manual synchronization.
- Review diagnostic logs for skipped channels.

### Operating Hours Appear Incorrect

- Verify physical nozzle assignments.
- Verify manually entered operating hours.
- Check decimal input values.
- Consider whether historical G-code or Moonraker records are missing.
- Review the known limitations of G-code-based usage estimation.

If repeated `nozzle_history_scan_blocked` warnings prevent new jobs from being recorded, preserve the FFZ Sync data directory and diagnostic logs and consult [Known Issues](../KNOWN_ISSUES.md). The diag.18 clean-install fix does not automatically repair inconsistent checkpoints on existing installations. Do not reset component lifetimes or delete the registry to clear this warning.

### Maintenance Information Appears Incorrect

Review the remaining maintenance limitations affecting automatic fan intervals and Feed Motor Gear baselines in [Known Issues](../KNOWN_ISSUES.md).

Do not reset component lifetime values simply to clear a maintenance warning.

Always follow official Flashforge maintenance recommendations.

## 18. Getting Help

For general questions, community assistance and configuration discussions:

https://github.com/SnowmanDK/FFZ-Sync/discussions

For reproducible bugs and feature requests:

https://github.com/SnowmanDK/FFZ-Sync/issues

When sharing diagnostic logs, remove passwords, API keys, private network addresses and other sensitive information.

Development by the original author continues on a low-activity basis as time permits. There is no fixed release schedule, and response times or future support cannot be guaranteed. Future updates, bug fixes and technical support are not guaranteed.

## 19. License and Attribution

FFZ Sync is licensed under the GNU General Public License v3.0.

See the [LICENSE](../LICENSE) file for the complete license terms.

Copyright © 2026 SnowmanDK.

Originally created and developed by **SnowmanDK**.