"""Password Security Analyzer & Cracker.

CPU-bound FastAPI service designed to demonstrate horizontal pod
autoscaling on Kubernetes. Three endpoints with increasing CPU cost:
strength analysis (cheap), bcrypt benchmark (heavy), dictionary
attack (medium-heavy).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import secrets
import statistics
import string
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import bcrypt
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- #
# Logging — JSON lines on stdout so Kubernetes log collectors parse it cleanly.
# --------------------------------------------------------------------------- #

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        for key, value in record.__dict__.items():
            if key in ("event", "endpoint", "duration_ms", "status"):
                payload[key] = value
        return json.dumps(payload, ensure_ascii=False)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=LOG_LEVEL, handlers=[handler], force=True)
log = logging.getLogger("pwsec")

# --------------------------------------------------------------------------- #
# Paths and global state.
# --------------------------------------------------------------------------- #

BASE_DIR = Path(__file__).parent
DICT_PATH = BASE_DIR / "dictionary" / "rockyou-10k.txt"

# Dictionary loaded once at startup (see lifespan).
DICTIONARY: list[str] = []

# Thread-safe in-memory metrics.
_metrics_lock = threading.Lock()
_metrics: dict[str, dict[str, float]] = {
    "analyze": {"count": 0, "total_ms": 0.0},
    "benchmark": {"count": 0, "total_ms": 0.0},
    "crack": {"count": 0, "total_ms": 0.0},
}


def record_metric(endpoint: str, duration_ms: float) -> None:
    with _metrics_lock:
        m = _metrics[endpoint]
        m["count"] += 1
        m["total_ms"] += duration_ms


# --------------------------------------------------------------------------- #
# Lifespan: load dictionary into memory at startup.
# --------------------------------------------------------------------------- #


@asynccontextmanager
async def lifespan(app: FastAPI):
    global DICTIONARY
    if DICT_PATH.exists():
        with DICT_PATH.open("r", encoding="utf-8", errors="ignore") as fh:
            DICTIONARY = [line.strip() for line in fh if line.strip()]
        log.info(
            "dictionary loaded",
            extra={"event": "startup", "endpoint": "dictionary"},
        )
        log.info(f"dictionary size: {len(DICTIONARY)} entries")
    else:
        log.warning(f"dictionary file not found at {DICT_PATH}")
        DICTIONARY = []
    yield
    log.info("shutdown")


app = FastAPI(
    title="Password Security Analyzer & Cracker",
    description="CPU-bound demo workload for Kubernetes HPA experiments.",
    version="1.0.0",
    lifespan=lifespan,
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# --------------------------------------------------------------------------- #
# Pydantic request models.
# --------------------------------------------------------------------------- #


class AnalyzeRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class BenchmarkRequest(BaseModel):
    cost: int = Field(default=12, ge=10, le=14)
    iterations: int = Field(default=10, ge=1, le=50)


class CrackRequest(BaseModel):
    password: str = Field(min_length=1, max_length=32)


# --------------------------------------------------------------------------- #
# Password strength analysis.
# --------------------------------------------------------------------------- #

# Reference crack speeds (hashes/sec) on a single modern GPU (RTX 4090).
# Source: public hashcat benchmarks, rounded. Used only for educational
# time-to-crack estimates.
CRACK_SPEED = {
    "md5": 164_000_000_000,        # 164 GH/s
    "sha256": 22_000_000_000,      #  22 GH/s
    "bcrypt_10": 24_000,           #  24 KH/s
    "bcrypt_14": 1_500,            # 1.5 KH/s
}


def estimate_charset_size(password: str) -> int:
    size = 0
    if any(c.islower() for c in password):
        size += 26
    if any(c.isupper() for c in password):
        size += 26
    if any(c.isdigit() for c in password):
        size += 10
    if any(c in string.punctuation for c in password):
        size += len(string.punctuation)
    if any(c == " " for c in password):
        size += 1
    return max(size, 1)


def shannon_entropy_bits(password: str) -> float:
    """Entropy based on charset size and length (log2(charset^len))."""
    charset = estimate_charset_size(password)
    return len(password) * math.log2(charset)


def strength_label(bits: float) -> str:
    if bits < 28:
        return "weak"
    if bits < 50:
        return "medium"
    if bits < 80:
        return "strong"
    return "excellent"


def format_duration(seconds: float) -> str:
    """Human-readable duration for very large or very small numbers."""
    if seconds < 1e-6:
        return "instant"
    if seconds < 1:
        return f"{seconds * 1000:.2f} ms"
    if seconds < 60:
        return f"{seconds:.2f} s"
    if seconds < 3600:
        return f"{seconds / 60:.1f} min"
    if seconds < 86400:
        return f"{seconds / 3600:.1f} h"
    if seconds < 86400 * 365:
        return f"{seconds / 86400:.1f} days"
    years = seconds / (86400 * 365)
    if years > 1e9:
        return f"{years:.2e} years"
    return f"{years:,.1f} years"


def crack_time_estimates(bits: float) -> dict[str, str]:
    """Average crack time = half the keyspace divided by hashes/sec."""
    keyspace = 2**bits
    avg_attempts = keyspace / 2
    return {
        algo: format_duration(avg_attempts / speed)
        for algo, speed in CRACK_SPEED.items()
    }


# --------------------------------------------------------------------------- #
# Bcrypt benchmark.
# --------------------------------------------------------------------------- #


def _bcrypt_benchmark_sync(cost: int, iterations: int) -> dict[str, Any]:
    """Run iterations of bcrypt.hashpw, return timing stats.

    Runs in a thread (via run_in_executor) so the event loop stays free
    and the /health endpoint remains responsive under load.
    """
    timings: list[float] = []
    payload = b"benchmark-password-2026"
    for _ in range(iterations):
        salt = bcrypt.gensalt(rounds=cost)
        t0 = time.perf_counter()
        bcrypt.hashpw(payload, salt)
        timings.append(time.perf_counter() - t0)

    total = sum(timings)
    return {
        "cost": cost,
        "iterations": iterations,
        "total_seconds": round(total, 4),
        "avg_ms_per_hash": round(statistics.mean(timings) * 1000, 2),
        "median_ms_per_hash": round(statistics.median(timings) * 1000, 2),
        "min_ms_per_hash": round(min(timings) * 1000, 2),
        "max_ms_per_hash": round(max(timings) * 1000, 2),
        "hashes_per_second": round(iterations / total, 2) if total > 0 else 0,
    }


# --------------------------------------------------------------------------- #
# Dictionary attack.
# --------------------------------------------------------------------------- #


def _crack_sync(password: str) -> dict[str, Any]:
    """Hash target with SHA-256, then iterate the dictionary looking for
    a match. SHA-256 is fast — realistic for dictionary attacks on
    leaked password databases that used unsalted fast hashes.
    """
    target = hashlib.sha256(password.encode("utf-8")).hexdigest()
    t0 = time.perf_counter()
    attempts = 0
    found = None
    for candidate in DICTIONARY:
        attempts += 1
        if hashlib.sha256(candidate.encode("utf-8")).hexdigest() == target:
            found = candidate
            break
    elapsed = time.perf_counter() - t0
    return {
        "password_hash": target,
        "algorithm": "sha256",
        "dictionary_size": len(DICTIONARY),
        "found": found is not None,
        "match": found,
        "attempts": attempts,
        "elapsed_seconds": round(elapsed, 4),
        "elapsed_ms": round(elapsed * 1000, 2),
    }


# --------------------------------------------------------------------------- #
# Routes.
# --------------------------------------------------------------------------- #


@app.get("/", include_in_schema=False)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/health")
async def health():
    """Lightweight readiness/liveness probe.

    Returns immediately without doing any CPU work — important so that
    Kubernetes can still tell the pod is alive while it is busy serving
    a /api/benchmark request.
    """
    return {"status": "ok", "dictionary_loaded": len(DICTIONARY) > 0}


@app.post("/api/analyze")
async def analyze(req: AnalyzeRequest):
    t0 = time.perf_counter()
    bits = shannon_entropy_bits(req.password)
    result = {
        "length": len(req.password),
        "charset_size": estimate_charset_size(req.password),
        "entropy_bits": round(bits, 2),
        "strength": strength_label(bits),
        "crack_time_estimates": crack_time_estimates(bits),
    }
    dur = (time.perf_counter() - t0) * 1000
    record_metric("analyze", dur)
    log.info(
        "analyze",
        extra={"event": "request", "endpoint": "analyze", "duration_ms": round(dur, 2)},
    )
    return result


@app.post("/api/benchmark")
async def benchmark(req: BenchmarkRequest):
    t0 = time.perf_counter()
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None, _bcrypt_benchmark_sync, req.cost, req.iterations
    )
    dur = (time.perf_counter() - t0) * 1000
    record_metric("benchmark", dur)
    log.info(
        "benchmark",
        extra={"event": "request", "endpoint": "benchmark", "duration_ms": round(dur, 2)},
    )
    return result


@app.post("/api/crack")
async def crack(req: CrackRequest):
    if not DICTIONARY:
        raise HTTPException(status_code=503, detail="dictionary not loaded")
    t0 = time.perf_counter()
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, _crack_sync, req.password)
    dur = (time.perf_counter() - t0) * 1000
    record_metric("crack", dur)
    log.info(
        "crack",
        extra={"event": "request", "endpoint": "crack", "duration_ms": round(dur, 2)},
    )
    return result


@app.get("/metrics")
async def metrics():
    with _metrics_lock:
        out: dict[str, Any] = {}
        for name, m in _metrics.items():
            count = m["count"]
            out[name] = {
                "count": int(count),
                "avg_ms": round(m["total_ms"] / count, 2) if count else 0,
                "total_ms": round(m["total_ms"], 2),
            }
        out["dictionary_size"] = len(DICTIONARY)
        out["hostname"] = os.uname().nodename if hasattr(os, "uname") else os.getenv("HOSTNAME", "unknown")
    return out


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("unhandled exception", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "internal error"})
