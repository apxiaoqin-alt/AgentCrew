"""python -m agentcrew --serve | --mode demo|live TASK | --compare | --verify FILE"""

import argparse
import json
import sys
from pathlib import Path

from .core import AgentCrew
from .replay import verify_record
from .runner import RunnerError
from .study import compare
from .tasks import SPECS


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="agentcrew", description="Trace a coding crew's decisions back to executable checks."
    )
    p.add_argument("task", nargs="*", help="contract name: " + ", ".join(SPECS))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--serve", action="store_true", help="open a loopback-only web service")
    mode.add_argument(
        "--compare",
        action="store_true",
        help="offline ablation by default; --mode live runs a six-run solo study",
    )
    mode.add_argument("--verify", type=Path, metavar="RECORD", help="recheck a JSON run offline")
    mode.add_argument(
        "--transfer",
        action="store_true",
        help="recheck the recorded solo miss, or --mode live for a fresh repair",
    )
    mode.add_argument(
        "--inspect", type=Path, metavar="FILE", help="check your own function offline"
    )
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--json", action="store_true", help="emit evidence as JSON")
    p.add_argument("--mode", choices=("demo", "live"), help="single runs auto-select if omitted")
    p.add_argument("--no-coder-b", action="store_true", help="remove independent edge probes")
    p.add_argument(
        "--no-diagnosis",
        action="store_true",
        help="omit the static review hint during a Live transfer",
    )
    p.add_argument("--strict", action="store_true", help="require Live without template fallback")
    args = p.parse_args(argv)
    if (args.serve or args.verify or args.compare or args.transfer) and (
        args.task or args.no_coder_b
    ):
        p.error("Task selection and --no-coder-b apply to individual runs.")
    if args.no_diagnosis and not (args.transfer and args.mode == "live"):
        p.error("--no-diagnosis applies to --transfer --mode live.")
    if args.strict and args.mode == "demo":
        p.error("Strict Live cannot be combined with Demo.")
    if (args.inspect or args.verify) and (args.mode == "live" or args.strict):
        p.error("Inspect and Verify are local-only.")
    if (args.transfer or args.compare) and args.strict and args.mode != "live":
        p.error("Select --mode live for a strict model experiment.")
    try:
        if args.serve:
            from .server import serve

            if not 1 <= args.port <= 65535:
                p.error("Port must be between 1 and 65535.")
            serve(args.port, mode="live" if args.strict else args.mode, strict=args.strict)
            return 0
        if args.verify:
            if args.verify.stat().st_size > 2_000_000:
                p.error("Run record too large.")
            data = verify_record(json.loads(args.verify.read_text(encoding="utf-8-sig")))
            print(json.dumps(data, indent=2))
            return 0
        if args.transfer:
            from .transfer import transfer, verify_case

            if args.mode != "live":
                print(json.dumps(verify_case(), indent=2))
                return 0
            run = transfer(include_diagnosis=not args.no_diagnosis)
            print(json.dumps(run.to_dict(), indent=2) if args.json else run.report_markdown)
            return 0 if run.status == "passed" else 2 if run.status == "error" else 1
        if args.compare:
            data = compare(live=args.mode == "live")
            print(json.dumps(data, indent=2))
            return int(
                any(
                    item.get("status") == "error"
                    for row in data["rows"]
                    for item in row.values()
                    if isinstance(item, dict)
                )
            )
        draft = None
        if args.inspect:
            if args.inspect.stat().st_size > 32000:
                p.error("Function file too large.")
            draft = args.inspect.read_text(encoding="utf-8-sig")
        task = " ".join(args.task) or "fibonacci"
        run = AgentCrew(
            mode="live" if args.strict else args.mode,
            strict=args.strict,
            enable_coder_b=not args.no_coder_b,
        ).run(task, draft=draft)
        print(json.dumps(run.to_dict(), indent=2) if args.json else run.report_markdown)
        return 0 if run.status == "passed" else 2 if run.status == "error" else 1
    except (
        KeyError,
        ValueError,
        OSError,
        TypeError,
        RunnerError,
        SyntaxError,
        RecursionError,
        AttributeError,
        IndexError,
    ) as exc:
        print(
            "AgentCrew: " + ("Invalid or incomplete record." if args.verify else str(exc)),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
