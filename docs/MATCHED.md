# Does the tester need to see the draft?

Hiding the draft reduced repeated inputs on these tasks. It exposed **no additional failing drafts**. A second reader still needs a useful strategy for finding risks. The original Coder-B prompt, which asked for specific risks and explanations, addressed a different question.

[Inspect the pairs offline](../index.html#matched) · [Fixed protocol](../examples/matched/protocol.json) · [Recorded responses](../examples/matched/calls.json) · [Full results](../examples/matched/summary.json)

![The workbench compares the same draft and first three checks with two second looks](matched-study.png)

## What changed

We used **every** original Solo first draft from the seven-task, three-seed study. That gives 21 draft instances and 13 distinct source hashes. We fixed the plan and wrote it to disk before querying the model. This is a local protocol record, without external timestamp certification.

Each condition got the same task, first three Solo inputs, instructions and strict JSON schema for three more inputs. One could see the draft. The masked condition omitted that section. Both used fresh requests to the same local Qwen2.5-Coder-7B-Instruct-Q4_K_M model. The first condition alternated across pairs. Each request used its original seed (17, 59 or 103), temperature 0.1 and a maximum of 640 output tokens. The collection ran sequentially, with a 120-second request timeout and no retry. A revealed draft adds prompt tokens.

Each batch has three slots, including any repetitions. We compare typed arguments and result indexes. For example, `True` and `1` are different inputs. We counted a slot as repeated if the input had already occurred in the first three or earlier in the second batch of that arm. An invalid batch counts as zero new catches. It is recorded separately and contributes no valid slots. Both arms returned 21 valid batches.

The primary outcome was **a draft passing the original three checks and failing at least one of the new three**. Four draft instances already failed the initial suite. All other 17 passed both second looks. Thus there were zero pairs uniquely caught by either side and zero new catches shared by both. This says nothing about general correctness.

## Second looks and repairs

| What the test writer saw | Repeat slots | Additional drafts caught | Patches | External checks before → after |
| --- | ---: | ---: | ---: | ---: |
| Contract, inputs and draft | 21/63 | 0 | 4 | 56 → 57 of 63 |
| Contract and inputs | 7/63 | 0 | 4 | 56 → 57 of 63 |

Only a failed six-input suite qualified for a single repair call. Each author got the same instructions and only their own failed checks, with no diagnosis. If a reply was unusable, the protocol kept the original draft and marked the rejection. All eight patches could run. Each arm gained its one point on the same primality draft at seed 17. External results never went into the prompt or decided whether to accept a patch. `factorial(-1)` appeared in the generated and external inputs on all three seeds. Removing those three overlaps leaves both conditions at 54/60.

## What if the reviewer supplies a diagnosis?

This is a separate intervention. We selected every original Solo draft for which the static rule fired and a fixed set of nine probes failed. The probes came from the first three Solo inputs, the three paired Tester inputs and the three paired Coder-B inputs. We removed role labels and findings. Each arm got the same code, failure text, model, temperature, seed, schema-free code response and one attempt. Only one prompt appended the static advice. The first arm alternated. Results show shared checks followed by external checks.

| Check-in seed | Original | Without advice | With advice |
| --- | ---: | ---: | ---: |
| 17 | 6/9 · 2/3 | 6/9 · 2/3 | 9/9 · 3/3 |
| 59 | 7/9 · 2/3 | 7/9 · 2/3 | 9/9 · 3/3 |
| 103 | 6/9 · 2/3 | 6/9 · 2/3 | 9/9 · 3/3 |

All three plain replies returned the original source. With the hint the model checked membership using the same case-folded key it stored. **This is one known failure pattern** on two distinct draft texts. We designed the rule after seeing this kind of bug. The findings show that the rule changed the patch here. They cannot estimate its value on unfamiliar tasks.

## What it cost

All 56 calls returned a usable response. The numbers below cover new calls only. They exclude the original drafts, local evaluation and server startup. Timings come from a shared development computer, so use them as an execution log. No speed advantage is implied.

| Phase | Condition | Calls | Prompt tokens | Output tokens | Seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| Propose inputs | Draft visible | 21 | 4,335 | 969 | 310.2 |
| Propose inputs | Draft hidden | 21 | 3,053 | 999 | 266.8 |
| Repair | Draft visible to tester | 4 | 1,273 | 221 | 49.5 |
| Repair | Draft hidden from tester | 4 | 1,252 | 221 | 44.8 |
| Shared failures | No hint | 3 | 1,101 | 162 | 31.8 |
| Shared failures | Hint | 3 | 1,218 | 171 | 31.0 |

## What the original input swap measures

This separate, retrospective comparison reuses [the 378 previously checked outcomes](../examples/replication/two-way.json). The first three inputs stay fixed on each draft. The second three are chosen from a different recorded source, which had its own prompt, context and response format. No new generation or repair takes place.

| Draft | First three | Second three | Drafts with any failure |
| --- | --- | --- | ---: |
| Solo | Solo | Solo repeated | 4/21 |
| Solo | Solo | Tester | 4/21 |
| Solo | Solo | Coder-B | 7/21 |
| Crew | Tester | Coder-B | 1/21 |
| Crew | Tester | Solo | 2/21 |

All three extra Solo catches were the same Boolean error in Fibonacci. The reverse example is the prime draft at seed 59. In the workbench, use **Experiments → Inspect one pair**. These examples tell you whose input mattered. The new matched experiment isolates access to code while holding the role prompt fixed. Neither analysis shows that an independent agent will always find more bugs.

## Reproduce locally

From the source folder, run the following offline. The first command reconstructs every expected request, checks request fingerprints, runs all probes and patches in bounded workers, and compares the result with the shipped summary. The second prints those results in detail.

```sh
python -m agentcrew.matched
python -m agentcrew.matched --json
```

In **Experiments → Same draft, equal slots**, select any task and seed. Choose **Recheck both**, then **Compare the exact selection prompts**. Look at the common instructions, shared inputs and the code appended to just one request. No new model call occurs. Recorded text and token counts document what was saved. Local replay cannot authenticate a provider.

For a new collection, start a [local model endpoint](LIVE.md) using the model alias above on numeric loopback. Set `AGENTCREW_LOCAL=1`, `AGENTCREW_SCHEMA=1`, `AGENTCREW_MODEL` and `AGENTCREW_API_BASE`. The collector requires a new directory, refuses remote endpoints, uses no API key and writes a running log. It will issue 42 selection calls, up to 42 repair calls and six diagnosis calls for the archived three eligible examples. Actual calls and wall time depend on the replies. Keep new results separate.

```sh
python -m agentcrew.collect_matched my-new-study
python -m agentcrew.matched --data my-new-study --json
```

The bundled study used the local weights and runtime checked by the release launcher. The model and runtime are separate downloads. An identical seed cannot guarantee identical generations across machines. There was no independent task author or second model family. Several contracts and external checks recur across seeds. The prime prompt also left negative values underspecified. The small counts here are descriptive.
