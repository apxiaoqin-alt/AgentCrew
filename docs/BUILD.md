# How AgentCrew was built

**Built by agents. Built for agents.**

The problem came from relying on a coding assistant to both write a function and judge its own work. A second context can choose inputs the author never considered. We wanted to keep the evidence when that happens.

The project began with a six-role Python prototype, a dark web interface, teaching examples and an initial feedback loop. This iteration added the check-in example, the independent scoring policy, a bounded evaluator, a local model experiment, a repair comparison and a redesigned evidence workbench. The original teaching fixtures remain available and labeled.

## Development roles

The student project lead chose the problem, organized the AI-assisted workflow and makes submission decisions. A planning assistant coordinated the original prototype and P0 work. Codex handled implementation review, the new execution and evidence paths, the workbench rebuild and local testing. Gemini reviewed a separate package in Antigravity. We used its findings to fix the mode controls, mobile results and closing narration. The workbench included here was implemented and tested by Codex.

The AI tools used during development are distinct from the roles that run inside AgentCrew. The recorded runtime uses one local coding model in separate contexts. The Reviewer and Merger run deterministic logic.

Three independent review agents separately examined runtime safety, experiment integrity and the judge experience. Their first pass caught an iterator type mismatch, unstable dictionary replay order and browser conversion of floating-point input. Each issue became a regression check. The evidence review led to a new crossover comparison in which the three sources of tests see the same program. A second review caught a function name shadowing a built-in operation and a floating-point type change in a downloaded comparison. We added separate checks for both paths.

## What review changed

| Question raised during development | Result you can inspect |
| --- | --- |
| Can the browser turn a floating-point argument into an integer? | The workbench now preserves literal arguments such as `1.0`. The [browser check](../tools/browser_check.py) distinguishes `1`, `1.0` and `2e0`. |
| Would the exported tests agree with Python? | A set updated through an alias once appeared to match inside the app. [Regression tests](../tests/test_mutation.py) compare the evaluator with the portable suite and check independence of set ordering. |
| Could Solo catch the crew’s errors? | We applied all three input groups to both drafts. [The audit tests](../tests/test_two_way.py) retain the reverse example at zero and one along with the Boolean case. |
| Can a reviewer check the claim without a model or Python setup? | The [standalone evidence page](../index.html) shows both repair paths and the full 21-pair comparison. The [offline browser check](../tools/viewer_check.py) matches the displayed inputs, misses and draft hashes against the two-way results. |

## Findings from a later independent review

One reviewer supplied an ordinary word-count function that appeared to pass but raised an exception in CPython on empty input. We now reject that annotation pattern and retain the example in [regression tests](../tests/test_release_controls.py). Another reviewer asked whether Solo could catch mistakes the crew missed. That led to [378 checks on both drafts](EXPERIMENTS.md#6-give-both-drafts-the-same-inputs). A third found a new failing input in the browser and no way to keep it. **Save this check** now exports an independent unittest. A follow-up review found a similar mismatch when a comprehension wrote to a dictionary while binding a local name. The checker now directs that code to an ordinary loop. We also compared the three Fibonacci sources byte by byte and found their logic identical across seeds.

## A decision we changed

Our first repair request included a failing example and observed output. The model copied the same broken implementation twice. We kept the failed record and wrote a static check for set lookups and insertions that use different expressions. With both the failing input and the line numbers, the next reviewed repair changed just one line.

[Inspect the experiment](EXPERIMENTS.md) or run `python -m agentcrew --transfer`. Replay checks the program behavior. It cannot validate the identity of the author.

## When two repairs still failed

We tried five [custom briefs](BRIEFS.md) with reference functions and separate examples. In the activity feed, reading items in chronological order kept the first visit. A model revision passed two shorter counterexamples and still missed a return visit in the original input. That is why the longer failing case stays in the suite. Codex inspected the evidence and supplied a separate revision that scans in reverse. The browser keeps the original agent score and rechecks both revisions on the same inputs.

A third review of the catalog and comparison tools identified an overly small test-export limit for escaped input. We raised the limit to cover the supported domain and added a regression case. We also separated the fresh run and the fixed solo draft in the narration.

A later runtime review reproduced an in-place swap that behaved like an assignment in the evaluator, an incorrect exception order in a set comprehension and an unstable display for nested dictionaries. Regression tests now cover these cases, including the original failure inputs. Briefs also preserve whitespace in quoted strings. The review process is part of the development workflow. It does not certify the evaluator for arbitrary Python.

## From a review question to a test

While checking an independent Antigravity review, we found a one-character shipping regression that the original example generator could miss. The [shipping fixture](THRESHOLDS.md) keeps the original variants, then tests integer cutoffs read from both functions. Moving one example changes which rule gets credit. [Regression tests](../tests/test_thresholds.py) exercise both outcomes, signed and reversed comparisons, shadowed variables and the discovery budget.

A second question concerned the comparison with Solo. The [new control](MATCHED.md) fixes the first inputs, draft, role, seed, format and slot budget. A separate comparison holds failed probes fixed while varying a static hint. The [protocol tests](../tests/test_matched.py) cover duplicate slots, rejected programs, incomplete batches and a transport failure. The original runs and their outcomes remain available.

A mobile review found that the exact change to `casefold()` could sit beyond the right edge. The workbench now wraps changed lines and highlights inserted tokens. Source labels remain visible on narrow displays. Rechecking a saved case shows a single pending action and preserves the recorded role states.

## Presentation

The [demo transcript](DEMO.md) follows a real local model recording and offline comparison screens. The voiceover is synthetic English narration made locally with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M). The title cards, diagrams and callouts were created for this project. The screen label marks the earlier interface and accelerated wait. The last chapter shows the development workflow separately from the six roles in the product.

For the read-only viewer, run `python -m tools.evidence_view` to check that `index.html` matches the embedded records and source templates. Use `python -m tools.evidence_view --write` to regenerate it after an intentional change. The handler displays the recorded source as text. No model or Python function is executed by opening the page.

## Optional browser test

The app and Python suite need no packages. For a separate browser check, install Playwright and its Chromium browser in a developer environment. From the project root, `python -m tools.browser_check full` launches an isolated test browser against an ephemeral loopback server. It clears model configuration for that process and writes local screenshots to `.screens/`. The test intentionally submits an out-of-range number and expects a 400 response. It also opens the standalone viewer with networking disabled. Run `python -m tools.viewer_check` to exercise only that viewer.

## What the project does not yet measure

The examples use synthetic identifiers and public function contracts. We have no deployment, production usage or user-study claims. A future evaluation should include independently written contracts, fresh tasks and comparisons across multiple model families.
