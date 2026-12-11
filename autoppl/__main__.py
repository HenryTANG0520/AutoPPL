"""CLI for offline verification and supervised iPhone Mirroring sessions."""
import argparse
import json
import sys
import time
from pathlib import Path
from . import __version__
from .core import Observation, Project, replay, save_new


def main(argv=None):
    parser = argparse.ArgumentParser(description="AutoPPL iPhone 镜像观察助手")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("replay", help="离线结构化场景验证")
    run.add_argument("scenario", type=Path)
    run.add_argument("--output", type=Path, default=Path("runs"))
    session = commands.add_parser("mirror", help="iPhone 镜像人工监督 JSONL 会话")
    session.add_argument("--project", required=True, choices=["M24", "M37", "M39"])
    session.add_argument("--session", required=True)
    session.add_argument("--item", default="")
    session.add_argument("--output", type=Path, default=Path("runs"))
    args = parser.parse_args(argv)
    project = None
    try:
        if args.command == "replay":
            result = replay(json.loads(args.scenario.read_text(encoding="utf-8")), args.output)
        else:
            project = Project(args.project, args.session, args.item, mode="mirror-assisted")
            print(json.dumps(dict(event="ready", session=args.session, epoch=0, input_backend="external_operator")))
            for line in sys.stdin:
                message = json.loads(line)
                if "control" in message:
                    project.control(message["control"])
                    request = None
                else:
                    payload = dict(message["observation"])
                    payload.setdefault("at", time.time())
                    if payload.get("evidence") != "live_annotation":
                        raise ValueError("mirror requires live_annotation evidence and reference")
                    request = project.advance(Observation(**payload), time.time())
                print(json.dumps(dict(status=project.status, epoch=project.epoch, request=request), ensure_ascii=False), flush=True)
                if project.status not in {"running", "paused"}:
                    break
            if project.status in {"running", "paused"}:
                project.finish("partial", "observation_source_exhausted")
            result = project.report()
            save_new(args.output / project.id / "report.json", result)
        print(json.dumps({k: v for k, v in result.items() if k != "events"}, ensure_ascii=False))
        return {"completed": 0, "partial": 2, "stopped": 130}.get(result["status"], 1)
    except KeyboardInterrupt:
        if project:
            project.control("stop")
            save_new(args.output / project.id / "report.json", project.report())
        return 130
    except (ValueError, TypeError, KeyError, OSError) as error:
        if project:
            project.finish("failed", str(error))
            try:
                save_new(args.output / project.id / "report.json", project.report())
            except OSError as save_error:
                print(str(save_error), file=sys.stderr)
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
