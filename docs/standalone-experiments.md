# Standalone engines and SSD streaming

These are historical Windows ARM64 experiments on the reference Surface. The helper ships none of these servers. Use [the companion benchmarks](benchmarks.md) to evaluate Hybrid. The prompts, contexts, cache policies, clocks and binaries here differ.

## Why keep these separate?

Ornith 1.5 35B Q4_K_M is a 20.22 GiB mixture-of-experts model. The [GGUF inventory](../evidence/inferssd-0.1.4-windows-prism.json) shows 256 experts with eight selected per token. About 20 billion bytes are routed expert tensors. The inventory includes the prediction block and describes storage, not RAM use. Streaming the selected weights from SSD can address capacity. It still costs reads and cache space. Raptor Hybrid accelerates prompt processing and transfers state to the CPU. Combining those techniques would need a compatible runtime and a measured benefit on the same task.

## InferSSD under Windows emulation

- **Nov 16, 2026** · [0.1.4, 02ed6a8](https://github.com/wici-ai/inferssd/releases/tag/v0.1.4) ran x64 binaries under Prism. Ornith failed before readiness on `blk.40.ssm_conv1d.weight`. The small Qwen CPU control recovered the arithmetic and invoice values with extra formatting. All three Adreno Vulkan controls gave garbled text, even with flash attention off and then F16 disabled too. The [receipt](../evidence/inferssd-0.1.4-windows-prism.json) separates estimates in the catalog from measurements. Those estimates cannot establish model support or speed.
- **Nov 19** · [0.1.5, da97fc9](osaurus-1.0.4-compatibility.md#inferssd-015-follow-up) skipped the unused prediction block. After a memory-reserve stop a CPU retry loaded Ornith and answered two short prompts. Vulkan still failed the Qwen check. These results cover x64 engine packages. Native ARM64, NPU execution and an Osaurus route were untested.

## BigMoeOnEdge on native Windows ARM64

The [41-run ledger](../evidence/bigmoeonedge-windows-arm64.csv) retains 17 completed runs, 23 external memory stops and one rejected cache configuration. Read the [column definitions](../evidence/README.md#standalone-windows-records) before comparing speeds.

| Upstream record | Finding and limit |
|---|---|
| [0.46.1 report #697](https://github.com/Helldez/BigMoeOnEdge/issues/697) | On the 38 → 32 Ornith test, CPU finished in 37.973 s and Hexagon prefill plus CPU in 68.033 s. Device validation contributed to startup. HTP0 handled 34 prompt tokens. The isolated setup kept the engine's host DLL and used the signed v73 DSP files and catalog from [GenieX 0.11.0](https://github.com/qualcomm/GenieX/releases/tag/v0.11.0). This historical combination does not change the helper's runtime lock. |
| [Adreno report #739](https://github.com/Helldez/BigMoeOnEdge/issues/739#issuecomment-7868909792) and [#936](https://github.com/Helldez/BigMoeOnEdge/issues/936) | The device layout needed 860,672 bytes in an 860,162-byte slot. Automatic selection could fall back to CPU. Check actual device tokens. This was an OpenCL staging problem distinct from the Vulkan output above. |
| [Memory follow-up #817](https://github.com/Helldez/BigMoeOnEdge/issues/817) | The 0.50.0 partial run left 77 rows. With 0.51.2, capped retries completed while stock auto still hit the external guard. A separate 0.52.0 unguarded diagnostic completed with only 4.05 MiB sampled available at the low point. Keep guards enabled. Different starting headroom confounds version comparisons. |
| [0.53.0 report #852](https://github.com/Helldez/BigMoeOnEdge/issues/852) | A guarded attempt stopped before first text. Three later community passes completed 38 → 256 tokens in 144.150, 89.148 and 81.858 s. The third explicitly requested overlap, already selected automatically on pass two. All six completed 0.53.0 rows report zero device prefill tokens. |

The separate historical Defender-off series had different RAM and fitted caches. Pass two took 83.597 s, 5.551 s less than the corresponding community run. This does not isolate scanner cost. Keep security protections on. Compare identical prompts, device counters, starting RAM and actual cache budgets before drawing conclusions about any newer build.

### Synthetic prompts

**Ornith Q4_K_M** used the community essay prompt. The shorter output budget on the two matched runs is intentional.

> Write a long detailed essay about the history of computing including its origins its key milestones the people involved and the future directions of the field

**Qwen3-0.6B Q4_0** used a separate 80 → 64 control. CPU, OpenCL and HTP0 prefill with CPU generation completed in 1.549, 7.065 and 3.295 s respectively. Generation speed alone would miss the last path's startup cost.

> Write a detailed history of computing. Start with mechanical calculation and early programmable designs. Explain how vacuum tubes and transistors changed computer design. Discuss the growth of personal computing, networking, and mobile devices. Describe how operating systems and storage evolved, then suggest two plausible future directions. Use clear prose and separate the periods with short headings.

## Other isolated checks

The [standalone receipts](../evidence/standalone-checks.json) cover three different checks. Dates here come from local file timestamps.

- **Nov 25** · GenieX 0.12.0 requested NPU and logged Hexagon and HTP0. The 28 → 11 arithmetic reply was correct but ignored the number-only constraint. The logs do not measure per-operation placement or validate upgrading [the pinned 0.11.0 runtime](../runtime.lock.json).
- **Dec 1** · BigMoeOnEdge 0.51.0 CPU served normal and streamed Qwen answers and returned 401 for unauthenticated model discovery. This was direct HTTP. No Osaurus registration was tested there.
- **Dec 1** · A separate Windows registration probe recorded Start visibility, watcher startup, manual health, an unchanged Startup shortcut and removal of the test installation, Start shortcut and Installed apps entry. The source revision is unknown. Use [#22](https://github.com/qayshp/osaurus-arm64-assist/issues/22) for candidate acceptance.
