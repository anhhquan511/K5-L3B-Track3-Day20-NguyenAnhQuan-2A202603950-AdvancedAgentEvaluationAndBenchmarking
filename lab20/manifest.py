"""Block 3.4 — build, validate and freeze baseline_manifest.yaml (Gate 4)."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

import yaml

from .common import BENCH_DIR, CONFIG, HARNESS_DIR, ROOT, SLICES, load_yaml
from .preflight import check_lockfile, sha256_file, tree_sha256, verify_checksums, verify_harness_pin

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ICT = timezone(timedelta(hours=7))


def harness_commit_sha(path: Path = HARNESS_DIR) -> dict:
    """Commit SHA of the team harness.
    * inside a git work tree whose top level is this lab folder: ``git rev-parse HEAD`` + ``dirty`` =
      (``git status --porcelain -- <path>`` non-empty), source "git";
    * otherwise (e.g. a zip hand-out, or the lab unpacked inside some unrelated outer repository whose HEAD says
      nothing about this harness): sha1 of the tree_sha256 string of the harness folder, source "content-sha1",
      dirty False.
    Return {"sha": 40-hex, "source": ..., "dirty": bool}."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        if Path(top).resolve() != ROOT.resolve():
            raise subprocess.CalledProcessError(1, "git")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=path, capture_output=True,
                               text=True, check=True).stdout.strip() != ""
        if SHA1_RE.match(sha):
            return {"sha": sha, "source": "git", "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"sha": hashlib.sha1(tree_sha256(path).encode()).hexdigest(), "source": "content-sha1", "dirty": False}


def compute_budget_cap(full_run_cost_usd: float, sprint_plan: dict) -> float:
    """Hard budget cap for N21-N23 = full_run_cost x (sum of sprint full_runs + regression_runs) x (1 + safety_margin),
    rounded UP to the next cent (beware float noise: round to 6 decimals before the ceiling)."""
    sprint_runs = sum(s["full_runs"] for s in sprint_plan["sprints"].values())
    total_runs = sprint_runs + sprint_plan["regression_runs"]
    raw = float(full_run_cost_usd) * total_runs * (1.0 + float(sprint_plan["safety_margin"]))
    clean = Decimal(f"{raw:.6f}")
    return float(clean.quantize(Decimal("0.01"), rounding=ROUND_CEILING))


def build_manifest(team_name: str, baseline: dict, exclusions: list[dict], k: int, n_trials: int,
                   harness: str = "team", simulator: str = "ref", model: str = "team",
                   frozen_at: str | None = None) -> dict:
    """Assemble the manifest following the template in the lab guide (same keys, same order).

    * benchmark.repo_commit_sha  <- PIN.json commit_sha (only if the tree hash still matches PIN.json, else raise)
    * benchmark.task_ids_sha256  <- sha256 of the ORIGINAL slices/retail_dev_task_ids.json (must match SHA256SUMS)
    * benchmark.total_tasks      <- number of ids in that file; also add evaluated_tasks (after exclusions)
    * harness.git_commit_sha     <- harness_commit_sha() (the team's own commit) + sha_source + dirty
    * harness.release_sha / release_tree_match <- agent_harness/PIN.json and verify_harness_pin(HARNESS_DIR)
    * harness.system_prompt_sha256 <- sha256 of the prompt file of the harness used for the baseline
    * models.*                   <- SNAPSHOT ids (never aliases) + params from config/models.yaml
    * protocol.hard_budget_cap_usd_n21_n23 <- compute_budget_cap(baseline full_run_cost_usd, sprint_plan)
    * baseline_metrics           <- rounded: rates 4 d.p., USD 4 d.p., seconds 2 d.p.
    * environment                <- python version, requirements.lock sha256 and the INSTALLED versions
                                    (check_lockfile); refuse to build if the lockfile check fails
    """
    registry = load_yaml(CONFIG / "models.yaml")
    eval_cfg = load_yaml(CONFIG / "eval_config.yaml")
    guard = eval_cfg["guardrails"]
    sprint_plan = load_yaml(CONFIG / "sprint_plan.yaml")
    pin = json.loads((BENCH_DIR / "PIN.json").read_text())
    rel = baseline["reliability"]
    econ = baseline["economics"]

    computed_bench_tree = tree_sha256(BENCH_DIR)
    if computed_bench_tree != pin["tree_sha256"]:
        raise ValueError(
            f"benchmark tree hash mismatch: {computed_bench_tree} != {pin['tree_sha256']}"
        )

    sums = verify_checksums(SLICES / "SHA256SUMS")
    if not sums.get("retail_dev_task_ids.json"):
        raise ValueError("slices/retail_dev_task_ids.json does not match slices/SHA256SUMS")

    lock_path = ROOT / "requirements.lock"
    lock = check_lockfile(lock_path)
    if not lock["ok"]:
        raise ValueError("lockfile check failed: " + "; ".join(lock["mismatches"]))

    orig_slice_path = SLICES / "retail_dev_task_ids.json"
    orig_data = json.loads(orig_slice_path.read_text(encoding="utf-8"))
    orig_ids = orig_data["task_ids"] if isinstance(orig_data, dict) else orig_data

    hc = harness_commit_sha(HARNESS_DIR)
    hpin = verify_harness_pin(HARNESS_DIR)
    prompt_rel = registry["harnesses"][harness]["system_prompt"]
    prompt_sha = sha256_file(ROOT / prompt_rel)

    target_entry = registry["targets"][model]
    sim_entry = registry["simulators"][simulator]
    budget_cap = compute_budget_cap(econ["full_run_cost_usd"], sprint_plan)
    ts = frozen_at or datetime.now(ICT).isoformat(timespec="seconds")

    return {
        "team_name": team_name,
        "frozen_at": ts,
        "benchmark": {
            "name": "tau2-bench-retail",
            "version": pin["version"],
            "repo_commit_sha": pin["commit_sha"],
            "tree_sha256": pin["tree_sha256"],
            "task_ids_file": "slices/retail_dev_task_ids.json",
            "task_ids_sha256": sha256_file(orig_slice_path),
            "total_tasks": len(orig_ids),
            "evaluated_tasks": int(rel["N_tasks"]),
            "audit_exclusions": [
                {"id": e["id"], "reason": e["reason"], "trajectories": list(e["trajectories"])}
                for e in exclusions
            ],
        },
        "harness": {
            "name": harness,
            "git_commit_sha": hc["sha"],
            "sha_source": hc["source"],
            "dirty": hc["dirty"],
            "release_sha": hpin["release_sha"],
            "release_tree_match": hpin["ok"],
            "system_prompt_file": prompt_rel,
            "system_prompt_sha256": prompt_sha,
        },
        "models": {
            "target_model": target_entry["snapshot"],
            "target_params": dict(target_entry["params"]),
            "user_simulator": sim_entry["snapshot"],
            "simulator_params": dict(sim_entry["params"]),
        },
        "protocol": {
            "k": int(k),
            "n_trials": int(n_trials),
            "max_turns": int(guard["max_turns"]),
            "request_timeout_sec": guard["request_timeout_sec"],
            "max_retries": int(guard["max_retries"]),
            "seed": eval_cfg["seed"],
            "hard_budget_cap_usd_n21_n23": budget_cap,
        },
        "baseline_metrics": {
            "pass_1": round(float(rel["pass_1"]), 4),
            "ci_95_pass_1_wilson": [round(float(x), 4) for x in rel["pass_1_wilson_ci"]],
            "pass_k": round(float(rel["pass_k"]), 4),
            "ci_95_pass_k": [round(float(x), 4) for x in rel["pass_k_bootstrap_ci"]],
            "cost_per_solved_task_usd": round(float(econ["cost_per_solved_task_usd"]), 4),
            "latency_per_solved_task_sec": round(float(econ["latency_per_solved_task_sec"]), 2),
            "p50_latency_sec": round(float(econ["p50_latency_sec"]), 2),
            "p95_latency_sec": round(float(econ["p95_latency_sec"]), 2),
            "eval_overhead_usd": round(float(econ["eval_overhead_usd"]), 4),
            "full_run_cost_usd": round(float(econ["full_run_cost_usd"]), 4),
        },
        "environment": {
            "python": lock["python"],
            "requirements_lock_sha256": sha256_file(lock_path),
            "packages": dict(lock["packages"]),
        },
    }


def validate_manifest(m: dict) -> list[str]:
    """Gate 4 checks. Return problems (empty == OK):
      * team_name set and not a template placeholder (contains '<' or '>');
      * frozen_at parses as ISO-8601 WITH a timezone offset;
      * benchmark.repo_commit_sha and harness.git_commit_sha are 40 lowercase hex;
        benchmark.task_ids_sha256 and harness.system_prompt_sha256 are 64 lowercase hex;
      * models.target_model / models.user_simulator present and contain neither 'latest' nor 'preview';
      * protocol: 1 <= k <= n_trials (ints) and hard_budget_cap_usd_n21_n23 > 0;
      * baseline_metrics: pass_1, pass_k in [0, 1]; ci_95_pass_k = [lo, hi] with lo <= pass_k <= hi;
        cost/latency/overhead values >= 0;
      * every audit_exclusions entry has id and reason in {Ambiguous-Instruction, Checker-Bug}.
      * harness.dirty is not True: a manifest frozen from uncommitted harness changes is not reproducible.
    """
    problems: list[str] = []
    if not isinstance(m, dict):
        return ["manifest must be a mapping"]

    def is_int(x) -> bool:
        return isinstance(x, int) and not isinstance(x, bool)

    def is_num(x) -> bool:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and not math.isnan(x)

    team = m.get("team_name")
    if not isinstance(team, str) or not team.strip() or "<" in team or ">" in team:
        problems.append(f"invalid team_name: {team!r}")

    frozen_at = m.get("frozen_at")
    if not isinstance(frozen_at, str):
        problems.append("missing or invalid frozen_at")
    else:
        try:
            dt = datetime.fromisoformat(frozen_at)
            if dt.tzinfo is None or dt.utcoffset() is None:
                problems.append(f"frozen_at lacks timezone offset: {frozen_at!r}")
        except ValueError:
            problems.append(f"frozen_at is not valid ISO-8601: {frozen_at!r}")

    bench = m.get("benchmark")
    if not isinstance(bench, dict):
        problems.append("missing 'benchmark' section")
    else:
        if not isinstance(bench.get("repo_commit_sha"), str) or not SHA1_RE.match(bench["repo_commit_sha"]):
            problems.append(f"invalid benchmark.repo_commit_sha: {bench.get('repo_commit_sha')!r}")
        if not isinstance(bench.get("task_ids_sha256"), str) or not SHA256_RE.match(bench["task_ids_sha256"]):
            problems.append(f"invalid benchmark.task_ids_sha256: {bench.get('task_ids_sha256')!r}")
        excl = bench.get("audit_exclusions")
        if not isinstance(excl, list):
            problems.append("benchmark.audit_exclusions must be a list")
        else:
            for idx, e in enumerate(excl):
                if not isinstance(e, dict):
                    problems.append(f"audit_exclusions[{idx}] must be a dict")
                    continue
                if not isinstance(e.get("id"), str) or not e["id"].strip():
                    problems.append(f"audit_exclusions[{idx}] missing valid id")
                if e.get("reason") not in {"Ambiguous-Instruction", "Checker-Bug"}:
                    problems.append(f"audit_exclusions[{idx}] invalid reason: {e.get('reason')!r}")

    harness = m.get("harness")
    if not isinstance(harness, dict):
        problems.append("missing 'harness' section")
    else:
        if not isinstance(harness.get("git_commit_sha"), str) or not SHA1_RE.match(harness["git_commit_sha"]):
            problems.append(f"invalid harness.git_commit_sha: {harness.get('git_commit_sha')!r}")
        if not isinstance(harness.get("system_prompt_sha256"), str) or not SHA256_RE.match(harness["system_prompt_sha256"]):
            problems.append(f"invalid harness.system_prompt_sha256: {harness.get('system_prompt_sha256')!r}")
        if harness.get("dirty") is True:
            problems.append("harness.dirty is True (uncommitted harness changes)")

    models = m.get("models")
    if not isinstance(models, dict):
        problems.append("missing 'models' section")
    else:
        for field in ("target_model", "user_simulator"):
            val = models.get(field)
            if not isinstance(val, str) or not val.strip():
                problems.append(f"missing models.{field}")
            elif "latest" in val.lower() or "preview" in val.lower():
                problems.append(f"models.{field} must be a pinned snapshot, not moving target: {val!r}")

    proto = m.get("protocol")
    if not isinstance(proto, dict):
        problems.append("missing 'protocol' section")
    else:
        kv, nv = proto.get("k"), proto.get("n_trials")
        if not (is_int(kv) and is_int(nv) and 1 <= kv <= nv):
            problems.append(f"invalid protocol k={kv!r}, n_trials={nv!r}")
        cap = proto.get("hard_budget_cap_usd_n21_n23")
        if not (is_num(cap) and cap > 0):
            problems.append(f"invalid protocol.hard_budget_cap_usd_n21_n23: {cap!r}")

    bm = m.get("baseline_metrics")
    if not isinstance(bm, dict):
        problems.append("missing 'baseline_metrics' section")
    else:
        p1, pk = bm.get("pass_1"), bm.get("pass_k")
        if not (is_num(p1) and 0.0 <= p1 <= 1.0):
            problems.append(f"invalid baseline_metrics.pass_1: {p1!r}")
        if not (is_num(pk) and 0.0 <= pk <= 1.0):
            problems.append(f"invalid baseline_metrics.pass_k: {pk!r}")
        ci = bm.get("ci_95_pass_k")
        if not (isinstance(ci, (list, tuple)) and len(ci) == 2 and is_num(ci[0]) and is_num(ci[1])):
            problems.append(f"invalid baseline_metrics.ci_95_pass_k: {ci!r}")
        else:
            lo, hi = ci
            if not (0.0 <= lo <= hi <= 1.0) or (is_num(pk) and not (lo <= pk <= hi)):
                problems.append(f"baseline_metrics.ci_95_pass_k={ci!r} inconsistent with pass_k={pk!r}")
        for field in (
            "cost_per_solved_task_usd",
            "latency_per_solved_task_sec",
            "p95_latency_sec",
            "eval_overhead_usd",
        ):
            val = bm.get(field)
            if not (is_num(val) and val >= 0):
                problems.append(f"invalid baseline_metrics.{field}: {val!r}")
        for opt_field in ("p50_latency_sec", "full_run_cost_usd"):
            if opt_field in bm and not (is_num(bm[opt_field]) and bm[opt_field] >= 0):
                problems.append(f"invalid baseline_metrics.{opt_field}: {bm[opt_field]!r}")

    return problems


def write_manifest(m: dict, path: Path) -> None:
    problems = validate_manifest(m)
    if problems:
        raise ValueError("manifest invalid:\n - " + "\n - ".join(problems))
    path.write_text("# Frozen baseline contract — Milestone C-M1. Do NOT edit by hand after the freeze.\n"
                    + yaml.safe_dump(m, sort_keys=False, allow_unicode=True), encoding="utf-8")
