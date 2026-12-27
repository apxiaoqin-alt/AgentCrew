# AgentCrew

**Which agent caught the bug?** AgentCrew gives you the failing input, the one-line repair and a way to check the result on your own machine.

A coding model working alone wrote an event check-in helper. It passed six self-checks covering three distinct inputs. When someone scanned `abc` and then `ABC`, the helper counted two guests. A second agent, working from the same contract without seeing that draft, proposed the input that revealed the mistake.

**No installation needed to inspect the evidence.** Download the source and open [index.html](index.html) in a browser. Select **Add Coder-B** to see the failing call, then **Without the hint** to see why a repair missed Unicode. The file embeds the original 21 pairs and a [new control with identical test budgets](index.html#matched). It makes no network requests. The workbench below runs the code again.

Using Cursor, Claude Code or another coding assistant? Bring the proposed change to [Patch lab](#try-a-patch-from-your-own-project). Compare the patch against your trusted function, then take the failing input back to your editor.

[Reproduce the case](#run-it-locally) · [Read the experiments](docs/EXPERIMENTS.md) · [Build from your own brief](docs/BRIEFS.md) · [Run a model](docs/LIVE.md) · [Execution boundaries](docs/EXECUTION.md) · [Demo guide](docs/DEMO.md)

![AgentCrew workbench showing the original line, the repaired line and the check that failed](docs/workbench.png)

## Run it locally

Use Python 3.10 or later and a modern browser. The app and unit tests use only the standard library. The optional browser checks use Playwright. From this folder run

```sh
python start_agentcrew.py
```

The launcher opens a loopback address. If another session already uses port 8765, a new session gets a separate port. Use the address in that terminal and press Ctrl+C there to stop it. For a fixed port, run `python -m agentcrew --serve --port 8765` and open [127.0.0.1:8765](http://127.0.0.1:8765/). Try `--port 8766` if needed.

1. Select **Recheck locally**. The opening case is saved model work. The app re-executes the original programs and two repair paths without a key or network connection.
2. Open **mixed-case-duplicates**. Compare the input, expected value and actual values. The **Reviewer** card shows the line numbers used to diagnose the mismatch.
3. Open **Try a new input** and enter `["sam", "Sam", " 007 ", "7"]`. Select **Run check** and **Save this check**. The new one-test file identifies the final revision. Your follow-up leaves the recorded scores and original suite unchanged.
4. In **Experiments**, open **Why 9/9 still missed**. A different repair passed all nine generated checks and failed on `Groß` and `GROSS`.
5. In **Jump to an experiment**, choose **Inspect one pair**. Click **Only Coder-B caught it** to see how a boolean fooled Solo. Then try **Only Solo caught it**. Both buttons run the same nine inputs on each original draft.
6. Choose **Same draft, equal slots**. Select a seed and **Recheck both**. Inspect what each test writer proposed with and without seeing the first draft. Open the separate hint control to isolate the effect of one line of feedback.

Choose **My draft** to check your own implementation. **Tests .py** exports the complete recorded suite. Review the code before running downloaded tests in ordinary Python. To resume later, use **Save fields** and restore the private JSON file in the same editor. Refreshing closes the in-memory history.

**Try removing a role.** Choose **Fibonacci function** and **Demo · simulated**. Select **Run crew**, then **Run without B on this draft**. The app shows both scores only after checking that the two completed Demo runs share source and baseline inputs. Without B, all four generated checks pass and only one of three external checks passes. With B, two extra tests fail on the draft, a prewritten repair runs and all three external checks pass. This teaching example uses deliberate faults.

Prefer a terminal? All of these commands are offline.

```sh
python -m agentcrew --transfer
python -m agentcrew.crossover
python -m agentcrew.poststudy --full
python -m agentcrew.matched
python -m agentcrew --verify examples/live.json
python -m agentcrew --verify examples/first-pass.json
python -m agentcrew.rebuild verify examples/rebuild/recent.json
python -m agentcrew --mode demo clean_checkins
python -m agentcrew --mode demo --no-coder-b fibonacci
python -m agentcrew --compare
python -m unittest discover -s tests -v
```

`poststudy --full` replays 42 runs, 21 comparisons on Solo drafts and 378 additional checks on both drafts. It can take a few minutes on a slow machine. For a quick start, use `--transfer` alone.

The `--no-coder-b` command intentionally returns 1. The generated baseline passes, then a separate check fails. For an individual run, 0 means both suites passed, 1 means a failed check or external miss, and 2 means execution stopped. Verification exits successfully when saved outcomes reproduce, including a recorded failure.

## Try a patch from your own project

Open **Patch lab**. Paste a reference function, a proposed change with the same name, and a JSON array of example arguments. It works beyond the seven built-in contracts. The app keeps your examples, tries up to 16 local variants, then adds up to 12 integer inputs from the comparisons it reads in both functions. The first difference can be downloaded as part of a repair note for another developer or coding agent. Nothing is sent for you.

**Try shipping fees** then **Load shipping example → Compare functions**. A proposed change drops one equals sign. All 15 inputs from the examples and ordinary variants agree. The code compares the weight to 500 grams, so the verifier adds 500 and 501. At exactly 500, the fee jumps from 0 to 15. The tool credits the rule that reached each input first. [Inspect the coverage and limitations](docs/THRESHOLDS.md).

```sh
python -m agentcrew.patchlab examples/shipping/current.py examples/shipping/proposed.py examples/shipping/inputs.json --no-thresholds
python -m agentcrew.patchlab examples/shipping/current.py examples/shipping/proposed.py examples/shipping/inputs.json
```

The first command returns 0. The second returns 1 for the changed fee.

![The code reveals an untested 500-gram threshold](docs/shipping.png)

Try the ticket-routing example. The examples 5, 29 and 75 minutes agree. A neighbor of 29 exposes a change at 30 minutes from `priority` to `standard`. Decide whether the behavior change is intentional, then keep the tests that express your requirements. The same comparison runs from the command line and returns 1 for this deliberate discrepancy.

```sh
python -m agentcrew.patchlab examples/tickets/current.py examples/tickets/proposed.py examples/tickets/inputs.json
```

Patch lab uses the bounded interpreter and local input rules. It compares the reference and candidate’s outputs and exception types. This feature makes no model calls. [See the limits](docs/EXECUTION.md#patch-lab).

## Let two local agents try your specification

Open **Patch lab → Build from a brief**. Describe a small function and supply a trusted reference and separate examples. Two independent model contexts receive the public brief. One proposes a function, the other looks for risky inputs. Your reference supplies the expected results. Fresh generation requires a local model. You can replay the saved examples without one.

Try **Recent items**. The model kept the first visit when a customer returned. Even two repairs left four of eleven checks failing. In **Try my fix**, choose **See a separate Codex revision**, inspect [the edit](examples/rebuild/revision.py) and run all eleven again. The edit checks out while the original miss stays visible. [Explore the inputs, data flow and limits](docs/BRIEFS.md).

## The handoff

![The two coders work concurrently. Failing inputs return to Coder-A before final scoring.](docs/architecture.png)

| Role | What actually happens during a fresh Live run |
| --- | --- |
| Planner | A model reads the selected function contract. Its plan goes to the coders and the Tester. |
| Coder-A | Writes a first implementation and can revise it twice. |
| Coder-B | Independently proposes risky inputs with IDs and reasons. Its request runs concurrently with A’s. |
| Reviewer | Deterministic Python checks the signature, supported syntax and proposed probes. A static rule can identify inconsistent lookup and insertion expressions. |
| Tester | A model proposes baseline inputs. A local contract computes expectations. Python builds and executes a frozen unittest suite, then reports failing probes to A. |
| Merger | Freezes the revisions, checks three additional cases and packages the trace, test origins, changes and outcomes. |

Four roles use separate contexts on the same configured model. Reviewer and Merger are deterministic. A correct first draft needs no repair. Every role’s source is visible under **Sources**.

## What the experiment found

### Same draft, equal test slots

A [new controlled study](docs/MATCHED.md) reuses all 21 Solo drafts. Both test writers got the same first three inputs, the same instructions and three more slots. Only one could see the code. Each failing suite allowed one repair without a hint. All 56 new calls, including the separate diagnosis control, ran on one local Qwen model.

| Second look | Repeated slots | Additional drafts caught | Final external checks |
| --- | ---: | ---: | ---: |
| Draft visible | 21/63 | 0 | 57/63 |
| Draft hidden | 7/63 | 0 | 57/63 |

**Fewer repeats did not expose more bugs.** The first three inputs had already caught four drafts. The other 17 passed both second looks. The 21 instances contain only 13 distinct draft texts.

**One piece of feedback did change the code.** On the three check-in drafts where our diagnostic rule applied, we gave both arms identical failing checks. Without advice the model returned each original function unchanged. With advice, all three patches passed 9/9 shared and 3/3 external checks. This is a single known defect pattern. [Compare the recorded inputs and results](index.html#matched) or rerun `python -m agentcrew.matched`.

### Original workflows

**Solo repeated its first three inputs in all 21 original runs.** The model saw its own draft and the first batch, then received an explicit request for fresh inputs. On Fibonacci at seed 17 it chose `0, 1, 10` twice. The separate Coder-B context proposed `True`. The [frozen draft](examples/replication/17-fibonacci-solo.json) returned `1` instead of raising `TypeError`.

We ran one local Qwen model on seven contracts at three seeds, alternating which workflow ran first. The crew led by five external checks on the first drafts. The same five-check difference remained after repair.

| 21 matched pairs | First draft, external | Final, external | Full passes | Repair calls |
| --- | ---: | ---: | ---: | ---: |
| Solo programmer | 56/63 | 57/63 | 15/21 | 7 |
| AgentCrew | 61/63 | 62/63 | 20/21 | 1 |

Both workflows gained one external check. The crew finished ahead on six pairs and behind on one. Fourteen tied. Only the crew received a static hint on repair. The crew generated 1,928 more output tokens and took 69.9 seconds longer in total.

**Whose input mattered?** In a retrospective replay, we kept the first three Solo inputs and the budget of six. The original repeats exposed failures on 4/21 drafts. Swapping in three Tester inputs exposed 4/21. Swapping in three Coder-B inputs exposed 7/21. Reversing the question on crew drafts, replacing B’s three inputs with Solo’s first three raised detection from 1/21 to 2/21. Only B caught the boolean error on the Solo Fibonacci draft at all three seeds. All three drafts used the same logic. Their only textual difference was punctuation in error messages. Only Solo caught the crew’s errors at zero and one on the seed-59 prime draft. [See all 378 outcomes by input group](examples/replication/two-way.json). [Inspect the protocol, records and costs](docs/EXPERIMENTS.md#5-repeat-all-seven-contracts).

In an earlier experiment we compared three contracts using a local **Qwen2.5-Coder-7B-Instruct** model. Each side made 12 calls and proposed 18 checks. The solo condition proposed 10 distinct inputs across tasks and passed **7/9** external checks. The crew proposed 16 distinct inputs and passed **9/9**. The crew generated 227 more output tokens and took about nine seconds longer in total.

In a separate follow-up, we kept the exact solo check-in draft and its six self-checks, including three repeats. Adding only Coder-B’s three recorded probes exposed one new failure. The model repaired it in one line after receiving a static diagnosis. Both the unsuccessful attempts and the final repair ship with the project.

This small study illustrates what happened on these inputs. It cannot establish a general advantage. We designed the diagnostic rule after seeing the miss. [See the data, limitations and comparison protocol](docs/EXPERIMENTS.md).

A [crossover check](docs/EXPERIMENTS.md#separate-the-input-sources) applies each source of inputs to an identical solo draft. The paired Tester and Coder-B both caught the check-in error. On Fibonacci, only Coder-B tested `True`. The draft returned 1 where the contract required `TypeError`.

## Choose a source

| Choice | Origin | Network |
| --- | --- | --- |
| Saved run · offline | Saved check-in case, including an actual model-generated repair | None |
| Demo · simulated | Deliberately flawed teaching drafts, authored probes and prewritten repairs, with real CPython fixture checks | None |
| My draft | Your own one-argument function, with local probes and no automatic replacement | None |
| New run · Live | New model-generated plan, code, input proposals and any repairs | Configured endpoint only |

Two separate strict check-in runs are available under **Experiments**. The [video run](examples/live.json) needed one repair. The [later run](examples/first-pass.json) passed on the first draft, with four model calls. Both used Qwen locally without fallback. Neither run contributes to the 21-pair table.

With no model configured, **Live setup** shows connection instructions and offline alternatives. **Strict Live** stops on a provider or parsing failure. With strict off, eligible steps can use labeled fixtures. The workbench labels partial substitutions **Mixed · partial fallback** and complete substitutions **Live → Demo fallback**, including in History. A run that stops after a substitution is marked **Live stopped after fallback**. Unsupported program syntax stops the run. My draft and Patch lab comparisons keep your code local. In **Build from a brief**, a confirmed fresh run shares your brief and failed check outcomes with the local model. Reference code and separate example lists stay with the verifier.

Use `python -m agentcrew --mode live --strict clean_checkins` for a fresh model run. [Set up a local endpoint or a hosted provider](docs/LIVE.md). Hosted requests may incur charges. A single CLI task without `--mode` selects Live when a model is configured. Use `--mode demo` to force offline work.

## Scope and evidence

The catalog’s seven contracts are `clean_checkins`, `fibonacci`, `fizzbuzz`, `is_palindrome`, `is_prime`, `factorial` and `word_count`. A task phrase selects a known contract. Extra wording does not change its policy. Unknown or ambiguous tasks are rejected. For personal code, run `python -m agentcrew --inspect your_file.py clean_checkins`.

Model and user functions run in a limited Python interpreter in a fresh worker process. Only packaged fixtures run as native functions. This is a local development tool, with [documented limits](docs/EXECUTION.md). Keep it on loopback.

A **Run .json** contains revisions, checks, attribution, calls and a timeline. **Report .md** describes the original run. If an additional input failed on the final revision in this tab, the report warns about it without including that input. **Save this check** exports the input separately. With `python -m agentcrew --verify file.json` you can reconstruct checks and compare outcomes. Replays validate behavior on those inputs. They cannot establish the authorship of a saved program.

## ForgeHacks December 2026

Open Innovation · **Built by agents. Built for agents.**

We started from a six-role prototype with fixture tasks and a web demo. During this build we added the check-in contract, a bounded interpreter, real local model comparisons and an evidence workbench. We also built Patch lab and a separate local-model workflow for functions beyond the catalog. Developers can compare revisions and keep the regression tests. A planning assistant coordinated the prototype. Codex implemented the workbench, independent agents reviewed it and a separate Gemini review guided the interface and film. The [build notes](docs/BUILD.md) link each finding to code or tests.
