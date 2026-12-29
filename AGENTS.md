# Working on Osaurus ARM64 Assist

This community helper exposes a local OpenAI-compatible provider to Osaurus for Windows. Raptor Hybrid uses Hexagon for prompt processing and the first token, then copies state once for CPU continuation. Osaurus owns the models, chats and supported preferences. The helper manages its own worker.

## Start here

1. Read [status and next work](docs/status.md). Check the actual branch, changes, upstream head and relevant open work before using the dated checkpoint. Consult the [roadmap](ROADMAP.md) for direction and update it when agreed priorities change.
2. Use [CONTRIBUTING](CONTRIBUTING.md) for the source map, isolated setup, checks and evidence rules. Follow the link for your task. The [README](README.md) is the user and installation guide.
3. Work from a checkout, separate from a running installation. Preserve existing changes. Do not run setup, upgrade or uninstall as a test shortcut.

## Constraints

- Keep service traffic on loopback. Preserve authentication, stable provider and model IDs, explicit fallback reporting and user settings. Filtering discovery must leave saved chats usable.
- Keep a single inference slot across native and delegated requests. Respect residency, memory limits and worker ownership. A provider selection or correct answer alone does not prove acceleration. [Verify the route](docs/support-and-troubleshooting.md#check-which-engine-answered).
- Keep the Python bindings, native core, host and DSP files matched to [the runtime lock](runtime.lock.json). Treat signed DSP provisioning and drivers as separate owner-managed prerequisites. Never weaken Windows security for a test.
- Keep keys, config exports, private logs, weights, binaries and personal paths out of Git. Obtain permission for live machine changes, publishing and upstream submissions. A push to `main` can update opted-in installations.

## Before finishing

Run the [source checks](CONTRIBUTING.md#source-checks) in a disposable environment. Report failures, skips and unrun hardware checks separately. Use the relevant Windows checks for lifecycle or installer changes.

Update the affected guide, decision rationale and verification record in the same change or PR. For significant work, refresh [status](docs/status.md) with the date, tested revision, scope, remaining uncertainty and next check. Distinguish installed, running and published versions, including update triggers when relevant. Link the issue or receipt instead of duplicating it. Keep slower runs and failures.

Preserve new findings in [reviewed evidence](CONTRIBUTING.md#publishing-evidence) or a short linked note. A local script, ignored build output or chat alone cannot carry a handoff. Check attribution, logs and shared artifacts for unintended disclosure. Routine edits need only relevant updates. Use the [documentation review](CONTRIBUTING.md#documentation-review) at milestones.
