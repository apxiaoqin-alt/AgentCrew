# Can a one-character patch change the price?

Open **Patch lab → Try shipping fees → Load shipping example → Compare functions**. The reference waives a fee when `grams >= 500`. The patch uses `grams > 500`. Look at the result for a 500-gram package.

| Inputs | What the functions do |
| --- | --- |
| Examples 100, 498 and 1200 | Agree on all three. |
| 12 local variants | Agree on all 12. The next integer after 498 is 499. |
| Two extra inputs from the code | At 500 the reference returns 0 and the candidate returns 15. At 501 both return 0. |

Change 498 to 499 and compare again. The local rule now reaches 500 first. Enter 500 directly and the example gets the credit. The changed behavior stays the same in all three runs.

The default ticket example provides a second control. Its local rule already reaches 30 from 29. Discovery adds 31 and finds no extra difference.

## Reproduce the comparison

The UI shows two counts from a single run. Each function runs once per distinct input, and the reference supplies the expected outcome. The first count covers the examples and local variants. The second counts differences among the added inputs. The JSON download includes all rows in execution order. The screen moves differences to the top.

Run each condition separately from the project root with the [same three examples](../examples/shipping/inputs.json).

```sh
python -m agentcrew.patchlab examples/shipping/current.py examples/shipping/proposed.py examples/shipping/inputs.json --no-thresholds
python -m agentcrew.patchlab examples/shipping/current.py examples/shipping/proposed.py examples/shipping/inputs.json
```

The first command disables discovery and returns 0 for the 15 matching inputs. The second returns 1 for a difference among 17 inputs. Both use the same bounded interpreter. Exit code 2 means the comparison stopped. Run `python -m unittest tests.test_thresholds` to verify these results, including the downloaded tests against both versions in Python.

## How the inputs are chosen

1. Keep all 1–8 examples and up to 16 local variants, in order. Only an integer example at the top level enables discovery. Strings, lists and booleans cannot stand in for integers.
2. In the comparison worker, validate both functions and inspect their abstract syntax trees. Recognize direct comparisons of the parameter with an integer literal using `<`, `<=`, `>`, `>=`, `==` or `!=`. The parameter may appear on either side. A chain such as `-50 < grams <= +75` supplies two cutoffs.
3. Interleave sites from the reference and candidate in source order. Give priority to cutoffs whose comparison operators differ between versions, including cutoffs found in only one. Reversing the operands and operator together preserves the comparison.
4. Try the cutoffs first. Then try one below and one above each cutoff in priority order. Skip duplicates and values outside [−10,000, 10,000]. Add up to 12 distinct integers for a total of at most 36 inputs. An existing example or local variant keeps its original source.

In the JSON, `thresholds.cutoffs` lists the source version, literal line and operator with the argument on the left. For each cutoff the three `points` are below, at and above. Their origins indicate a checked example, local variant, AST input, budget limit or out-of-range value. `thresholds.skipped` lists unique in-range integers left untested due to the limit. Put any of these in the example list to check it directly. Cutoffs beyond ±10,001 are stored as decimal text to preserve large literals in a browser.

## Limits

This is a local sampling rule. It cannot establish branch coverage, equivalence or the correctness of the reference. The scanner ignores computed expressions, aliases and comprehensions that bind the parameter name. It stops considering comparisons at the first assignment target for that name in source order. A suggested input might never reach a comparison or might be outside your business rules. Review the expected outputs before adopting the tests.

The extra inputs apply only to ordinary Patch lab comparisons. Saved briefs and experiments retain their original input sets. See [execution limits and exports](EXECUTION.md#patch-lab) for the code subset and the trust boundary when running downloaded tests.
