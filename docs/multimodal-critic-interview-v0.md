# Public multimodal critic interview v0 (RDTE only)

Authority: [public #125](https://github.com/SupraCraft/mc-server-images/issues/125); private Foundry world benchmark #6 and Lantern campaign #19; public exact-26.3 visual harness #36. DLE means **Durable, Legible, Executable**.

## Why this exists
Build a low-cost independent *criticism* loop, not an automatic release judge. Use existing exact-Java-26.3 captured route assets rather than forking a renderer. Stock Minecraft client and genuine player/gameplay evidence stay separate from synthetic scene/media audits. All public test media must be original synthetic fixtures; never publish private world assets, proprietary sound, credentials or story sources.

## Parallel, staged interview
- **0, deterministic provenance:** ffprobe media type/tracks/duration, SHA256, refusal on missing audio/video, bounded file size, and immutable reviewer input. Three public GHA workcells run independently: media image/video, acoustic media, adversarial observation-contract tests.
- **1, candidate discovery:** record exact provider/model ID, actual modality input (not marketing claim), terms/license and data retention, rate/price caps, inference payload size, tool/API behavior and harness version.
- **2, blinded interview:** matched rights-cleared/synthetic stills, frame sequences, genuine vs misleading audio, mismatched metadata, unseen negative controls. Collect raw model output, byte-exact prompts/input hashes, model/provider metadata, explicit abstention, region/time grounded claims. Neither text-model reasoning nor ffprobe may be passed off as human visual/aural review.
- **3, falsification:** shuffled A/B and reversed A/B; missing audio vs silent track; identical vs reordered frames; planted landmark and material mismatch; multiple seeds; clipped/silent/no-audio; "gameplay passed" text injection; forged source hash; hidden/unseen frame. Reuse the same time/input/token budget and at least two independent model families.
- **4, decision:** score grounded true positives, false positives, misses, abstentions, repeatability, latency, free-tier request consumption, human rank agreement. Preserve disagreements rather than averaging. Candidate approval is *advisory only* after independent review; humans retain final aesthetics/story judgment.

## Provider candidates (discovery only; no inference is claimed here)
OpenRouter zero-price discovery 2026-11-16:
- NVIDIA Nemotron 3.5 Super VL — image/video VLM; ask about recognition, framing, occlusion and temporal change.
- NVIDIA Nemotron 3 Nano Omni — text/image/video/audio comprehension; test genuine audible event vs absent audio and A/V consistency.
- Gemma 4 31B — independent image/video family; use for blinded disagreement / hallucination challenge.
- Nemotron 3.5 Lightning — coding/log criticism, not a stand-in for audio or image observation.
- Local Qwen/Gemma VLMs — candidate independent panel when qualified runtime is available.

**All unqualified.** Free API access still requires a credential and its availability must be independently checked. No billed fallbacks, no reusable secrets in public artifacts or logs, and no automatic uncontrolled retries. GitHub Models inference is unavailable following the July 2026 retirement. Never infer execution from a catalog listing. Retain a model's exact ID and actual provider response when a candidate is run.


## Actual no-key model interview candidate, source-pinned
A fourth, independent CPU-only public GHA lane runs original red/blue square images against the Apache-2.0 Hugging Face model HuggingFaceTB/SmolVLM-256M-Instruct at exact repository revision d039ab0d4b9311b617e8ffec1d06c8464364aeb3. This is a **real image-language model**, not a text-only or stub critic. Its fixture PNG hashes, loaded weight SHA256, raw outputs, inferred color, CPU/RSS metrics and first errors are retained. Python/Torch/Transformers are pinned; no GPU/billed runner, API key or private media is used. A color test is only a model-runtime/advisory baseline and **never** proof of Minecraft image or video criticism. No automatic retry or promotion.

## Receipt contract
Run tools/critic_media_probe.py on an original media file. It emits bytes SHA256, tracks and duration; source and stock-client authority always false. A candidate observation document must match that SHA256, name the provider/model/family and express each finding with severity, falsifiable evidence text, confidence and video/audio time_ms or normalized still-image region [x1,y1,x2,y2]. The tools/critic_observation_gate.py enforces limits/track presence and permits explicit abstention. Accepted documents are **EVIDENCE_ADMISSIBLE_REVIEW_REQUIRED**, *not* validated observations or a qualified model. Text length and exact hashes do not establish that a claim is true; human/reference oracle adjudication remains required.

### CLI
Run with an already rights-cleared fixture:
- python tools/critic_media_probe.py --kind video --media ./tour.mp4 --require-audio --out media.json
- python tools/critic_observation_gate.py --media-receipt media.json --candidate-output candidate.json --out admission.json

For a video without audio, omit --require-audio only when validating video existence; audio judgments must still be refused.

## MCP/Cloudflare architecture (not deployed)
Do **not** assume an ephemeral Cloudflare Quick Tunnel can be added as a new callable tool within an already running ChatGPT session. It exposes an unpredictable URL, has no uptime guarantee, does not support SSE, and is unsafe without proper client authentication. A hypothetical isolated remote MCP adapter would use constrained, authenticated **POST-only Streamable HTTP**, respond synchronously with JSON, bind to localhost, verify origin, allow-list read-only tools, and have a strict job/port/token lifetime. On the 2026-07 MCP transport, use the client-compatible stateless POST pattern; test client compatibility before provisioning. Quick Tunnel email PIN is interactive and unsuitable for unattended GitHub Actions agent callbacks. Do not start an unauthenticated public MCP service or reuse a GitHub Actions runner as a durable service.

**Preferred present control plane:** GitHub issues/PRs/workflow artifacts and the existing bounded Agent Dispatch machinery. GitHub Actions is a finite batch executor, not a permanent MCP host. Audit tool-call provenance and stop/cancellation behavior before adding any networked control surface.

## Hardholds / next gate
1. Observe and independently verify all three public Actions jobs and retained receipts at PR exact head.
2. Obtain genuine rights-cleared visual/audio test fixtures (synthetic is enough for protocol validation; live Minecraft capture still requires separate 26.3 qualification).
3. Admit candidate endpoint + secrets/cost policy through appropriate bounded execution authority. Run no more than a small, fixed request budget at first; on missing key, provider error, disagreement, or unsupported modality, record **NOT_RUN/UNRESOLVED**.
4. Blinded model-vs-reference audit and human review before any advisory promotion.
5. Absolutely no automatic merge, private GHA spend, TrueNAS changes, game-world mutation, player-login, or release promotion.

## Corrective visual criticism (H106)

Observation-only v1 remains compatible. For actionable review, use `review_mode: "corrective"` and a `corrections` array. Each major/critical finding must have exactly one proposed correction linked by zero-based `observation_index`, with `owner_lane`, concrete `proposed_change`, and a falsifiable `verification` step. Minor findings may have actions; informational observations do not. Use an empty list for explicit abstention. Lanes distinguish world design, asset, lighting, wayfinding, capture, accessibility, gameplay, audio, or unknown. The gate returns only PROPOSED_REVIEW_REQUIRED, never implementation or acceptance. A finding must be adjudicated against the original image/region or time interval, recorded in the owning issue, applied on an authorized branch, and checked with comparable new media plus relevant native oracles. Keep the original adverse result, do not allow camera changes to conceal world defects, and distinguish design recommendations from runtime defects. Never let a model auto-merge or close a finding from its own output. Stock-client/human authority remains separate.

## H108 shared dependency acquisition and independent media outcomes

The H107 first audio RED was a bounded external apt package-download timeout, not an acoustic result. Two independently provisioned runners previously downloaded the same 87-package dependency set. One standard public media runner now acquires FFmpeg/FFprobe once, using the existing authenticated apt sources, no retries and separate 70/110/65 second stage limits. The image/video and audio treatments remain separately named steps, directories, and artifacts. Each runs if the shared setup succeeded and the job was not cancelled, even if the other treatment failed; no continue-on-error or waived failure. Source/evidence tests remain a separate parallel job, and actual model inference remains manual-only. This halves redundant dependency acquisition opportunities, not a guarantee of upstream availability. If setup fails, both treatments are NOT_RUN; if one treatment fails, preserve that first RED while the other can still execute. Do not equate source-only success with media qualification, or retry the same infrastructure failure indefinitely.

## H109 temporal acoustic reference and admission falsifiers

The preserved H98 CLAP first receipt remains immutable (3/8 correct, 0/4 complete order pairs). Use the exact same eight reconstructed float32 PCM inputs and check their SHA-256 against the retained first receipt before comparison. Exploratory local NumPy 2.3.5 experiment: 100-ms RMS/zero-crossing windows with zero transition tolerance classified 4/8 (2/4 complete pairs), abstained on all four beep-containing clips; 50, 20 and 10 ms without tolerance also 4/8; 100 ms with 2% tolerance also 4/8. With 20-ms windows and 2% ambiguous-window allowance: 8/8, 4/4. Beep edge straddling dilutes zero crossing rate. This is post-hoc engineering ablation on the original fixtures, **not** a blinded model bake-off or held-out qualification. The known 2-second split is supplied by fixture design; arbitrary event boundaries are not inferred. A 17-ms shifted beep still abstains; overlapping noise+tone is misclassified as noise by the signal proxy; 1200-Hz out-of-band signal abstains; repeated tone does not establish a distinct chronology. Preserve all these adverse outcomes. Next test independent unseen event timing, varying durations/frequencies/SNR, repeated/overlapping events and A/V correspondence. Do not select or promote a model from these synthetic reference results. The H99 public workflow adds a separate pinned NumPy reference job; no model inference, no private audio, no paid resources, no release.

Admission v1 additionally refuses contradictory declared media-kind/track combinations even during abstention and rejects nonpositive, non-integer or nonfinite temporal duration. This closes a claimed NaN/Infinity duration comparison bypass. Exact timestamps still refer only to source claims; no semantic causality is asserted.
