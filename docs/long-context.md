# Raptor hybrid beyond 2K

The former 2048-token cap was the companion's validation policy. Raptor's model metadata and the native runtime support larger allocations, but that alone does not establish correct NPU inference or enough memory on a 16 GB laptop. Version 0.1.4 uses **8192 tokens on Auto** for `spark2_5` Q6_K hybrid and accepts an explicit source context up to **16384**. Other native strategies remain at 2048.

Set **16384 in the Raptor local-model context setting in Osaurus** to use 16K. Leave it on Auto for 8K. No companion profile registration or second context setting is required. Above-ceiling explicit contexts use Osaurus's original engine rather than being clamped silently. Fixed benchmark aliases keep their configured values.

## What was tested

All documents and conversation histories are synthetic. A deterministic shipping document places separate eight-digit approval codes at its beginning, middle and end. The conversation version puts the first code in an early user turn and adds many intervening turns. The requested answer is a JSON object with the three exact codes. Seed 42 and complete synthetic requests/answers are retained in the receipts. These are extraction/retention checks, not a comprehensive model-quality evaluation.

| Native context and load policy | Actual input tokens | Output tokens | Quality and execution checks |
|---|---:|---:|---|
| [4K hybrid, repack on](../evidence/raptor-context-4k.json) | 3141 / 3232 | 39 | 2/2 passed |
| [8K hybrid, repack on; CPU control](../evidence/raptor-context-8k-repack.json) | 6216 / 6379 | 39 | Hybrid 3/4 passed; fourth hit the 1 GiB commit guard. CPU 4/4 passed |
| [8K hybrid, repack off](../evidence/raptor-context-8k.json) | 6216 / 6379 | 39 | 4/4 passed, including repeated requests |
| [16K hybrid, repack off](../evidence/raptor-context-16k.json) | 12366 / 12685 | 39 | 2/2 passed |

Passing also requires the actual configured native context, `actual_mode: hybrid`, no stock-engine fallback, positive serialized state bytes and transfer time, and more than one generated token so continuation runs after the handoff. An allocated large context with a short prompt is insufficient. The [test provenance](../evidence/raptor-context-provenance.json) also records an earlier 4K capacity attempt with 3072 input tokens and 16 requested output tokens. It ended in `RemoteDisconnected` before a result was recorded. The cause remains unknown. The two successful 4K extraction checks in the table came later.

The [installed 0.1.4 check](../evidence/raptor-context-installed.json) also exercised automatic 8K selection with repacking off. The direct request used 6379 input and 39 output tokens. The same synthetic history through Osaurus used 6533 input and 32 output tokens. Both returned the three expected codes and reported a Hybrid handoff without fallback.

A separate [near-boundary capacity test](../evidence/raptor-context-16k-boundary.json) passed two measured runs with **16128 input and 32 generated tokens** in a 16384-token hybrid context. Those deterministic random-token runs exercise nearly the entire cache and CPU handoff; they do not establish answer quality. Their state transfers were about 675 MiB.

## Memory and speed tradeoff

The hybrid route holds NPU and CPU contexts and temporarily serializes populated KV state between them. Raptor uses a mixture of sliding-window and full attention. State grows with supplied history, and the model's much larger training-context metadata is not a promise of practical NPU capacity on this laptop.

CPU weight repacking adds another substantial allocation. At 8K with repacking enabled, one of four repeated hybrid requests crossed the configured **1 GiB available-commit floor**, returning HTTP 503. With repacking disabled, all four passed and the minimum sampled available commit was about **2.47 GiB**. The quantization and model file did not change. Memory samples describe the entire system, not isolated per-model RAM; background activity can change them.

For Raptor hybrid above 4096, the backend therefore selects `repack:false` when the source has no explicit repack preference. An explicit source `repack:true` there delegates to Osaurus to preserve the preference. This can reduce continuation speed: the resident 8K hybrid document request took **17.32 s**, and the conversation cases took **24.80 / 24.33 s**. The corresponding repacked CPU control took **131.37 s** for the resident document and **125.43 / 126.21 s** for conversation. Those are this specific short-output workload, with different load policies and variable system conditions, not a universal speed ratio.

The larger-context checks use compact sliding-window storage (`swaFull:false`). Full-window storage above 2K delegates to Osaurus as well: it expands the cache substantially and is outside this validated hybrid memory policy.

The 8K hybrid cold document request took **36.55 s**, including **14.70 s** loading. The 16K cold document request took **50.31 s**, including **10.84 s** loading; its resident conversation request took **39.09 s**. At 16K the populated handoff state was about **543–554 MiB**. Full load and inference stages are retained, rather than mixing load time with resident response time.

Physical RAM remains tight: the near-boundary 16K run briefly sampled only about **4 MiB of available physical RAM**, despite roughly 2 GiB available commit. Paging and background activity can affect responsiveness. This is why 8K is the default and 16K is an explicit choice, not a comfortable-memory or stress-test certification.

## Boundaries

By default, every request clears the KV cache and reprocesses the supplied history. Keeping weights resident avoids reloading them; it does not reuse the previous turn's prompt cache. Set `"prompt_cache": true` in the configuration and restart the helper to keep the shared leading tokens between requests. The switch is off by default. When it is on and the runtime can remove the cache after the shared prefix, the next request reuses that prefix and decodes one token again. With the switch off, or without that runtime support, the context is cleared as before. More context permits longer conversations, but new tokens still incur prefill and transfer work. Input, template, tool definitions and output must all fit the configured context.

To check reuse, read `last_request.metrics.reused_prompt_tokens` after two related requests. [Check prompt-prefix reuse on the laptop](model-sharing.md#check-prompt-prefix-reuse-on-the-laptop).

The quality client uses JSON output, which the server validates before emitting text chunks. Its client first-text time therefore measures validated-object delivery. Engine first-token, prefill, transfer and continuation timings remain separately available. These checks do not measure energy, battery life, physical NPU utilization counters or long-duration stability.

## Reproduce the workload

Run `python tools/context_acceptance.py --help` from a [prepared checkout](../CONTRIBUTING.md#source-checks). Even a dry run reads a profile and checks the configured context. To inspect the synthetic prompts without an installation, HTTP or model loading, use this disposable PowerShell fixture.

```powershell
$Fixture = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
$ConfigPath = Join-Path $Fixture.FullName 'fixture.json'
'{"models_source":"fixed","models":[{"id":"fake","mode":"hybrid","context":4096}]}' |
    Set-Content -LiteralPath $ConfigPath -Encoding ascii
python tools/context_acceptance.py --dry-run --config $ConfigPath --model fake --context 4096 --output (Join-Path $Fixture.FullName 'workload.json')
```

Expect `dry_run: true`, zero executed cases and `passed: null`. The generated file contains the synthetic workloads. For a live check use a real [fixed profile](model-sharing.md#fixed-profiles-for-experiments) with matching context and the owner's permission. Keep prompt reuse off to reproduce the historical tests. A CPU comparison requires the same model file and context. Record loading policy separately. The optional exact-token performance tests measure a different workload from the text-answer checks.
