# Osaurus source status and contribution routes

The source-access research below dates to **November 15, 2026**. [PR #12](https://github.com/qayshp/osaurus-arm64-assist/pull/12) added the drafts on December 10. They are proposals. No forum post, upstream issue, PR or comment was sent during their preparation. Recheck the Windows documentation, source availability and contribution rules before using either draft.

Two short drafts are ready below. Each one stands alone and keeps to one idea. Check for an existing topic before you post, and do not post both to the same place.

## Draft 1: feature request for the Windows app

Post to [Feature Requests](https://community.osaurus.ai/c/feature-requests/8). Title: **Windows ARM64: a supported route for NPU prompt processing and CPU generation**

### Problem

On a Snapdragon Windows laptop, the prompt is slow to process on the CPU and the reply is fast to generate. The NPU is good at the first part and the CPU is good at the second. Some models can do both: process the prompt on the Hexagon NPU, move the state once, and generate the reply on the CPU.

The Windows documentation says the local engine can choose CUDA, Vulkan or CPU. It does not describe Hexagon assistance, and it does not say whether an outside provider may own native NPU inference. A user therefore cannot tell if a loopback provider is a supported boundary or an unsupported workaround.

This is not a request to make the NPU the default. The result depends on the model, the prompt length and the output length.

### Evidence

The November 14–15, 2026 tests used one Surface Laptop 7 with Snapdragon X Plus, Hexagon v73, 16 GB of RAM and Windows 11 ARM64. The [test environment](../evidence/environment.json) had Osaurus for Windows 1.0.3 installed. The native prototype timed Raptor 0.7 4B Q6_K outside Osaurus with a 2048-token context, 512 input tokens and 128 output tokens. The table gives medians from three runs after one warm-up.

| Path | First text | Complete reply |
|---|---:|---:|
| CPU | 4.44 s | 13.21 s |
| NPU offload | 0.82 s | 11.45 s |
| NPU prompt, CPU generation | 0.86 s | 9.48 s |

The same path costs more to start. Runtime-ready took 13.58 s against 3.87 s on the CPU, and peak full working set was 10.37 GiB against 7.21 GiB. Ornith Q4 used a different split, keeping expert operations on CPU while the NPU handled supported remaining work. It helped short extraction and made a 128-token reply slower. Full NPU loading of Ornith Q2 failed with `fastrpc_mmap` error `0x00000200`.

A [separate November 18 check](osaurus-1.0.4-compatibility.md) on Osaurus for Windows 1.0.4.0 verified Raptor Hybrid routing at 8192 tokens. It did not repeat the speed comparison.

### Smallest reproduction

The helper is a community project, not an Osaurus component. It installs a loopback OpenAI-compatible provider on `127.0.0.1:8082` and registers it as **NPU Hybrid**.

1. Select Raptor 0.7 4B Q6_K under **NPU Hybrid**.
2. Send one prompt with a long input and a short reply.
3. Read the helper's authenticated `GET /metrics` before another request runs. Under `last_request`, check `model`, `requested_mode`, `actual_mode` and `fallback_reason`. For a native handoff, also check `last_request.context_length` and the transfer size and stage timings under `last_request.metrics`. A delegated reply reports `actual_mode: osaurus-native`.

### Ask

1. Is a custom OpenAI-compatible loopback provider the supported route for native accelerator work on Windows ARM64?
2. Should the app read the actual configured context and the execution metadata from that provider, so a user can see which path ran?
3. Do maintainers want a versioned external-engine contract, or should a signed Hexagon runtime be managed by Windows Osaurus itself?

## Draft 2: engineering proposal for maintainers

This is the short form. The full outline, with the failure cases and the open questions, is in [the native integration proposal](native-integration-proposal.md).

### Problem

A Snapdragon laptop shares one pool of RAM between the CPU, the Adreno GPU and the Hexagon NPU. The best device for a request depends on the model, the quantizer, the prompt length, the output length and whether the model is already loaded. One “use the accelerator” switch cannot express that.

Three paths need to stay separate: full NPU offload, CPU expert work with NPU assistance, and NPU prompt processing followed by a CPU handoff. A silent CPU fallback must stay visible, or a slow run looks like a fast one.

### Suggested contract

1. A versioned engine manifest: CPU architecture, device family, supported tensor types, the pinned native runtime, payload checksums and signed-DSP prerequisites.
2. Per-model profiles that name the split, the real context limit, threads, power mode and cache types.
3. A memory budget that counts both contexts during a handoff, and that shows the loading peak.
4. Separate stage timings: model construction, prompt processing, first text, the state copy, continuation and the complete reply.
5. A lifecycle with cancellation, one request at a time where needed, memory-pressure refusal, idle unload, crash reporting and an explicit fallback.
6. Only the tool and JSON features that are tested, advertised as tested.

### Evidence

On one 16 GB Surface Laptop 7 with Snapdragon X Plus and Hexagon v73, the warmed Raptor Q6_K prototype processed 512 input tokens and generated 128 output tokens in a median 9.48 s with handoff, 11.45 s with NPU offload and 13.21 s on CPU. Handoff reduced the median by 28.2% versus CPU. In a separate fresh-process arithmetic check, handoff took 21.96 s to the first small answer against 5.26 s on CPU. Across loading and inference, the handoff process's full working set peaked at 10.37 GiB. The [benchmark tables](benchmarks.md) keep the slower and failed runs next to the faster ones, and [the methodology](methodology.md) gives the exact workloads and timing boundaries.

### Ask

- Which Windows repository or contribution process should an outside backend contributor use?
- Would a versioned external-engine manifest suit the app, or is a native signed runtime the better place for this work?
- Would tested Windows setup and benchmark documentation be accepted on its own, without a native change?

The related [extension-host request](https://community.osaurus.ai/t/windows-plugin-extension-support-with-a-versioned-host-api/38) asks for a broader host contract. Keep that question separate, because the forum asks for one idea per topic.

## What is public and what remains unknown

The public [osaurus-ai/osaurus repository](https://github.com/osaurus-ai/osaurus) contains the macOS Swift application and is MIT licensed. Its [contribution guide](https://github.com/osaurus-ai/osaurus/blob/main/docs/CONTRIBUTING.md) describes Apple Silicon, macOS and Xcode development. That is a usable public contribution target for the Mac implementation; it is not the Windows C#/WinUI implementation.

The public [documentation repository README](https://github.com/osaurus-ai/osaurus-docs/blob/master/README.md#osaurus-for-windows) describes Windows separately and references `osaurus-ai/winsaurus`. The GitHub API returned 404 for that repository during the original investigation and again on December 13, 2026. A 404 leaves the repository's location, access policy and any future source release unresolved.

The [public Windows documentation baseline](https://github.com/osaurus-ai/osaurus-docs/blob/master/windows-baseline.json) references a Windows release branch/commit but still describes an older 0.1.9 baseline, reviewed November 3. The locally tested app was 1.0.3. Do not treat the documentation baseline as a current release inventory.

The [About page](https://osaurus.ai/about), refreshed again before publication, explicitly identifies the **Mac app** as MIT licensed and open source. The [download page](https://osaurus.ai/download) also labels the Mac download open source and sends Windows users to the Store. Those statements do not establish the Windows implementation's source-release policy. The checked sources did not supply a usable public Windows checkout or an official future source-release date. No checked official statement established that Windows must remain closed forever. A maintainer clarification is needed rather than inferring either a promise or a permanent refusal.

## Where to ask

The official [Windows announcement](https://osaurus.ai/blog/windows-beta) directs feedback to the community. The administrator's [Windows welcome topic](https://community.osaurus.ai/t/welcome-to-the-osaurus-for-windows-beta-read-this-first/17) distinguishes:

| Need | Official community route |
|---|---|
| A new native inference/backend feature | [Feature Requests](https://community.osaurus.ai/c/feature-requests/8) |
| Windows bugs or general Windows feedback | [Windows Beta](https://community.osaurus.ai/c/support/windows-beta/11), using the relevant feedback tag |
| Configuration/how-to questions | [Support](https://community.osaurus.ai/c/support/7), tagged for Windows |

The [Feature Requests introduction](https://community.osaurus.ai/t/about-the-feature-requests-category/13) asks for one idea per topic and adding a use case to an existing matching idea. Search before posting. A related existing topic is [Windows plugin/extension support with a versioned host API](https://community.osaurus.ai/t/windows-plugin-extension-support-with-a-versioned-host-api/38). It requests an extension contract; the checked thread was not an implementation commitment or an NPU roadmap.

The public Mac contribution guide also offers a [GitHub feature-request template](https://github.com/osaurus-ai/osaurus/issues/new?template=feature_request.yml), [Discussions](https://github.com/osaurus-ai/osaurus/discussions) and [Discord](https://discord.gg/osaurus). For a Windows-native engine change, the dedicated community forum is the clearest first route. Ask maintainers which code repository or supported adapter boundary they want before preparing a native app patch.

The [public Windows documentation directory](https://github.com/osaurus-ai/osaurus-docs/tree/master/windows) is a separate possible contribution target for tested setup documentation. Its licensing and contribution rules must be checked independently; this project links to it rather than copying its content under an assumed Mac-app license.

## Why the companion boundary is useful now

The [Windows quick start](https://docs.osaurus.ai/windows/quickstart) supports custom OpenAI-compatible providers. An explicit loopback companion can therefore be useful without modifying Windows Osaurus. Its [local engine documentation](https://docs.osaurus.ai/windows/models#the-engine) describes Auto choosing CUDA, Vulkan or CPU; it does not document an automatic Hexagon assistance policy.

The provider should advertise its **actual configured context**, such as 2048, rather than a model's much larger training limit. The [remote-provider metadata contract](https://docs.osaurus.ai/remote-providers#provider-metadata-and-multimodal-input) and [context-metadata issue 2970](https://github.com/osaurus-ai/osaurus/issues/2970) explain why positive metadata matters. The installed Windows schema and observed API behavior remain authoritative where Windows and Mac documentation differ.

The Windows CLI can merge a provider-only configuration without pruning unrelated sections. The [CLI reference](https://docs.osaurus.ai/windows/cli#osaurus-config) distinguishes ordinary merging from explicit pruning. Removal should inspect a fresh export and remove only the owned provider; it should not replay an old full configuration over later user changes. Executable backend installation is separate from an Osaurus content bundle, as the [Windows import reference](https://docs.osaurus.ai/windows/cli#osaurus-import) explains.

## A separate source-policy question

Do not mix this question with the two drafts above. It asks about source access, not about inference. Post it only if the earlier topics do not answer it.

A separate source-policy question can ask:

> The public documentation describes the Windows app as a separate implementation and references winsaurus, but a usable public checkout was not located. What is the canonical source location and intended licensing/source-release policy for the Windows C#/WinUI app? How can outside contributors add or maintain an inference backend today: through an external provider, a supported host API, documentation, or a native app patch?

This is a request for clarification, not an assertion about a policy that has not been published. Neither draft above, nor this question, has been posted.

## Library contributions and the originating PR

[llama.cpp PR 29052](https://github.com/ggml-org/llama.cpp/pull/29052) concerns a Windows ARM64 build/release path for the existing Hexagon backend. It does not select Osaurus profiles or implement per-request NPU-prefill/CPU-decode handoff. A signed, version-matched runtime and a higher-level inference policy are related but separate work.

After discussion, possible library work includes a stable manifest for pinned backend/ABI/runtime versions, exposing Windows loading/repack/tensor-placement controls in GenieX's public model configuration, or a reusable and tested phase-handoff interface in llama.cpp. Each belongs with its own maintainers and contribution rules. A community companion can supply a minimal reproducer and evidence without making an automated upstream submission or claiming that app maintainers have agreed to integrate it.
