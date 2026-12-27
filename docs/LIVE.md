# Run a fresh coding model

All evidence supplied with the app can be inspected without model access. In **Live**, generation needs a Chat Completions-compatible endpoint. The server reads configuration from its startup environment. Save any work and restart the process after changes.

If no model is configured, the default **Live setup** button opens instructions without making a generation request. It also offers a saved check-in run and Demo. Explicitly unchecking **Stop instead of switching to Demo** changes that action to **Run fallback**. A server started with strict mode enforced keeps the option locked. A configured endpoint can still go offline. Strict requests then stop with a visible error. With fallback enabled, a completely substituted request appears as **Live → Demo fallback** in the result, Sources and History. Its JSON retains `requested_mode=live`, `mode=demo` and `fallback_occurred=true`.

## Local model

The saved runs used [Qwen2.5-Coder-7B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF) and [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md). These are optional downloads. Neither the runtime nor the weights are bundled. Use one terminal for your local model server. The experiment used build b13368, an 8,192-token total context and two slots.

```sh
llama-server -m qwen2.5-coder-7b-instruct-q4_k_m.gguf -a Qwen2.5-Coder-7B-Instruct-Q4_K_M --host 127.0.0.1 --port 18767 -c 8192 -np 2 -t 8 -tb 10 --no-ui
```

In another terminal, use these process-level settings in PowerShell.

```powershell
$env:AGENTCREW_LOCAL = "1"
$env:AGENTCREW_API_BASE = "http://127.0.0.1:18767/v1"
$env:AGENTCREW_MODEL = "Qwen2.5-Coder-7B-Instruct-Q4_K_M"
python -m agentcrew --mode live --strict clean_checkins
```

On a POSIX shell use

```sh
export AGENTCREW_LOCAL=1
export AGENTCREW_API_BASE=http://127.0.0.1:18767/v1
export AGENTCREW_MODEL=Qwen2.5-Coder-7B-Instruct-Q4_K_M
python -m agentcrew --mode live --strict clean_checkins
```

Local mode requires a loopback base URL and omits authorization headers. It enables a JSON schema for input proposals by default. A server without this feature can use `AGENTCREW_SCHEMA=0` for individual runs. That makes well-formed output less predictable.

**Which inputs can the model propose?** In structured mode, the prompt and the [response schema](../agentcrew/backend.py) agree. A check-in input holds up to six strings of 16 characters each. Fibonacci accepts integers from −100 to 100, Booleans and strings of at most 32 characters. The text tasks accept up to 80 characters. Other structured tasks accept integers from −100 to 100. This applies to Solo, Tester and Coder-B. Free-form and manual checks can use a wider domain, including a float such as `1.0` for Fibonacci. The earlier recordings used the old wording, which allowed up to 24 check-in strings and mentioned floats even when structured decoding excluded them. The [new study](MATCHED.md) uses the aligned prompts.

## Build from a brief

Use the local configuration above with structured output enabled. Run `python start_agentcrew.py` and open **Patch lab → Build from a brief**. Load a saved example, choose **Use as a starting point**, edit the fields and select **Run local agents**. Confirm the public text before sending it. A configured loopback address does not guarantee that the service behind it keeps data private. Only use a model server you trust. No hosted generation or fixture fallback is available in this workflow.

For the CLI, pass a request to `python -m agentcrew.rebuild run examples/rebuild/request.json`. It prints the complete record, including the reference and private inputs. Save that output as UTF-8 for offline verification. [Read the data flow and exit codes](BRIEFS.md).

## Hosted model

Configure `AGENTCREW_API_KEY` through your own secret manager or protected process environment. Set `AGENTCREW_API_BASE` to the approved HTTPS base URL, `AGENTCREW_MODEL` to the deployment name and `AGENTCREW_LOCAL=0`. Never put a key in a task, web form, command argument, screenshot or repository. No dotenv file is read.

The client appends `/chat/completions`, sends a system/user message pair with `temperature=0.1` and `max_tokens=640`, and expects text in `choices[0].message.content`. Hosted schema support is opt-in via `AGENTCREW_SCHEMA=1`. Check compatibility, privacy and costs with the selected provider. Hosted inference was not used to produce the bundled results.

## Commands and failure behavior

| Command after `python -m agentcrew` | Purpose |
| --- | --- |
| `--serve` | Open the recorded case offline. Select Live to request fresh work. |
| `--serve --mode demo` | Disable new model runs on this server. |
| `--serve --mode live --strict` | Preselect Live and prevent any fallback for Live requests. |
| `--mode live --strict clean_checkins` | Up to six calls for one fresh run. |
| `--compare --mode live` | Six strict runs over three contracts. At most 36 calls. |
| `--transfer --mode live` | Reuse the bundled solo draft and frozen inputs. Request up to two fresh repairs. |
| `--transfer --mode live --no-diagnosis` | Same repair path with the static hint withheld. |

When both coder requests fail, strict mode records the two role-specific reasons without exposing the provider's error text. New catalog call records also include the SHA-256 of the system and user messages joined by one newline. A repair call states whether a static diagnosis was included. Older saved runs predate these fields. These local records cannot authenticate a provider.

The normal run budget is 240 seconds and each model request waits up to 90 seconds. A rejected connection, timeout, malformed input batch, invalid finding ID or incomplete reply stops strict generation. With strict disabled, eligible failures produce explicit events and a provenance warning. A failed network call can disable subsequent provider requests in that run. A blocked program, worker failure or exhausted time budget stops execution. Provider-side work can continue after the local client times out.

If presenting without a reliable model, use **Saved run · offline** and **Recheck locally**. Say that generation was recorded and execution is local. Demo mode uses prewritten code. Neither requires a key.

## Repeat the larger protocol

`python -m agentcrew.replication run my-new-study` starts 42 sequential runs with a local structured endpoint only. It requires a fresh output directory. Expect substantial CPU time. Seeds are 17, 59 and 103. Each seed covers all seven tasks and both conditions. The first arm alternates across pairs. A stopped arm gets zero external points. Full passes, model calls, time and reported tokens are counted separately. `python -m agentcrew.replication verify my-new-study` checks completed behavioral records and recomputes all totals offline. The verifier cannot repeat historical outages or authenticate a model server.

For the bundled records use `python -m agentcrew.replication verify examples/replication`. It also recomputes the separate post-study crossover if a `crossover.json` is present. Run `python -m agentcrew.replication crossover my-new-study` to emit this analysis for a fresh study. It prints JSON to the terminal and leaves the collected data untouched. Seed values are sent to the local server. A seed does not guarantee identical output across builds, hardware or concurrent requests.
