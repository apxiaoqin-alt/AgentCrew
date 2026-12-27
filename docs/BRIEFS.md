# Build from a brief

You have a trusted implementation and want to compare a new one against it. Give two local coding agents the behavior you need. Keep your reference and a few extra examples for the verifier. This workflow accepts functions outside AgentCrew’s seven catalog tasks.

## Try it without a model

1. Run `python start_agentcrew.py`. Go to **Patch lab → Build from a brief → Recent items**. Select **Recheck saved run**.
2. Open **coder-b:mixed_case**. The input ends with a return visit to `Item1`. The model’s final revision keeps the first visit when it chooses the order. It passes both smaller counterexamples and still fails this one.
3. Open **Try my fix** and run all 11 checks. The first result is 7/11. Select **See a separate Codex revision**. Inspect the code before loading it into the editor. The new loop reads from newest to oldest. Run all checks again for 11/11.
4. The agent result at the top remains 7/11. **Handoff .json** prepares the brief, candidate and agent checks for another developer or coding agent. **Tests .py** includes every checked input and its reference outcome. **Full record .json** includes the reference itself. Review files before running or sharing them. The app does not share them for you. A handoff omits the owner’s separate results as well as the reference. All its visible checks can pass while a separate example fails. Inputs can overlap. The packet explains this limit without revealing the separate example list.

For your own brief, use **Save fields** before setting up a model or reloading the tab. The private JSON file includes your reference and separate examples. Select **My brief** and **Open fields** to restore the text, then review it before starting a run.

![The final model revision, derived checks, and separate examples in the local verifier](brief.png)

## The information each role gets

| Stage | Available information | What happens |
| --- | --- | --- |
| Independent calls | Public requirement, function name and input domain | A writes code while B proposes three distinct inputs and describes a risk for each. Neither sees the other’s reply. |
| Verification | Both functions and B’s inputs | The verifier derives up to one extra input per probe. For integers it tries +1 then −1 within bounds. For a string or list it drops the last element. It skips duplicates. |
| First repair | A’s draft and disagreements with the reference on these checks | A attempts a repair. The verifier rechecks all original and adjacent inputs. |
| Second opinion | The first repair and any remaining disagreements | For strings and lists the verifier tries up to 12 shorter contiguous slices and retains up to two disagreements with normal reference returns. B now sees the attempted code and supplies a diagnosis and a plan. |
| Final repair | The public requirement, B’s advice and the failing inputs with outcomes | A tries again in a fresh context. The revision must also pass the retained shorter examples. |
| Final score | Frozen code plus the owner’s separate examples | No more repairs. A separate example can coincide with a generated input. The result counts and reports those overlaps. |
| Later edit | Full evidence visible | A developer can test another revision locally. That score is separate. |

If every check matches, the workflow skips further repairs. The model that selects tests never supplies the expected answers. Each role uses its own prompt on the same configured model. Recorded overlap measures concurrent requests from the client. It cannot establish parallel execution inside the model server.

## Five saved local runs

These are development examples on Qwen2.5-Coder-7B-Instruct Q4_K_M. They are separate from the [21 matched catalog pairs](EXPERIMENTS.md). We used the first three briefs while developing this feature, then added the locker and ledger tasks. Each row links to a complete run under the current protocol.

| Brief | B checks by revision, out of 3 | Final derived checks | Separate examples | Overlap | Final model result | Later Codex edit |
| --- | --- | --- | --- | --- | --- | --- |
| [Recent items](../examples/rebuild/recent.json) | 2 → 2 → 2 | 4/4 | 1/4 | 0 | 7/11 | [11/11](../examples/rebuild/revision.py) |
| [Room calendar](../examples/rebuild/minutes.json) | 1 → 1 → 1 | 3/5 | 3/4 | 0 | 7/12 | [12/12](../examples/rebuild/calendar_revision.py) |
| [Folder labels](../examples/rebuild/path.json) | 3 | 3/3 | 5/5 | 0 | 11/11 | — |
| [Parcel lockers](../examples/rebuild/dispatch.json) | 1 → 1 → 1 | 1/3 | 2/8 | 3 | 4/14 | [14/14](../examples/rebuild/locker_revision.py) |
| [Daily ledger](../examples/rebuild/ledger.json) | 3 | 3/3 | 7/7 | 0 | 13/13 | — |

A score counts checks, including repeated arguments across groups. Two drafts passed every check on the first try. Three problems remained after the repair budget ran out. Codex wrote the later edits after inspecting the results and reference functions. The calendar fix counts occupied minutes and ignores the unmatched final mark. The locker fix uses groups of 18 parcels and leaves the last group partially filled. These edits illustrate how to use the evidence after a miss. They have access to information the original agents never received.

### Additional checks on the edits

Run `python -m tools.check_edits` to compare each separate revision and its reference with a different calculation. The script simulates installing lockers for all 10,001 supported parcel counts. It sorts by last visit for 4,681 short activity feeds, and uses a bit mask for 259 short calendars plus 700 seeded draws. Repeated inputs are possible. We designed these checks after seeing the examples. They do not enter either model score.

### Earlier attempts

The [history folder](../examples/rebuild/history) keeps all 12 earlier development attempts across the first three tasks. Each complete record can be checked using the matching protocol in `agentcrew.rebuild`.

| Folder | Change | What we observed |
| --- | --- | --- |
| `pilot` | Initial evaluator | Recent items and calendar stopped on unsupported syntax. Both files retain the initial replies and stop reason. Only folder labels produced a replayable record. |
| `first` | Added bounded string title conversion and direct generator consumption | The calendar’s numeric domain was stated in prose. B proposed values outside 0–60. Recent items and calendar still failed. |
| `review` | Enforced explicit bounds on calendar inputs. Asked B to review stalled repairs. | All three calendar probes passed, but a separate example with an odd number of entries failed. |
| `reduce` | Added shorter counterexamples | The model still lost the spelling of item IDs. B provided executable code in its advice despite the instructions. |
| Current | Added adjacent inputs and requested two structured review fields | The verifier now checks the actual inputs even when the risk description is inaccurate. B’s advice can still be wrong. |

The changes were informed by earlier failures. The model’s outputs varied across calls. This is a development log and does not isolate the effect of any one change.

## Use your own function

[Configure a local structured model](LIVE.md#local-model) and load a saved brief as a starting point. Choose one argument type, a function name and a brief of up to 600 characters. Provide a matching reference and 1–8 distinct examples. Inputs may be integers in [−10,000, 10,000], strings of up to 96 characters, or homogeneous lists of up to 12 integers or strings. You can narrow numeric ranges. The [bounded interpreter and output limits](EXECUTION.md#patch-lab) apply.

Use a trusted local endpoint. The reference source and separate example list stay with the verifier. Later requests can disclose failed inputs, reference outcomes, agent code and review advice. An example can be rediscovered by the agents. Use synthetic data. A fresh run makes two to five calls, with a 90-second limit per batch and a shared 240-second model budget. A timeout, malformed proposal or unsupported program stops the run. There is no fixture fallback for briefs.

Changing sources hides the current brief result. Return to the same source and choose **Reopen last result in this tab**. A new completed custom run replaces the previous custom record. The Workbench history is separate. Save any important results before reloading or closing the tab. An editor revision is held in the open tab until reload and can be saved as text. It does not change the stored run. The Python tests import `solution.py` with ordinary Python privileges. Review that module and the tests before running them.

## Command line

```sh
python -m agentcrew.rebuild verify examples/rebuild/recent.json
python -m agentcrew.rebuild verify examples/rebuild/recent.json --edit examples/rebuild/revision.py
python -m agentcrew.rebuild run examples/rebuild/request.json
```

The first two commands are offline. Verification reconstructs prompt digests, reruns the model’s saved programs and checks the control flow and outcomes. It cannot authenticate the model, timestamps or author. Exit 0 from `verify` means reproduction succeeded, even when the original agent failed. With `--edit`, 0 means all checks matched and 1 signals a difference. A new `run` returns 0 if all checks passed and 1 for a miss. Exit 2 signals a stopped command. With `--no-review` a fresh run uses the original protocol, which also omits adjacent inputs and reductions.
