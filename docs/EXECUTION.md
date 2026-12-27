# Where the code runs

AgentCrew checks small, one-argument Python functions on a local machine. It does not provide a general-purpose OS sandbox or a public execution service.

## Trust boundaries

- **Trusted program**. The installed package, bundled teaching functions and task policies are executable project code. Review the package before running it. Model and editor text are never loaded as Python modules.
- **Programs under test**. The Reviewer parses the candidate into a bounded abstract syntax tree. A separate Python process interprets supported nodes using explicit operations. Only exact packaged fixtures selected by the runner can dispatch to installed native functions. Even a matching model answer uses the interpreter during Live evaluation.
- **Checks**. Each check contains a name, a bounded input, an optional FizzBuzz index, an expected literal or exception class, and its source. The engine builds unittest cases from data. It never executes a model-supplied test file. Legacy literal-call replies are validated against the task. A model's prose can be wrong. The local policy supplies the expected value.
- **Additional checks**. Three fixed external cases are scored after the program freezes. They are visible in the project and may overlap generated inputs. They never enter the repair prompt. A correct result on these cases cannot certify a function for other inputs.
- **Workers**. Each suite starts a fresh Python interpreter with `-I -S -B`, a new working directory and a small OS environment allowlist. The parent enforces a timeout and validates engine, test names, outcomes and counts. POSIX workers also use a CPU limit. Linux uses an address-space limit. Windows uses the evaluator budgets and parent timeout without a hard OS memory cap.
- **Server**. Only `127.0.0.1` is bound. Static routes are enumerated. The server checks host and same-origin browser headers, caps request bodies and permits two simultaneous runs. No browser field selects a model endpoint or accepts credentials. Loopback is accessible to other processes on the machine. Keep the service local, on a trusted workstation, and stop it after use.
- **Data**. The browser keeps up to 20 Workbench results in the tab. Build from a brief keeps the last completed result for each source separately until reload. Exported reports include source, model host, probes and outcomes. Review before sharing. A downloaded test module uses regular Python privileges and imports a local file. Only run it with reviewed code you trust.

## Supported subset

Use a single function with one positional parameter and no default, decorators or nested helpers. Simple built-in annotations are accepted as metadata. An annotation without an assigned value requires a simple name. For example, `counts[words[0]]: int` evaluates the subscript in CPython even without an assignment. The evaluator rejects it with a line number instead of skipping that evaluation. Typical supported constructs include local assignments, integer arithmetic, conditionals, loops, indexing, unpacking, list and set comprehensions, explicit raises and selected list, dictionary, set and string operations. A comprehension or generator may bind a name or unpack names. Use an ordinary `for` loop for writes to list or dictionary items. This avoids ambiguous reads of a same-named outer variable during unpacking. The editor exports UTF-8. Other source-encoding declarations, the reserved parameter `__debug__` and function names that normalize to a Python keyword are rejected. Set subtraction with `-=` changes the shared set in place. Use `a = a - removed` to leave other references unchanged. A module-level `import math` marker permits `sqrt` and `isqrt`. The precise operation lists are in [subset.py](../agentcrew/subset.py).

The evaluator has no host file, process or network API. Recursive calls, f-strings, arbitrary imports, classes, decorators and general attribute access are outside its scope. A program that needs unsupported syntax should be simplified. Evaluator errors stop the run.

Program length is bounded at 8,000 characters, syntax depth at 64 and the evaluator at 35,000 steps per input. Limits include collection length, nesting, string length, arithmetic size and a six-second worker deadline. The step limit applies to each interpreter pass. The evaluator implements a subset with differences from Python. Generator expressions are restricted to one loop and must be passed directly to an approved consumer. The interpreter short-circuits `any` and `all`. Iterators and views must be consumed directly in a loop or by a supported single-argument operation. Function names cannot shadow a supported built-in operation. Only tested behavior is claimed. Use exported regression tests in a separate trusted development environment after reviewing the function.

| Contract | Input accepted by the local policy |
| --- | --- |
| `clean_checkins` | Up to 24 strings, each up to 48 characters |
| `is_palindrome`, `word_count` | A string up to 180 characters |
| `is_prime` | Integer from −100 through 400 |
| `factorial`, `fizzbuzz` | Integer from −100 through 100 |
| `fibonacci` | Integer from −100 through 100, or a boolean, finite float, null or short string to check type rejection |

### Reproducible results

Use deterministic functions. Mapping equality ignores key order. The comparison UI recursively sorts dictionary keys for display while retaining list order and scalar types. A program that builds a word-count dictionary by traversing a set should therefore replay even when the operating system starts another worker.

When an operation consumes the order of a multi-element set, the interpreter first uses the worker’s native traversal. It repeats the check in a fixed order, in reverse and (for larger sets) with a rotation. Independent sets also get opposing directions, while aliases of one set stay together. This detects comparisons such as `list(set(a)) == list(set(b))` that can appear to work if both sides are always sorted the same way. The interpreter stops on a difference in returned value or exception type. Converting a multi-element set directly to text or using a set as a key/value pair in `dict()` also stops. Use `==` and `!=` to compare strings, numbers and tuples. Identity on these values can depend on the Python implementation. Use `sorted(items)` when a stable sequence matters. These sampled traversals do not prove invariance under every possible order. The interpreter checks output values and exceptions. Mutation of the input itself is outside the contract.

### Long observations

The catalog compares the entire result before formatting the observed value. The JSON field `actual` is a preview of up to 320 characters. On success the workbench labels a shortened observation, and `expected_repr` retains the complete matched value. Long failures describe the first different sequence index, differing dictionary key or returned type before the preview. Sequence indices start at zero. The preview is for people and repair prompts. The full comparison determines the score.

A pre-release record that stored only the first 320 characters of a failed observation may require its original viewer for exact replay. The verifier still requires an exact match. All long observations in the bundled catalog study are successful checks and reproduce with this release.

### Pasting inputs

The workbench keeps pasted text intact and reports the limit before running an oversized input. Python source is limited to 8,000 characters per function. A challenge accepts up to 16 KiB of UTF-8 JSON, subject to the selected contract. The complete JSON request, including all source and inputs, must fit in 48 KiB (128 KiB when checking a revision of a custom brief). Compact JSON or unescaped Unicode can reduce its size.

### Saving work

**Save fields** creates a plaintext file only after confirmation. It contains the current draft, both Patch lab editors and examples, or the entire custom brief including the reference and separate examples, depending on which editor you use. Keep the file private. **Open fields** checks the format, editor, catalog task where applicable and a 1 MiB size limit. Restoring fields replaces the selected editor after confirmation. It performs no evaluation or model call. The tab keeps no persistent copy in local storage.

**Save this check** exports just the extra typed argument and contract expectation as a unittest. The module includes the final source fingerprint for comparison. It does not enforce that fingerprint, so a developer can run the same check on a later repair. A failed extra check is shown separately and cannot rewrite the saved evidence. History flags a failed extra check against the final code even if a later extra input passes. Use **Show last failed input** to reopen the most recent miss. The tab keeps only the current input and most recent miss per record, until reload or eviction from memory. Download important tests before moving on.

## Patch lab

The reference and candidate may use a new function name. Both must have the same ASCII identifier, beginning with a letter, up to 63 characters, and one positional argument. Both run in the bounded evaluator. Provide 1–8 distinct JSON examples, each an integer in [−10,000, 10,000], a string up to 96 characters, or a flat list of up to 12 such numbers or strings. Return a JSON-compatible value whose ASCII representation is at most 900 characters. Integer outputs, including nested ones, must have absolute value below 2^53. Dictionary keys must be strings. The interface preserves a Python display of results to distinguish values like `1` and `1.0`.

Patch lab retains the examples and up to 16 local variants, including neighboring integers, case swaps, whitespace, reversed lists and repeated values. With an integer example it can then add up to 12 distinct inputs from direct integer comparisons in either function. The [threshold report](THRESHOLDS.md) shows covered and skipped values. This static pass does not infer aliases or prove a branch executed. The separate brief workflow keeps its own frozen inputs. The reference specifies behavior for each input. Matching exception classes count as equivalent. Check that generated variants are in domain. The tool does not measure side effects or establish that the reference itself is correct. JSON results and repair notes can contain your inputs and outputs. Exported tests import the function from a reviewed `solution.py` under standard Python privileges.

The patch CLI returns 0 for no observed differences, 1 for any difference and 2 when comparison stops. The tool does not apply changes or call a provider.

## Local model briefs

[Build from a brief](BRIEFS.md) is a separate, opt-in workflow. It uses Patch lab’s evaluator, output limits and comparisons. The browser sends a request to the loopback app. A fresh run shares the function name, type, optional bounds and public requirement with a local structured model. Failed inputs and their reference outcomes can enter later prompts. Neither the source of the reference nor the separate example list is used to construct prompts. Saved rechecks and **Try my fix** make no model calls. Downloads may contain the full reference, examples and model replies. Treat those files as private.

Editor checks use arguments supplied by the browser and freshly recomputed reference values. They serve local exploration after the test data is visible. They never replace an agent result or become part of its evidence record. The edit request limit is 128 KiB. Large valid inputs or outputs can still exceed the worker’s byte, time or step limits and stop the comparison.

## Evidence and errors

`passed` requires both the generated and external suites. `missed` means a generated pass and an external failure. `failed` indicates a generated failure remains. `error` means the run stopped early. The legacy JSON boolean `tests_passed` describes only the generated suite. Gate on `status`.

A saved record is a reproducibility aid. The verifier reconstructs the manifest and expectations, runs revisions, checks fingerprints and diffs, and recomputes case outcomes and contributions. It cannot authenticate the model, call times, notes, prompts or provider history. Keep the project and recordings from a trusted source. A stopped generation without a completed suite has no full behavioral replay.

See [Python's AST documentation](https://docs.python.org/3/library/ast.html) for the parser's resource limitations and [subprocess](https://docs.python.org/3/library/subprocess.html) for process execution semantics.
