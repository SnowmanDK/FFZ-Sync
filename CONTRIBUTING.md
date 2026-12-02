# Contributing to FFZ Sync

Thank you for your interest in contributing to FFZ Sync.

FFZ Sync was originally created and developed by **SnowmanDK** and is being made publicly available to allow the community to benefit from the existing functionality and continue its development.

## Project Status

Active development by the original author has been discontinued.

Community contributions, bug fixes, improvements and independent forks are welcome.

Pull requests, issue reports and feature requests may not receive an immediate response. Acceptance of contributions and future releases are not guaranteed.

## Ways to Contribute

You can contribute by:

- Reporting reproducible bugs.
- Testing FFZ Sync on different Flashforge printer models.
- Improving hardware compatibility.
- Fixing existing bugs.
- Implementing new features.
- Improving the user interface.
- Adding regression tests.
- Improving documentation.
- Reviewing code and identifying potential security issues.
- Helping other users through GitHub Discussions.

## Reporting Bugs

Use the Bug report template in the GitHub Issues section.

Provide relevant information about your environment, including:

- FFZ Sync version.
- Flashforge printer model.
- Orca Slicer version.
- Zmod version.
- Spoolman version.
- Operating system.
- Steps to reproduce the issue.
- Expected and actual behavior.
- Relevant screenshots and diagnostic logs.

Never include passwords, API keys, private network addresses or other sensitive information.

## Suggesting Features

Use the Feature request template in the GitHub Issues section.

For larger architectural changes, compatibility questions or development proposals, consider starting a discussion before implementing the changes.

## Development Workflow

1. Fork the repository.
2. Clone your fork to your development environment.
3. Create a separate branch for your changes.
4. Implement the proposed changes.
5. Add or update relevant regression tests.
6. Run the existing test suite.
7. Check Python and JavaScript syntax.
8. Update the relevant documentation.
9. Update VERSIONS.md.
10. Submit a pull request describing your changes.

Keep unrelated changes in separate pull requests whenever possible.

## Development Principles

Contributors should preserve the following design principles unless a documented and justified change is proposed.

### Printer Compatibility

- Focus on Zmod-enabled Flashforge printers.
- Do not assume compatibility with unrelated printer ecosystems.
- Clearly distinguish verified hardware compatibility from experimental support.
- Preserve support for configurations with one to four filament channels where applicable.
- Treat modified eight-channel configurations as experimental until properly validated.

### Filament Synchronization

Preserve the established filament preset matching priority:

1. Exact user preset.
2. Exact system preset.
3. Normalized user preset.
4. Normalized system preset.

Apply the same priority when considering generic presets of the same material type.

Unknown materials must never silently fall back to PLA.

Mixed filament channels must remain protected from automatic replacement.

### Component Tracking

- Keep physical nozzle and extruder usage tracking independent.
- Preserve physical component identities when assignments change.
- Prevent duplicate usage registration.
- Preserve existing lifetime values and service history.
- Clearly distinguish estimated usage from measured operating time.
- Do not assume that physical nozzle replacements can be detected automatically.
- Protect active and pending print checkpoints from automatic cleanup.

### Configuration and Permissions

- Do not modify Orca Slicer's global configuration files.
- Respect Orca Slicer's network permission system.
- Store FFZ Sync configuration and tracking data separately.
- Preserve existing user data when introducing configuration changes.
- Avoid unnecessary network requests and repetitive diagnostic messages.

### User Interface

- Maintain compatibility with light and dark themes.
- Preserve responsive layouts.
- Keep diagnostic information understandable.
- Clearly distinguish warnings, errors and informational messages.
- Support both commas and periods in applicable decimal input fields.
- Keep user-facing terminology consistent.

## Testing Requirements

Before submitting changes:

- Run all existing Python regression tests.
- Add tests for new functionality and bug fixes.
- Validate Python syntax.
- Validate embedded JavaScript syntax.
- Check relevant configuration and metadata files.
- Verify that existing user data is preserved.
- Document any hardware testing performed.
- Clearly identify functionality that has not been hardware-tested.

Do not describe functionality as verified if it has only been tested using simulated data.

## Versioning and Releases

Keep version information consistent across:

- Plugin metadata.
- FFZ Sync control panel.
- Python package metadata.
- VERSIONS.md.
- WHL installation package.
- Source distribution archive.

Python package versions must comply with PEP 440.

Release notes should clearly describe changes, known limitations and compatibility status.

## Documentation

Project documentation and version history should be maintained in English to make the project accessible to the international community.

Documentation should clearly explain:

- Installation requirements.
- Configuration procedures.
- Hardware compatibility.
- Experimental functionality.
- Known limitations.
- Data storage and backup requirements.
- Relevant safety considerations.

## License and Attribution

FFZ Sync is licensed under the GNU General Public License v3.0.

By submitting contributions for inclusion in this project, you agree that your contributions may be distributed under the project's GPLv3 license.

Contributors must have the necessary rights to submit their contributions.

Preserve existing copyright and attribution notices.

When distributing modified versions, comply with the applicable GPLv3 requirements, including providing corresponding source code and preserving required license notices.

Private and commercial use are permitted under the terms of the GPLv3.

The original author's intention is for FFZ Sync to remain freely available to the community.

**Original creator and developer: SnowmanDK**

**Copyright © 2026 SnowmanDK**

See LICENSE for the complete license terms.

## Community Conduct

Be respectful, constructive and helpful.

Disagreements about technical implementation should focus on the code and its behavior rather than the individuals involved.

Use GitHub Issues for specific bugs and feature requests, and GitHub Discussions for general questions, community support and development discussions.

Thank you for helping preserve and improve FFZ Sync.