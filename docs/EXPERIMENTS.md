# What changed when another agent joined?

The [matched second-look study](MATCHED.md) separates visibility of the draft from static repair advice. It includes 56 further local model calls. The earlier cases below retain their original prompts, budgets and scoring.

## 1. Preserve the exact draft

The [solo model](../examples/runs/clean_checkins-solo.json) stored a folded key but checked membership with the original spelling. Its mixed-case test started with uppercase IDs. When the next scan was lowercase, it already matched the stored key. All six checks passed, including three repeated inputs.

The [paired crew](../examples/runs/clean_checkins-crew.json) had no access to the solo draft or its inputs. Its Coder-B proposed three cases. One started with lowercase `abc`, followed by uppercase `ABC`. The same solo function returned both spellings.

Run `python -m agentcrew --transfer`. It rechecks both source records, rebuilds the combined suite and executes each saved revision. The draft is identical down to the source text. No new model request is needed. The app compares each saved condition and both source records against a specific canonical JSON fingerprint before replay. Swapped labels, duplicate conditions and the older prompt run stop verification. These fingerprints detect substitutions relative to the bundled project. They cannot prove who sent a historical prompt.

| Saved conditions on one draft | Generated suite | External checks | Repair calls |
| --- | --- | --- | --- |
| Original self-checks | 6/6 | 2/3 | 0 |
| Add only B’s three probes, before repair | 8/9 | 2/3 | 0 |
| [Repair from the failure alone](../examples/transfer-control.json) | 9/9 | 2/3 | 2 |
| [Repair with the line-level diagnosis](../examples/transfer.json) | 9/9 | 3/3 | 1 |

The control changed both operations to `lower()`. German `Groß` and `GROSS` still produced two entries. The reviewer noticed that lookup and storage used different key expressions. With that hint, the model changed only the lookup to `trimmed.casefold()`. All three external checks passed.

We built the rule after observing this error. The diagnosis and control use the same repair prompt template and budget, with the static hint withheld from the control. The second attempt can also receive a warning about an unchanged patch. An [earlier repair prompt](../examples/transfer-before.json) returned the same faulty code twice. The follow-ups are exploratory and do not change the original scores.

![Comparing the two recorded repair paths](experiments.png)

### Separate the input sources

`python -m agentcrew.crossover` rechecks the six original records and runs three sets of inputs independently on the **same solo draft** for each task. This is a post-study comparison. [Inspect the records](../examples/crossover.json).

| Unchanged draft | Own tests passed | Paired Tester passed | Paired Coder-B passed |
| --- | ---: | ---: | ---: |
| Event check-ins | 6/6 | 2/3 | 2/3 |
| Fibonacci | 6/6 | 3/3 | 2/3 |
| Word count | 6/6 | 3/3 | 3/3 |

The paired Tester also caught the check-in bug. The clearest independent contribution was on Fibonacci. Only B proposed `True`, exposing a draft that returned `1` instead of raising `TypeError`. All three sets passed for word count. This comparison separates test selection from the quality of two different drafts.

## 2. Give a solo programmer the same call ceiling

This [three-task study](../examples/study.json) used a local Q4_K_M quantization of Qwen2.5-Coder-7B-Instruct with llama.cpp on CPU. Both conditions start from the same public task description. Each can plan, draft, propose two batches of inputs and make two repairs. The solo programmer sees its own code and earlier test choices. The crew has a separate edge-case proposer who never sees the draft, plus a baseline Tester. The local expectation policy and three evaluation cases per task are identical across arms.

| Contract | Solo external | Crew external | Distinct inputs, solo / crew | Seconds, solo / crew |
| --- | ---: | ---: | ---: | ---: |
| Event check-ins | [2/3](../examples/runs/clean_checkins-solo.json) | [3/3](../examples/runs/clean_checkins-crew.json) | 3 / 6 | 66.6 / 70.4 |
| Fibonacci | [2/3](../examples/runs/fibonacci-solo.json) | [3/3](../examples/runs/fibonacci-crew.json) | 3 / 5 | 44.5 / 49.8 |
| Word count | [3/3](../examples/runs/word_count-solo.json) | [3/3](../examples/runs/word_count-crew.json) | 4 / 5 | 52.0 / 52.1 |
| Total | 7/9 | 9/9 | 10 / 16 | 163.1 / 172.4 |

- Each side actually made 12 calls. Neither arm triggered repairs in this batch. Each proposed 18 checks. The solo programmer used 865 reported output tokens and the crew used 1,092. Equal ceilings do not imply equal compute.
- Alternating first arm, one run per task and condition, temperature 0.1, local seed 41. Independent checks were held outside the repair process. Inputs can coincide with generated ones. They are public source fixtures.
- A run can have green generated checks and finish with `missed`. Only `passed` means both suites passed.
- Spot checks are dependent and come from a small catalog. Three pairs do not estimate a general success rate. There are no production user claims or statistical significance claims.
- An [earlier unconstrained pilot](pilot.json) includes a solo timeout and an unresolved run. We switched to a constrained JSON object for local case proposals. The later solo prompt makes that object and input domain more explicit.

## 3. Observe an independent fresh run

[The browser recording](../examples/live.json) is a separate strict run. It took 77.023 seconds on this device. Requests for Coder-A and Coder-B overlapped by 14.621 seconds. A baseline check and a Coder-B check both failed, so the initial score was 4/6. One model repair brought it to 6/6 and the external score to 3/3. This run demonstrates a real repair. The transfer in section 1 isolates B’s contribution.

Use `python -m agentcrew --verify examples/live.json` to replay its behavior. A fresh call can give different code, even with the same seed.

A [later strict run](../examples/first-pass.json) with the same model and check-in contract took 66.071 seconds. Its first draft passed all six generated and all three external checks. Four model calls, zero repairs and zero fallbacks. The A and B requests overlapped for 18.371 seconds on the client. This measures simultaneous requests, with no claim about GPU or CPU scheduling. Recheck with `python -m agentcrew --verify examples/first-pass.json`. The two check-in demonstrations are separate from the paired study.

## 4. Remove a role in a controlled simulation

`python -m agentcrew --compare` runs all seven bundled teaching examples with and without Coder-B. The browser also exposes **Include Coder-B** under **Demo · simulated**. Run the task both ways. The comparison appears only when the source fingerprint and baseline cases match across completed runs in the same tab. Removing B keeps the same draft and baseline. Demo fixtures intentionally contain boundary mistakes. A failed suite selects an authored patch, then real tests run again. The [saved ablation](../examples/ablation.json) measures a change in coverage under this setup. It cannot be used as evidence about model quality.

## 5. Repeat all seven contracts

After the initial three-task study, we fixed a [schedule and scoring protocol](../examples/replication/protocol.json) and ran 42 fresh local generations. Each pair uses the same contract and seed. The first condition alternates across pairs. We used seeds 17, 59 and 103. Both sides had the same ceiling of six calls, 640 output tokens per call, two repairs and 240 seconds. Strict mode disabled fallback. The solo programmer had two opportunities to write its own tests. Each side submitted six checks, including repeated inputs.

**The second batch repeated the first in all 21 Solo runs.** The [Solo loop](../agentcrew/core.py) uses the same instruction for both batches. It requests three fresh inputs each time. Before the second call it appends the first three expressions to the user context. Coder-B instead receives an independent request without the implementation and supplies a finding ID and rationale. The roles, available context and output formats differ. This observation describes these records and does not establish a psychological cause or a property shared by all assistants.

The comparison measures both workflows as configured. The crew’s only repair, [check-ins at seed 103](../examples/replication/103-clean_checkins-crew.json), received the Reviewer’s static diagnosis about the two key expressions. The solo workflow saw its own failed checks without the static hint. The score difference cannot be attributed to Coder-B alone. The fixed-draft comparisons above isolate the contribution of specific inputs.

| Contract | Solo external | Crew external | Solo full passes | Crew full passes |
| --- | ---: | ---: | ---: | ---: |
| Event check-ins | 6/9 | 9/9 | 0/3 | 3/3 |
| Fibonacci | 6/9 | 9/9 | 0/3 | 3/3 |
| FizzBuzz | 9/9 | 9/9 | 3/3 | 3/3 |
| Palindrome | 9/9 | 9/9 | 3/3 | 3/3 |
| Prime | 9/9 | 8/9 | 3/3 | 2/3 |
| Factorial | 9/9 | 9/9 | 3/3 | 3/3 |
| Word count | 9/9 | 9/9 | 3/3 | 3/3 |
| **Total** | **57/63** | **62/63** | **15/21** | **20/21** |

The [21 paired scores](../examples/replication/summary.json) show six higher external scores for the crew, one for solo and 14 ties. Each scheduled run contributed three possible points. A stopped run earns zero. None stopped. An unresolved generated failure still earns any external points the final code passed. A **full pass** requires both suites.

| Total over 21 runs per condition | Solo | Crew |
| --- | ---: | ---: |
| Model calls, including repairs | 91 | 85 |
| Repair calls | 7 | 1 |
| Prompt tokens reported by the server | 21,213 | 16,242 |
| Output tokens reported by the server | 5,526 | 7,454 |
| Prompt plus output tokens | 26,739 | 23,696 |
| Sum of run durations in seconds | 1,009.8 | 1,079.7 |
| Within-run distinct input expressions, summed | 63 | 100 |
| Different draft source texts | 13 | 12 |

**Where the crew lost.** At seed 59 the [crew](../examples/replication/59-is_prime-crew.json) raised `ValueError` on `is_prime(-7)`. The [solo implementation](../examples/replication/59-is_prime-solo.json) returned `False`. The original prompt only asked whether a number was prime. The scoring policy returned `False` below two. We retained the original prompt and scoring rule. This is an example of why the contract should state how to handle negative numbers.

**Where an independent input mattered.** In a [secondary crossover](../examples/replication/crossover.json) each original solo Fibonacci draft passed all six self-checks and all three paired Tester inputs. Only the Coder-B batch exposed the boolean bug, with `fibonacci(True)` returning `1`. The same bug recurred across all three seeds. [Seed 17](../examples/replication/17-fibonacci-solo.json) and [seed 59](../examples/replication/59-fibonacci-solo.json) yielded identical text. [Seed 103](../examples/replication/103-fibonacci-solo.json) differed only by dropping a period from each of two exception messages. All three used identical type checks and arithmetic. On check-ins, the solo programmer’s own inputs already caught errors at all three seeds. At seed 59 Coder-B missed that draft’s bug. B’s advantage depends on the input and the draft.

### What the first draft explains

The external total went from 56 to 57 for Solo and from 61 to 62 for the crew, out of 63 per condition. The entire five-point difference was already present on the drafts. The crew's only repair used a static diagnosis. Solo repaired without that hint. The two workflows also supplied different context to their test authors. The final scores alone cannot tell us what an extra agent caused.

### 6. Give both drafts the same inputs

We ran a [second follow-up](../examples/replication/two-way.json) after the original study. It made zero model calls. We compared all three sources on **both** first drafts, including the one written by the crew.

- Solo's second batch repeated its first batch in the same order in 21 of 21 runs. The analysis checks that fact before using the first batch. The original scores still count every check.
- Each source contributes three distinct arguments to each draft. Inputs may overlap between sources. We ran 21 pairs × 2 drafts × 3 sources × 3 inputs = **378 checks**. Counting a typed input only once per draft instance leaves **252 checks**. The same input on another draft still counts. Each source is credited with exclusive detection only when the other two sources both pass on that draft.
- B alone exposed the same failure on the Solo Fibonacci draft at all three seeds. The two distinct SHA-256 values reflect punctuation alone. All three returned 1 for `True`. The contract requires `TypeError`. Tester had no exclusive detections in this follow-up.
- Solo alone exposed failures at zero and one on the crew prime draft at seed 59. Tester and B each chose 2, 3 and 4. This differs from the original external failure on −7. The follow-up did not change the primary score.
- As a sensitivity check we dropped both sides of each external observation if either side proposed the same typed argument and result index in the pair. Four observations per side overlapped. The remaining totals were **58/59 for the crew** and **53/59 for Solo**. This is a post-study filter. It does not make the remaining observations independent.

![Both drafts facing the same inputs in the offline viewer](paired-study.png)

### Reproduce the numbers

In the app, open **Experiments** and choose **Inspect one pair** in the jump menu. Pick any contract and seed. **Recheck pair** verifies both records and the original Solo comparison, then executes the three equal-size groups against both frozen drafts. From a terminal run

```sh
python -m agentcrew.replication verify examples/replication
python -m agentcrew.poststudy --full
```

Both commands run locally without a model. The second also reproduces all 378 additional checks and the overlap calculation. Omit `--full` to re-execute only those follow-up checks. The first command checks the [raw records](../examples/replication), the primary summary and the separate crossover. The recorded run generator was frozen during collection. The release adds stricter source, input schema and interpreter checks. We reran every saved program under the released evaluator. The saved data describe accepted inputs and program versions. They do not contain full raw provider messages. A replay cannot verify the original server, historical response time or token bill.

The crew gives Coder-B and the Tester separate contexts with a shared plan. The plan itself can suggest the same inputs to both. At [seed 59 on the prime task](../examples/replication/59-is_prime-crew.json), the Planner mentioned 2, 3 and 4. Both roles returned those three values in that order. We cannot treat their choices as independent samples.

The conditions share a local Qwen model, an evaluator and a small catalog of fixed checks. Identical drafts recur across seeds. External tests never enter a repair prompt, though an agent can propose the same input. Concurrent rendering and other machine activity can affect elapsed time. Only two contracts account for the six crew wins. These results give a reproducible example of different failure modes, with limited evidence about other tasks or models.

See [Live setup](LIVE.md) for running a new comparison. See [execution limits](EXECUTION.md) for the scope of a pass.
