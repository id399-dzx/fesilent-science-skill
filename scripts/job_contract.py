#!/usr/bin/env python3
"""Atomic job state and artifact-ledger contracts for fesilent-science-skill."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


PHASES = (
    "INITIALIZED", "INPUT_PREPARED", "ROUTED", "TEXT_VALIDATED",
    "RENDERING", "RENDERED", "QA_PASSED", "COMPLETED",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def event(status: str, detail: str = "") -> dict:
    item = {"status": status, "at": utc_now()}
    if detail:
        item["detail"] = detail
    return item


def command_init(args: argparse.Namespace) -> dict:
    source = args.source.resolve()
    if not source.is_file():
        raise ValueError(f"source is not a file: {source}")
    source_record = {"path": str(source), "sha256": sha256_file(source), "size_bytes": source.stat().st_size}
    if args.state.exists():
        state = read_json(args.state)
        if state.get("schema_version") != "1.0" or state.get("job_id") != args.job_id:
            raise ValueError("existing job state identity does not match")
        if state.get("source", {}).get("sha256") != source_record["sha256"]:
            raise ValueError("resume source hash does not match the existing job")
        if state.get("requested_mode") != args.requested_mode:
            raise ValueError("resume requested mode does not match the existing job")
    else:
        state = {
            "schema_version": "1.0", "job_id": args.job_id, "status": "INITIALIZED",
            "last_success_status": "INITIALIZED", "requested_mode": args.requested_mode,
            "selected_mode": None, "source": source_record, "history": [event("INITIALIZED")],
        }
        write_json_atomic(args.state, state)
    if not args.ledger.exists():
        write_json_atomic(args.ledger, {"schema_version": "1.0", "job_id": args.job_id, "artifacts": []})
    return state


def command_resume(args: argparse.Namespace) -> dict:
    state = read_json(args.state)
    if state["status"] == "FAILED":
        restored = state.get("last_success_status", "INITIALIZED")
        state["status"] = restored
        state["history"].append(event(restored, "resume-after-failure"))
        write_json_atomic(args.state, state)
    return state


def command_advance(args: argparse.Namespace) -> dict:
    state = read_json(args.state)
    current, target = state["status"], args.status
    if current == "FAILED":
        raise ValueError("job is FAILED; run the resume command before advancing")
    if current not in PHASES or target not in PHASES:
        raise ValueError(f"invalid phase transition: {current} -> {target}")
    current_index, target_index = PHASES.index(current), PHASES.index(target)
    if target_index <= current_index:
        return state
    if target_index != current_index + 1:
        raise ValueError(f"non-adjacent phase transition: {current} -> {target}")
    state["status"] = target
    state["last_success_status"] = target
    if args.selected_mode:
        state["selected_mode"] = args.selected_mode
    state["history"].append(event(target, args.detail))
    write_json_atomic(args.state, state)
    return state


def command_fail(args: argparse.Namespace) -> dict:
    state = read_json(args.state)
    if state.get("status") != "FAILED":
        state["last_success_status"] = state.get("status", "INITIALIZED")
    state["status"] = "FAILED"
    state["failure"] = {"at": utc_now(), "reason": args.reason[:2000]}
    state.setdefault("history", []).append(event("FAILED", args.reason[:500]))
    write_json_atomic(args.state, state)
    return state


def command_record(args: argparse.Namespace) -> dict:
    ledger = read_json(args.ledger)
    artifact = args.path.resolve()
    if not artifact.is_file():
        raise ValueError(f"artifact is not a file: {artifact}")
    record = {
        "role": args.role, "path": str(artifact), "sha256": sha256_file(artifact),
        "size_bytes": artifact.stat().st_size, "producer": args.producer,
        "recorded_at": utc_now(), "required": not args.optional,
    }
    artifacts = ledger.setdefault("artifacts", [])
    artifacts[:] = [item for item in artifacts if not (item.get("role") == args.role and item.get("path") == str(artifact))]
    artifacts.append(record)
    artifacts.sort(key=lambda item: (item["role"], item["path"]))
    write_json_atomic(args.ledger, ledger)
    return record


def command_validate(args: argparse.Namespace) -> dict:
    ledger = read_json(args.ledger)
    failures: list[dict] = []
    for artifact in ledger.get("artifacts", []):
        path = Path(artifact["path"])
        if not path.is_file():
            if artifact.get("required", True):
                failures.append({"role": artifact["role"], "reason": "missing", "path": str(path)})
            continue
        if sha256_file(path) != artifact["sha256"]:
            failures.append({"role": artifact["role"], "reason": "sha256-mismatch", "path": str(path)})
    result = {"ok": not failures, "artifact_count": len(ledger.get("artifacts", [])), "failures": failures}
    if failures:
        raise ValueError(json.dumps(result, ensure_ascii=False))
    return result


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--state", type=Path, required=True); init.add_argument("--ledger", type=Path, required=True)
    init.add_argument("--job-id", required=True); init.add_argument("--source", type=Path, required=True)
    init.add_argument("--requested-mode", required=True); init.set_defaults(handler=command_init)
    resume = sub.add_parser("resume"); resume.add_argument("--state", type=Path, required=True); resume.set_defaults(handler=command_resume)
    advance = sub.add_parser("advance"); advance.add_argument("--state", type=Path, required=True)
    advance.add_argument("--status", choices=PHASES, required=True); advance.add_argument("--selected-mode", default="")
    advance.add_argument("--detail", default=""); advance.set_defaults(handler=command_advance)
    fail = sub.add_parser("fail"); fail.add_argument("--state", type=Path, required=True)
    fail.add_argument("--reason", required=True); fail.set_defaults(handler=command_fail)
    record = sub.add_parser("record"); record.add_argument("--ledger", type=Path, required=True)
    record.add_argument("--role", required=True); record.add_argument("--path", type=Path, required=True)
    record.add_argument("--producer", required=True); record.add_argument("--optional", action="store_true")
    record.set_defaults(handler=command_record)
    validate = sub.add_parser("validate"); validate.add_argument("--ledger", type=Path, required=True)
    validate.set_defaults(handler=command_validate)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        result = args.handler(args)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(str(error), file=os.sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
