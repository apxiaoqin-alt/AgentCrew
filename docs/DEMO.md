# Demo guide

**Which agent caught the bug?** The walkthrough is 2 minutes 55.5 seconds, with English captions and synthetic narration. The video combines a recorded strict Live call sequence, offline replays, local comparisons and original title cards. The workbench evolved during capture. The early Live segment predates the Patch lab tab. Waiting time is compressed. Large text reproduces the exact code change, failing argument and control scores. The [saved Live result](../examples/live.json) is unchanged. The [separate first-pass run](../examples/first-pass.json) is available in Experiments.

## Find a scene

| Start | What to watch |
| --- | --- |
| 00:00 | Two scans of one guest and six passing self-checks. |
| 00:20 | A recorded Live run in an earlier interface. Coder-A and Coder-B have overlapping requests. |
| 00:53 | A separate frozen Solo draft. Adding three B checks exposes one failure. |
| 01:24 | The diagnosis is withheld. A different repair still misses the Unicode case. |
| 01:38 | A 500-gram parcel loses free shipping. Patch lab finds the cutoff in the code. |
| 01:57 | The original comparison catches errors in both directions. A matched follow-up changes who sees the code. |
| 02:31 | The planning, engineering and review agents behind the project. |

## Inspect the evidence without installing Python

Open the downloaded [index.html](../index.html) in a browser. Switch between **Solo checks**, **Add Coder-B**, **Review and repair** and **Without the hint**. In **21 pairs**, choose a task and author to see the exact first draft and the three input sets. Open [the visibility control](../index.html#matched) to inspect the two second looks for the same Solo draft. The viewer is read-only. Use the workbench to execute code or test a new input.

## Try the workbench

1. Run `python start_agentcrew.py`. The opening run is a saved repair on the combined suite. Select **Recheck locally**. It verifies the two source programs and both repair paths.
2. Open the **mixed-case-duplicates** finding. Compare the spelling in the lookup and insertion on lines 6 and 7. Use **Try a new input** with `["sam", "Sam", " 007 ", "7"]`. Select **Run check**, then **Save this check** to export one extra regression test.
3. Go to **Experiments**. Open **Why 9/9 still missed** and find the Unicode example. Under **Inspect a pair**, select **Primality test · 59** and recheck the crew’s miss. Select **Fibonacci function · 17** to see a mistake caught only by Coder-B. Each replay includes three inputs per source on both original drafts.
4. In **Patch lab**, run **Compare functions**. The reference treats a 30-minute wait as a priority ticket. The candidate does not. Change the candidate to `>=` and rerun to see all 16 inputs agree. For the video example, choose **Try shipping fees → Load shipping example → Compare functions**. The first 15 inputs agree. Reading both functions reveals two additional checks, including the failure at 500 grams.
5. Select **Build from a brief** and recheck **Recent items**. Open **Try my fix**. First run the final model draft, then load the separate Codex revision and run it again. The same eleven checks give 7/11 and 11/11. [Inspect all five examples](BRIEFS.md).
6. In **Workbench** choose **Fibonacci function** and **Demo · simulated**. Run with B, then run without B using the button in Verification. Compare the draft, repair count and external results. This is a controlled fixture demonstration.

![A local comparison exposes a difference at 30 minutes](patch-lab.png)

## What to expect from a new run

In [Live](LIVE.md), select **Event check-ins** and keep strict mode checked. A correct draft can pass immediately. With no model configured, **Live setup** offers a saved example. Explain that you are rechecking saved programs. The Demo fixtures have deliberately flawed drafts. The recorded model runs have no requested fault injection.

## Narration

| Start | English voiceover |
| --- | --- |
| 00:00 | One guest checks in twice. The second scan uses capital letters. |
| 00:04 | A coding model counted two people. All six of its own checks passed. |
| 00:09 | AgentCrew helps developers ask a harder question. What did a second agent actually catch? |
| 00:15 | This is the recorded check-in case. You can rerun it offline, including the failures. |
| 00:20 | Here’s a recorded run with a local Qwen model. We sped up the wait. |
| 00:24 | The planner shares one contract. Coder A writes the function while Coder B looks for edge cases, without seeing the draft. |
| 00:32 | The tester picks everyday inputs. A separate local rule supplies the expected answers. |
| 00:37 | Two checks failed. The reviewer found different rules for looking up and storing the same guest ID. |
| 00:43 | One model repair changed a single line. Four out of six became six out of six. |
| 00:48 | Five model calls, no fallback. Both the tester and Coder B spotted the issue here. |
| 00:53 | What changes if we add only Coder B’s tests? Let’s freeze a separate solo draft. |
| 00:59 | We kept all six self-checks, including three repeats. Then we added just the three inputs from Coder B. |
| 01:05 | Lowercase first, uppercase second. That order exposed the duplicate. Five scans should give us three guests. |
| 01:12 | Our static rule flagged different keys on lines six and seven. One repair passed all nine checks. |
| 01:19 | Let’s try a new guest. The draft counts Sam twice. The repaired version keeps just one entry. |
| 01:24 | We wrote that rule after seeing the bug. Without the hint, a different repair passed all nine and still counted a guest twice. |
| 01:32 | It switched to lowercase conversion. A separate Unicode check showed why case folding matters. |
| 01:38 | Now try a shipping patch from your editor. One missing equals sign changes who pays. |
| 01:44 | Fifteen inputs agree. Reading the code reveals a cutoff at five hundred grams. Right there, free shipping disappears. |
| 01:51 | Keep the test, or give your coding assistant a repair note with the failing input. You decide what to share. |
| 01:57 | We asked Solo for fresh inputs. In every one of twenty-one runs, it repeated its first three. |
| 02:03 | On the same draft, only Coder B tried a Boolean. The function returned one. We expected a type error. |
| 02:10 | It works both ways. On a prime test, only Solo caught the crew’s mistakes at zero and one. |
| 02:16 | We tried a tighter control. Same twenty-one Solo drafts, first three inputs, model and test budget. Only one tester could see the code. |
| 02:25 | With the code hidden, fewer tests repeated. Neither side exposed a new failing draft. |
| 02:31 | We used agents to build AgentCrew, too. One assistant planned the work. Codex implemented it. Three review agents checked it independently. |
| 02:40 | One caught a browser turning a decimal into an integer. Another asked us to test both drafts. That gave us three hundred and seventy-eight checks anyone can replay. |
| 02:50 | AgentCrew. Built by agents. Built for agents. |
