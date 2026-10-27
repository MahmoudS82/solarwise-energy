# Project Instructions

## Context

Read these files before implementation:

- docs/project-spec.md
- docs/calculation-methodology.md

Inspect existing code and source files before making assumptions.
Do not assume access to conversations outside this repository.

## Working Style

- Explain progress and important decisions in clear Egyptian Arabic.
- Write code, identifiers, and project documentation in English.
- Execute the requested milestone end to end.
- Keep changes focused and preserve unrelated work.
- Ask only when a missing decision materially blocks correctness.
- Explain the main files and data flow after each milestone.

## Engineering

- Use React + TypeScript for the frontend.
- Use Python + FastAPI for backend calculations and APIs.
- Do not add a separate Node backend without a demonstrated need.
- Keep authoritative energy and financial calculations in Python.
- Keep original source files unchanged.
- Do not hardcode API secrets in frontend code or tracked files.
- Document required configuration in an example environment file.
- Keep dependencies and architecture proportionate to the project.

## Data Integrity

- Never fabricate measurements or API results.
- Clearly label demo data, replay data, simulations, and measurements.
- Preserve data-quality flags.
- Track units, periods, timezones, and source assumptions.
- Do not silently substitute a different data source.
- Report missing or unsupported outputs.

## UI

- Follow the project design reference and specification.
- Use consistent units, colors, spacing, and typography.
- Implement loading, error, empty, stale, and offline states.
- Do not present reference-image numbers as project results.

## Verification

- Run checks appropriate to the change.
- Test meaningful energy, financial, and device-state behavior.
- Inspect the UI when changing visible behavior.
- Never claim a check passed unless it was actually performed.

## Handoff

At the end of each milestone:

- Summarize what works.
- List checks performed and their results.
- Explain how to run or inspect the result.
- State remaining limitations.
- Update relevant documentation.
- Suggest the next milestone.
