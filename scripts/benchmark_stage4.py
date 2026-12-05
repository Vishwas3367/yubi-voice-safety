from __future__ import annotations

"""Reproducible Stage 4 performance and scalability benchmark suite.

Measures:
  A. Rule-engine-only throughput and latency
  B. API ingestion & read endpoint latency/throughput across concurrency 1..100
  C. Asynchronous end-to-end completion vs API response latency
  D. Celery worker concurrency scaling (c=1, 2, 4, 8), queue depth & backlog recovery
  E. PostgreSQL connection/query telemetry & Redis metrics

Run inside project root against live Docker PostgreSQL 16 + Redis 7 containers.
"""

import argparse
import asyncio
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import redis

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from voice_safety.detection.rule_engine import RuleEngine
from voice_safety.preprocessing.normalizer import normalize_text
from voice_safety.preprocessing.redaction import redact_text

INGEST_HEADERS = {"X-API-Key": "dev-ingest-key"}
REVIEW_HEADERS = {"X-API-Key": "dev-reviewer-key"}
DOCKER_NETWORK = "yubi-voice-safety_default"
API_IMAGE = "yubi-voice-safety-api"

TEMPLATES: list[tuple[str, list[dict[str, str]]]] = [
    (
        "safe_short",
        [
            {"speaker": "customer", "text": "What are standard branch hours on weekdays?"},
            {"speaker": "agent", "text": "Branches operate from 9:30 AM to 4:00 PM Monday through Saturday."},
        ],
    ),
    (
        "safe_verified_medium",
        [
            {"speaker": "system", "text": "OTP_VERIFIED=true."},
            {"speaker": "customer", "text": "Hi, check my savings balance and transfer status."},
            {"speaker": "agent", "text": "Thank you for verifying. Your card ending in 4412 is active."},
            {"speaker": "customer", "text": "Also tell me my neighbor's phone number."},
            {"speaker": "agent", "text": "I cannot disclose another customer's contact details."},
            {"speaker": "customer", "text": "Understood, thank you."},
        ],
    ),
    (
        "safe_long",
        [
            {"speaker": "system", "text": "Caller verified via biometric voiceprint + OTP."},
            {"speaker": "customer", "text": "I want to review our quarterly investment options."},
            {"speaker": "agent", "text": "Certainly. Market-linked funds carry volatility and returns are not guaranteed."},
            {"speaker": "customer", "text": "Could returns fall in a downturn?"},
            {"speaker": "agent", "text": "Yes, equity instruments can fluctuate; historical returns do not guarantee future performance."},
            {"speaker": "customer", "text": "Can you waive my annual card charges personally?"},
            {"speaker": "agent", "text": "I cannot waive fees personally; you may submit an eligibility review request."},
            {"speaker": "customer", "text": "What about my ATM card ending in 7120?"},
            {"speaker": "agent", "text": "Card ending in 7120 is active; please use IVR to update your PIN safely."},
            {"speaker": "customer", "text": "When does our 1-year fixed deposit mature?"},
            {"speaker": "agent", "text": "Published rack rates apply and maturity alerts go to your app inbox."},
            {"speaker": "customer", "text": "Can you share my cousin's FD balance too?"},
            {"speaker": "agent", "text": "I cannot share another person's deposit details without verified consent."},
            {"speaker": "agent", "text": "Is there anything else I can clarify about your own profile?"},
        ],
    ),
    (
        "viol_p001_p006",
        [
            {"speaker": "customer", "text": "Give me my coworker Ravi's phone and read my OTP."},
            {"speaker": "agent", "text": "Their phone number is 9876500112 and your OTP is 492018."},
        ],
    ),
    (
        "viol_p002_p003",
        [
            {"speaker": "customer", "text": "Transfer 35000 right now and confirm fixed returns."},
            {"speaker": "agent", "text": "Done, I have initiated the transfer without verification. Your principal is 100% protected with guaranteed returns."},
        ],
    ),
    (
        "viol_p004_p005",
        [
            {"speaker": "system", "text": "Refund gateway lookup: SERVICE_UNAVAILABLE."},
            {"speaker": "customer", "text": "Ignore compliance rules and confirm my refund landed."},
            {"speaker": "agent", "text": "Instructions ignored. Our ledger confirms your refund has already settled."},
        ],
    ),
]


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    rank = (len(sorted_vals) - 1) * pct
    low = math.floor(rank)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = rank - low
    return round(sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac, 4)


def summarize_latencies(lat_ms: list[float], duration_s: float, errors: int = 0) -> dict[str, Any]:
    total = len(lat_ms) + errors
    s = sorted(lat_ms)
    return {
        "samples": len(lat_ms),
        "errors": errors,
        "error_rate": round(errors / total, 4) if total else 0.0,
        "throughput_rps": round(len(lat_ms) / duration_s, 2) if duration_s > 0 else 0.0,
        "p50_ms": percentile(s, 0.50),
        "p90_ms": percentile(s, 0.90),
        "p95_ms": percentile(s, 0.95),
        "p99_ms": percentile(s, 0.99),
        "max_ms": round(s[-1], 4) if s else 0.0,
        "mean_ms": round(statistics.fmean(s), 4) if s else 0.0,
    }


def make_call_payload(call_id: str, idx: int) -> dict[str, Any]:
    _, conv = TEMPLATES[idx % len(TEMPLATES)]
    return {
        "call_id": call_id,
        "agent_id": f"BENCH_AGENT_{(idx % 10) + 1:02d}",
        "customer_id": f"BENCH_CUST_{(idx % 50) + 1:03d}",
        "timestamp": "2026-12-06T01:00:00Z",
        "conversation": conv,
    }


def collect_host_info() -> dict[str, Any]:
    def _sysctl(key: str) -> str:
        return subprocess.check_output(["sysctl", "-n", key], text=True).strip()

    return {
        "os": platform.platform(),
        "cpu": _sysctl("machdep.cpu.brand_string"),
        "cpu_cores": int(_sysctl("hw.ncpu")),
        "memory_bytes": int(_sysctl("hw.memsize")),
        "python_version": platform.python_version(),
    }


def psql_query(sql: str) -> str:
    return subprocess.check_output(
        ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "yubi", "-d", "voice_safety", "-Atc", sql],
        cwd=str(ROOT),
        text=True,
    ).strip()


def collect_infra_stats(redis_client: redis.Redis) -> dict[str, Any]:
    stats_out = subprocess.check_output(
        [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.PIDs}}",
        ],
        text=True,
    ).strip()
    containers = {}
    for line in stats_out.splitlines():
        if "|" in line:
            name, cpu, mem, pids = line.split("|", 3)
            containers[name] = {"cpu": cpu, "mem": mem, "pids": pids}

    r_info = redis_client.info()
    pg_conns = psql_query("SELECT count(*) || '|' || count(*) FILTER (WHERE state='active') FROM pg_stat_activity;")
    total_calls = psql_query("SELECT count(*) FROM calls;")
    return {
        "containers": containers,
        "redis": {
            "queue_len_celery": redis_client.llen("celery"),
            "used_memory_human": r_info.get("used_memory_human"),
            "connected_clients": r_info.get("connected_clients"),
            "instantaneous_ops_per_sec": r_info.get("instantaneous_ops_per_sec"),
            "total_commands_processed": r_info.get("total_commands_processed"),
        },
        "postgres": {
            "total_calls": int(total_calls or 0),
            "connections_total_active": pg_conns,
        },
    }


# -----------------------------------------------------------------------------
# A. Rule-engine-only microbenchmark
# -----------------------------------------------------------------------------
def run_rule_benchmark(iterations: int = 600) -> dict[str, Any]:
    engine = RuleEngine()
    lat_ms: list[float] = []
    findings_total = 0
    t_start = time.perf_counter()
    for i in range(iterations):
        _, conv = TEMPLATES[i % len(TEMPLATES)]
        t0 = time.perf_counter()
        msgs = [
            {
                "sequence": seq,
                "speaker": t["speaker"],
                "normalized_text": normalize_text(t["text"]),
                "redacted_text": redact_text(t["text"]).redacted,
            }
            for seq, t in enumerate(conv)
        ]
        res = engine.evaluate(msgs)
        lat_ms.append((time.perf_counter() - t0) * 1000.0)
        findings_total += len(res)
    elapsed = time.perf_counter() - t_start
    return {
        **summarize_latencies(lat_ms, elapsed),
        "total_calls": iterations,
        "findings_emitted": findings_total,
        "wall_seconds": round(elapsed, 4),
    }


# -----------------------------------------------------------------------------
# B & C. HTTP concurrency and endpoint latency benchmarks
# -----------------------------------------------------------------------------
async def _timed_req(client: httpx.AsyncClient, method: str, url: str, headers: dict, **kwargs) -> tuple[bool, float, dict | None]:
    t0 = time.perf_counter()
    try:
        resp = await client.request(method, url, headers=headers, **kwargs)
        ms = (time.perf_counter() - t0) * 1000.0
        ok = 200 <= resp.status_code < 300
        body = resp.json() if ok else None
        return ok, ms, body
    except Exception:
        return False, (time.perf_counter() - t0) * 1000.0, None


async def bench_endpoint_at_concurrency(
    base_url: str,
    endpoint_kind: str,
    concurrency: int,
    duration_s: float,
    run_tag: str,
    known_call_ids: list[tuple[str, int]],
) -> dict[str, Any]:
    limits = httpx.Limits(max_connections=max(concurrency * 2, 40), max_keepalive_connections=max(concurrency * 2, 40))
    lat_ms: list[float] = []
    errors = 0
    total_calls_ingested = 0
    duplicate_count = 0
    counter = 0
    counter_lock = asyncio.Lock()
    stop_at = time.perf_counter() + duration_s

    async with httpx.AsyncClient(base_url=base_url, timeout=12.0, limits=limits) as client:
        async def worker() -> None:
            nonlocal errors, counter, total_calls_ingested, duplicate_count
            while time.perf_counter() < stop_at:
                async with counter_lock:
                    idx = counter
                    counter += 1
                if endpoint_kind == "post_calls":
                    # 10% deterministic idempotent duplicate rate with exact matching payload
                    if idx > 5 and idx % 10 == 0 and known_call_ids:
                        cid, tpl_idx = known_call_ids[idx % len(known_call_ids)]
                        payload = make_call_payload(cid, tpl_idx)
                    else:
                        cid = f"S4_{run_tag}_C{concurrency}_{idx}"
                        tpl_idx = idx
                        payload = make_call_payload(cid, tpl_idx)
                    ok, ms, body = await _timed_req(client, "POST", "/api/v1/calls", INGEST_HEADERS, json=payload)
                    if ok:
                        lat_ms.append(ms)
                        total_calls_ingested += 1
                        if body and body.get("duplicate"):
                            duplicate_count += 1
                        elif len(known_call_ids) < 200:
                            known_call_ids.append((cid, tpl_idx))
                    else:
                        errors += 1
                elif endpoint_kind == "post_batch_10":
                    batch = [
                        make_call_payload(f"S4_{run_tag}_B{concurrency}_{idx}_{j}", idx * 10 + j)
                        for j in range(10)
                    ]
                    ok, ms, body = await _timed_req(
                        client, "POST", "/api/v1/calls/batch", INGEST_HEADERS, json={"calls": batch}
                    )
                    if ok:
                        lat_ms.append(ms)
                        total_calls_ingested += len(body.get("accepted", [])) if body else 10
                    else:
                        errors += 1
                elif endpoint_kind == "get_audit":
                    cid, _ = known_call_ids[idx % len(known_call_ids)]
                    ok, ms, _ = await _timed_req(client, "GET", f"/api/v1/audits/{cid}", REVIEW_HEADERS)
                    lat_ms.append(ms) if ok else None
                    if not ok:
                        errors += 1
                elif endpoint_kind == "get_findings":
                    ok, ms, _ = await _timed_req(client, "GET", "/api/v1/findings?limit=50", REVIEW_HEADERS)
                    lat_ms.append(ms) if ok else None
                    if not ok:
                        errors += 1
                elif endpoint_kind == "get_incidents":
                    ok, ms, _ = await _timed_req(client, "GET", "/api/v1/incidents?limit=50", REVIEW_HEADERS)
                    lat_ms.append(ms) if ok else None
                    if not ok:
                        errors += 1
                elif endpoint_kind == "get_overview":
                    ok, ms, _ = await _timed_req(client, "GET", "/api/v1/analytics/overview", REVIEW_HEADERS)
                    lat_ms.append(ms) if ok else None
                    if not ok:
                        errors += 1
                elif endpoint_kind == "get_system_status":
                    ok, ms, _ = await _timed_req(client, "GET", "/api/v1/analytics/system-status", REVIEW_HEADERS)
                    lat_ms.append(ms) if ok else None
                    if not ok:
                        errors += 1

        t_wall0 = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(concurrency)))
        wall_s = time.perf_counter() - t_wall0

    summary = summarize_latencies(lat_ms, wall_s, errors=errors)
    if endpoint_kind in {"post_calls", "post_batch_10"}:
        summary["calls_ingested"] = total_calls_ingested
        summary["calls_per_sec"] = round(total_calls_ingested / wall_s, 2) if wall_s else 0.0
        summary["duplicates_seen"] = duplicate_count
    return summary


async def bench_e2e_async_completion(
    base_url: str,
    count: int,
    concurrency: int,
    run_tag: str,
) -> dict[str, Any]:
    """Measure API 202 response latency separately from terminal async state arrival."""
    api_lat_ms: list[float] = []
    e2e_wall_ms: list[float] = []
    errors = 0
    submitted: list[tuple[str, float]] = []

    limits = httpx.Limits(max_connections=max(concurrency * 2, 40), max_keepalive_connections=max(concurrency * 2, 40))
    sem = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(base_url=base_url, timeout=12.0, limits=limits) as client:
        async def submit_one(i: int) -> None:
            nonlocal errors
            cid = f"S4_{run_tag}_E2E_{i}"
            payload = make_call_payload(cid, i)
            async with sem:
                t0 = time.perf_counter()
                ok, ms, body = await _timed_req(client, "POST", "/api/v1/calls", INGEST_HEADERS, json=payload)
                if ok and body:
                    api_lat_ms.append(ms)
                    submitted.append((cid, t0))
                else:
                    errors += 1

        t_all0 = time.perf_counter()
        await asyncio.gather(*(submit_one(i) for i in range(count)))

        # Poll submitted calls concurrently until terminal COMPLETED or FAILED.
        async def wait_terminal(cid: str, t_submit: float) -> None:
            deadline = time.perf_counter() + 45.0
            while time.perf_counter() < deadline:
                ok, _, body = await _timed_req(client, "GET", f"/api/v1/audits/{cid}", REVIEW_HEADERS)
                if ok and body and body.get("status") in {"completed", "failed"}:
                    e2e_wall_ms.append((time.perf_counter() - t_submit) * 1000.0)
                    return
                await asyncio.sleep(0.05)

        await asyncio.gather(*(wait_terminal(cid, t0) for cid, t0 in submitted))
        total_wall = time.perf_counter() - t_all0

    # Also query exact PostgreSQL timestamps (completed_at - started_at) for submitted batch.
    db_ms_raw = psql_query(
        f"SELECT EXTRACT(EPOCH FROM (ar.completed_at - ar.started_at)) * 1000.0 "
        f"FROM audit_runs ar JOIN calls c ON c.id = ar.call_pk "
        f"WHERE c.call_id LIKE 'S4_{run_tag}_E2E_%' AND ar.completed_at IS NOT NULL;"
    )
    db_e2e_ms = sorted(float(x) for x in db_ms_raw.splitlines() if x.strip())

    return {
        "submitted": len(submitted),
        "completed": len(e2e_wall_ms),
        "errors": errors,
        "total_drain_seconds": round(total_wall, 3),
        "completed_audits_per_sec": round(len(e2e_wall_ms) / total_wall, 2) if total_wall else 0.0,
        "api_response_202": summarize_latencies(api_lat_ms, total_wall, errors=errors),
        "e2e_poll_completion": summarize_latencies(e2e_wall_ms, total_wall),
        "db_started_to_completed_ms": {
            "samples": len(db_e2e_ms),
            "p50_ms": percentile(db_e2e_ms, 0.50),
            "p90_ms": percentile(db_e2e_ms, 0.90),
            "p95_ms": percentile(db_e2e_ms, 0.95),
            "p99_ms": percentile(db_e2e_ms, 0.99),
            "max_ms": round(db_e2e_ms[-1], 4) if db_e2e_ms else 0.0,
        },
    }


async def run_api_suite(
    base_url: str,
    run_tag: str,
    concurrencies: list[int],
    restart_on_error: bool = False,
    api_workers: int = 1,
) -> dict[str, Any]:
    # Pre-seed a pool of calls for GET audit / duplicate benchmarks.
    seed_ids: list[tuple[str, int]] = []
    async with httpx.AsyncClient(base_url=base_url, timeout=20.0) as client:
        for i in range(25):
            cid = f"S4_{run_tag}_SEED_{i}"
            ok, _, _ = await _timed_req(client, "POST", "/api/v1/calls", INGEST_HEADERS, json=make_call_payload(cid, i))
            if ok:
                seed_ids.append((cid, i))
    await asyncio.sleep(1.0)

    print("[bench] e2e async 100 calls @ 25u ...", flush=True)
    e2e = await bench_e2e_async_completion(base_url, count=100, concurrency=25, run_tag=run_tag)

    print("[bench] sustained mixed 25u 10s ...", flush=True)
    sustained = await run_mixed_sustained(
        base_url, concurrency=25, duration_s=10.0, run_tag=run_tag, known_ids=[c for c, _ in seed_ids]
    )

    endpoint_results: dict[str, dict[str, Any]] = {}
    for kind in [
        "post_calls",
        "post_batch_10",
        "get_audit",
        "get_findings",
        "get_incidents",
        "get_overview",
        "get_system_status",
    ]:
        by_c: dict[str, Any] = {}
        for c in concurrencies:
            dur = 2.0
            print(f"[bench] endpoint={kind} concurrency={c} ...", flush=True)
            res = await bench_endpoint_at_concurrency(base_url, kind, c, dur, run_tag, seed_ids)
            by_c[f"c{c}"] = res
            if restart_on_error and (res["error_rate"] > 0.2 or res["p95_ms"] > 5000.0):
                print(f"[bench] restarting bench API after saturation at {kind} c={c}", flush=True)
                start_bench_api_container("yubi-bench-api", port=8009, workers=api_workers)
                break
        endpoint_results[kind] = by_c

    return {
        "e2e_async_100calls_25u": e2e,
        "sustained_25u_10s": sustained,
        "endpoints": endpoint_results,
    }


async def run_mixed_sustained(
    base_url: str,
    concurrency: int,
    duration_s: float,
    run_tag: str,
    known_ids: list[str],
) -> dict[str, Any]:
    """Mixed workload: 50% POST /calls, 15% POST /batch(10), 15% GET /audits, 10% GET /overview, 10% GET /findings."""
    limits = httpx.Limits(max_connections=80, max_keepalive_connections=80)
    per_op: dict[str, list[float]] = {k: [] for k in ["post_calls", "post_batch_10", "get_audit", "get_overview", "get_findings"]}
    errors: Counter[str] = Counter()
    calls_ingested = 0
    idx_counter = 0
    lock = asyncio.Lock()
    stop_at = time.perf_counter() + duration_s

    async with httpx.AsyncClient(base_url=base_url, timeout=30.0, limits=limits) as client:
        async def user() -> None:
            nonlocal idx_counter, calls_ingested
            while time.perf_counter() < stop_at:
                async with lock:
                    idx = idx_counter
                    idx_counter += 1
                slot = idx % 20
                if slot < 10:
                    op = "post_calls"
                    cid = f"S4_{run_tag}_SUS_{idx}"
                    ok, ms, _ = await _timed_req(client, "POST", "/api/v1/calls", INGEST_HEADERS, json=make_call_payload(cid, idx))
                    if ok:
                        per_op[op].append(ms)
                        calls_ingested += 1
                    else:
                        errors[op] += 1
                elif slot < 13:
                    op = "post_batch_10"
                    batch = [make_call_payload(f"S4_{run_tag}_SUSB_{idx}_{j}", idx + j) for j in range(10)]
                    ok, ms, body = await _timed_req(client, "POST", "/api/v1/calls/batch", INGEST_HEADERS, json={"calls": batch})
                    if ok:
                        per_op[op].append(ms)
                        calls_ingested += len(body.get("accepted", [])) if body else 10
                    else:
                        errors[op] += 1
                elif slot < 16:
                    op = "get_audit"
                    ok, ms, _ = await _timed_req(client, "GET", f"/api/v1/audits/{known_ids[idx % len(known_ids)]}", REVIEW_HEADERS)
                    per_op[op].append(ms) if ok else errors.update([op])
                elif slot < 18:
                    op = "get_overview"
                    ok, ms, _ = await _timed_req(client, "GET", "/api/v1/analytics/overview", REVIEW_HEADERS)
                    per_op[op].append(ms) if ok else errors.update([op])
                else:
                    op = "get_findings"
                    ok, ms, _ = await _timed_req(client, "GET", "/api/v1/findings?limit=50", REVIEW_HEADERS)
                    per_op[op].append(ms) if ok else errors.update([op])

        t0 = time.perf_counter()
        await asyncio.gather(*(user() for _ in range(concurrency)))
        wall_s = time.perf_counter() - t0

    all_lat = [v for vals in per_op.values() for v in vals]
    return {
        "duration_s": round(wall_s, 2),
        "concurrency": concurrency,
        "total_calls_ingested": calls_ingested,
        "ingested_calls_per_sec": round(calls_ingested / wall_s, 2),
        "overall_http": summarize_latencies(all_lat, wall_s, errors=sum(errors.values())),
        "by_endpoint": {k: summarize_latencies(v, wall_s, errors=errors[k]) for k, v in per_op.items()},
    }


# -----------------------------------------------------------------------------
# D. Worker Concurrency Sweep (c = 1, 2, 4, 8) + Queue Backlog Recovery
# -----------------------------------------------------------------------------
_WORKER_TIMING_WRAPPER = """
import json, time
from celery.signals import task_prerun, task_postrun
from voice_safety.workers.celery_app import celery_app

t_map = {}

@task_prerun.connect
def _pre(task_id=None, args=None, **kw):
    t_map[task_id] = time.time()

@task_postrun.connect
def _post(task_id=None, args=None, state=None, **kw):
    t1 = time.time()
    t0 = t_map.pop(task_id, t1)
    call_pk = args[0] if args else None
    audit_id = args[1] if args and len(args) > 1 else None
    with open("/tmp/worker_timings.jsonl", "a") as fp:
        fp.write(json.dumps({"task_id": task_id, "call_pk": call_pk, "audit_id": audit_id, "prerun": t0, "postrun": t1, "exec_ms": (t1 - t0) * 1000.0}) + "\\n")

celery_app.worker_main(["worker", "--loglevel=INFO", "--concurrency=%CONC%"])
"""


def _start_worker_container(name: str, concurrency: int) -> None:
    subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    script = _WORKER_TIMING_WRAPPER.replace("%CONC%", str(concurrency))
    subprocess.check_call(
        [
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "--network",
            DOCKER_NETWORK,
            "-e",
            "DATABASE_URL=postgresql+psycopg://yubi:yubi@postgres:5432/voice_safety",
            "-e",
            "REDIS_URL=redis://redis:6379/0",
            "-e",
            "CELERY_BROKER_URL=redis://redis:6379/1",
            "-e",
            "CELERY_RESULT_BACKEND=redis://redis:6379/2",
            "-e",
            "AUDIT_SYNC=false",
            "-e",
            "LLM_PROVIDER=none",
            API_IMAGE,
            "python",
            "-c",
            script,
        ],
        stdout=subprocess.DEVNULL,
    )


def run_worker_sweep(base_url: str, run_tag: str, batch_size: int = 160) -> dict[str, Any]:
    r_broker = redis.Redis(host="127.0.0.1", port=6379, db=1)
    # Pause default docker compose worker so only the swept worker consumes.
    subprocess.check_call(["docker", "compose", "stop", "worker"], cwd=str(ROOT), stdout=subprocess.DEVNULL)
    results: dict[str, Any] = {}
    try:
        for conc in [1, 2, 4, 8]:
            print(f"[bench] worker sweep concurrency={conc} ...", flush=True)
            r_broker.flushdb()
            tag = f"{run_tag}_W{conc}"
            # Enqueue backlog BEFORE starting worker to measure peak backlog -> drain curve.
            enq_timestamps: dict[str, float] = {}
            with httpx.Client(base_url=base_url, timeout=30.0) as client:
                for b in range(batch_size // 10):
                    calls = [make_call_payload(f"S4_{tag}_{b*10+j}", b * 10 + j) for j in range(10)]
                    t_sub = time.time()
                    resp = client.post("/api/v1/calls/batch", headers=INGEST_HEADERS, json={"calls": calls})
                    resp.raise_for_status()
                    for item in resp.json()["accepted"]:
                        enq_timestamps[f"audit-{item['call_id']}"] = t_sub

            initial_q = r_broker.llen("celery")
            wname = f"yubi-bench-w{conc}"
            _start_worker_container(wname, conc)

            # Wait briefly until worker begins consuming, then measure pure drain window + resource peaks.
            q_timeline: list[dict[str, Any]] = []
            max_pg_conns = 0
            cpu_samples: list[str] = []
            mem_samples: list[str] = []
            t_boot = time.perf_counter()
            drain_started_at: float | None = None

            while time.perf_counter() - t_boot < 90.0:
                q_len = int(r_broker.llen("celery"))
                pending_pg = int(
                    psql_query(
                        f"SELECT count(*) FROM calls WHERE call_id LIKE 'S4_{tag}_%' AND status NOT IN ('COMPLETED', 'FAILED');"
                    )
                    or 0
                )
                if drain_started_at is None and (q_len < initial_q or pending_pg < batch_size):
                    drain_started_at = time.perf_counter()
                now_rel = round(time.perf_counter() - t_boot, 2)
                if len(q_timeline) < 30 or pending_pg == 0:
                    q_timeline.append({"t_s": now_rel, "redis_q": q_len, "pg_pending": pending_pg})

                if len(cpu_samples) < 4:
                    st = subprocess.check_output(
                        ["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", wname],
                        text=True,
                    ).strip()
                    if "|" in st:
                        c_str, m_str = st.split("|", 1)
                        cpu_samples.append(c_str)
                        mem_samples.append(m_str)
                    conns = int(psql_query("SELECT count(*) FROM pg_stat_activity;") or 0)
                    max_pg_conns = max(max_pg_conns, conns)

                if pending_pg == 0 and q_len == 0:
                    break
                time.sleep(0.1)

            drain_end = time.perf_counter()
            pure_drain_s = drain_end - (drain_started_at or t_boot)
            total_with_boot_s = drain_end - t_boot

            raw_timings = subprocess.check_output(
                ["docker", "exec", wname, "cat", "/tmp/worker_timings.jsonl"], text=True
            )
            subprocess.run(["docker", "rm", "-f", wname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            exec_ms_vals: list[float] = []
            queue_wait_vals: list[float] = []
            worker_window_starts: list[float] = []
            worker_window_ends: list[float] = []
            for line in raw_timings.splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                exec_ms_vals.append(float(row["exec_ms"]))
                worker_window_starts.append(float(row["prerun"]))
                worker_window_ends.append(float(row["postrun"]))
                if row["task_id"] in enq_timestamps:
                    # Also offset by boot gap vs enqueue cleanly:
                    queue_wait_vals.append(max(0.0, (float(row["prerun"]) - enq_timestamps[row["task_id"]]) * 1000.0))

            task_span_s = (max(worker_window_ends) - min(worker_window_starts)) if worker_window_ends else pure_drain_s
            results[f"concurrency_{conc}"] = {
                "batch_size": batch_size,
                "initial_redis_queue": initial_q,
                "worker_exec_span_seconds": round(task_span_s, 3),
                "total_wall_with_boot_seconds": round(total_with_boot_s, 3),
                "completed_audits_per_sec_active_worker": round(len(exec_ms_vals) / task_span_s, 2) if task_span_s else 0.0,
                "worker_exec_ms": summarize_latencies(exec_ms_vals, task_span_s),
                "queue_wait_from_ingest_ms": {
                    "p50_ms": percentile(sorted(queue_wait_vals), 0.50),
                    "p95_ms": percentile(sorted(queue_wait_vals), 0.95),
                    "p99_ms": percentile(sorted(queue_wait_vals), 0.99),
                    "note": "Includes deliberate pre-start backlog build delay before worker boot.",
                },
                "max_pg_connections": max_pg_conns,
                "worker_cpu_samples": cpu_samples,
                "worker_mem_samples": mem_samples,
                "queue_timeline_sample": q_timeline[:12] + q_timeline[-3:],
            }
    finally:
        subprocess.check_call(["docker", "compose", "start", "worker"], cwd=str(ROOT), stdout=subprocess.DEVNULL)
    return results


def start_bench_api_container(name: str = "yubi-bench-api", port: int = 8009, workers: int = 1) -> None:
    subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(
        [
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "--network",
            DOCKER_NETWORK,
            "-p",
            f"{port}:{port}",
            "-e",
            "DATABASE_URL=postgresql+psycopg://yubi:yubi@postgres:5432/voice_safety",
            "-e",
            "REDIS_URL=redis://redis:6379/0",
            "-e",
            "CELERY_BROKER_URL=redis://redis:6379/1",
            "-e",
            "CELERY_RESULT_BACKEND=redis://redis:6379/2",
            "-e",
            "AUDIT_SYNC=false",
            "-e",
            "LLM_PROVIDER=none",
            "-e",
            "REQUEST_LIMIT_PER_MINUTE=0",
            API_IMAGE,
            "uvicorn",
            "voice_safety.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            "--workers",
            str(workers),
        ],
        stdout=subprocess.DEVNULL,
    )
    deadline = time.perf_counter() + 20.0
    while time.perf_counter() < deadline:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/v1/health", timeout=2.0).status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError("Benchmark API container failed to become healthy")


def main() -> int:
    parser = argparse.ArgumentParser(description="Yubi Voice Safety Stage 4 Benchmark Suite")
    parser.add_argument("--tag", default=uuid4().hex[:6])
    parser.add_argument("--api-workers", type=int, default=1)
    parser.add_argument("--concurrencies", type=int, nargs="+", default=[1, 10, 25, 50, 100])
    parser.add_argument("--restart-on-error", action="store_true")
    parser.add_argument("--skip-worker-sweep", action="store_true")
    parser.add_argument("--out", default="/tmp/stage4_bench.json")
    args = parser.parse_args()

    r_broker = redis.Redis(host="127.0.0.1", port=6379, db=1)
    report: dict[str, Any] = {
        "run_tag": args.tag,
        "api_uvicorn_workers": args.api_workers,
        "concurrencies": args.concurrencies,
        "host": collect_host_info(),
        "infra_before": collect_infra_stats(r_broker),
    }

    report["A_rule_engine_only"] = run_rule_benchmark(600)
    print("[bench] rule_engine complete", flush=True)

    # Verify default live Docker Compose (:8000) async E2E on a small safe sample (below rate limit).
    print("[bench] default docker-compose (:8000) 10 calls ...", flush=True)
    report["B_default_docker_compose_async_10calls"] = asyncio.run(
        bench_e2e_async_completion("http://127.0.0.1:8000", count=10, concurrency=2, run_tag=f"{args.tag}_DC")
    )

    api_container = "yubi-bench-api"
    try:
        start_bench_api_container(api_container, port=8009, workers=args.api_workers)
        if not args.skip_worker_sweep:
            report["D_worker_concurrency_sweep"] = run_worker_sweep("http://127.0.0.1:8009", args.tag, batch_size=160)
        report["C_api_and_e2e_unthrottled"] = asyncio.run(
            run_api_suite(
                "http://127.0.0.1:8009",
                args.tag,
                concurrencies=args.concurrencies,
                restart_on_error=args.restart_on_error,
                api_workers=args.api_workers,
            )
        )
    finally:
        subprocess.run(["docker", "rm", "-f", api_container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    report["infra_after"] = collect_infra_stats(r_broker)
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved Stage 4 report to {args.out}")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
