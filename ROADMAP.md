# Osaurus ARM64 Assist roadmap

Osaurus owns the chats, model files and settings. The helper should make local acceleration easy to try and tell you which engine answered. A successful reply alone cannot establish that Hexagon ran.

See [status and verification](docs/status.md) for what works today and [open issues](https://github.com/qayshp/osaurus-arm64-assist/issues) for active work. The later version numbers below describe proposed milestones. They carry no release dates.

## 0.1.10 · Reliability and usability

The [milestone](https://github.com/qayshp/osaurus-arm64-assist/milestone/1) covers accurate tray feedback, installed build identification, backup restoration, actionable fallback reasons, isolated signing and a reproducible 8K routing check.

Before publishing, [verify the candidate on Windows ARM64](https://github.com/qayshp/osaurus-arm64-assist/issues/22). Confirm an upgrade preserves existing chat links, observe the tray during a busy request and unload, and verify both direct and Osaurus-routed answers with fresh handoff evidence. Keep physical results separate from CI fixtures.

## 0.2 · Multi-turn conversations

[Measure prefix caching and queuing](https://github.com/qayshp/osaurus-arm64-assist/issues/23) with repeated, extended and edited histories, tool results, separate chats and overlapping requests. Check correctness and cancellation before comparing latency, memory and 429s. Keep one inference slot. Leave caching off and queue time at zero by default until measurements justify changing them.

## 0.3 · Compatibility and distribution

[Reproduce setup on a clean machine](https://github.com/qayshp/osaurus-arm64-assist/issues/24). Separate verified hardware and model combinations from predictions. Test approved DSP provisioning, upgrade, sleep, resume and removal. Evaluate trusted signing with an authorized signer. Any shareable diagnostics should be opt-in and free of private data.

## 1.0 · Everyday reliability

Aim for repeatable installation, predictable model discovery, recoverable updates and multi-turn tool workflows on documented hardware. Users should be able to diagnose a fallback without reading logs or maintaining a second set of model preferences.

## Research and scope

[Energy per completed task](https://github.com/qayshp/osaurus-arm64-assist/issues/25) is an open question. Report slower and failed runs alongside improvements. Keep SSD streaming engines and [native integration](docs/native-integration-proposal.md) exploratory. Neither is a release dependency.

The helper's scope is local inference. Osaurus retains model, chat and tool management. An agent runtime such as Pi could be an external client. Hosting an agent platform here is out of scope. The [standalone engine trials](docs/standalone-experiments.md) document why SSD streaming remains separate.

Update this page when priorities or acceptance criteria change. Record measurements in [evidence](evidence/README.md) and use issues for individual tasks.
