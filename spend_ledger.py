#!/usr/bin/env python3
"""Monthly spending ledger for hosted speech-to-text services.

The ledger lives under CONFIG_DIR (default /config/asr-spend.json) and is a tiny JSON list
of per-request reservations. Every request reserves its estimated cost before it is sent,
under a cross-process file lock plus an in-process thread lock, so concurrent loops and a
restart cannot both spend past the same monthly cap. A successful result replaces its
reservation with the provider's reported ``cost_usd`` when one was returned; a failed or
unknown-cost request keeps the estimate, because a request that failed after upload may
still be billed. The setup test clip goes through the same reservation path.

The limit is ``ASR_MONTHLY_LIMIT_USD``, editable in Settings (default $5.00; 0 turns it
off). A provider that reports no estimate, or a zero estimate, cannot be used while the
limit is on, because the limit cannot be enforced for it and a zero reservation would
never grow; the refusal names the setting and tells the user to turn it off.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import math
import os
import tempfile
import threading
import time
import uuid

DEFAULT_MONTHLY_LIMIT_USD = 5.0
MONTHLY_LIMIT_ENV = "ASR_MONTHLY_LIMIT_USD"
LEDGER_FILENAME = "asr-spend.json"
LEDGER_VERSION = 1
_THREAD_LOCK = threading.Lock()


class SpendLimitError(Exception):
    """The request must not be sent under the monthly spending limit policy."""


def _now() -> float:
    """Epoch seconds; tests patch this to move across months."""
    return time.time()


def ledger_path() -> str:
    """This deployment's monthly spending ledger path."""
    config_dir = (os.environ.get("CONFIG_DIR", "/config") or "/config").strip() or "/config"
    return os.path.join(config_dir, LEDGER_FILENAME)


def monthly_limit_usd() -> float:
    """The configured monthly limit in USD; 0 or less turns enforcement off."""
    raw = os.environ.get(MONTHLY_LIMIT_ENV, "").strip()
    if not raw:
        return DEFAULT_MONTHLY_LIMIT_USD
    try:
        value = float(raw)
    except ValueError:
        raise SpendLimitError(f"{MONTHLY_LIMIT_ENV} must be a non-negative number of US dollars (got {raw!r})") from None
    if not math.isfinite(value) or value < 0:
        raise SpendLimitError(f"{MONTHLY_LIMIT_ENV} must be a non-negative number of US dollars (got {raw!r})")
    return value


def current_month(timestamp: float | None = None) -> str:
    """The UTC calendar month key (YYYY-MM) for a timestamp."""
    moment = _now() if timestamp is None else timestamp
    return time.strftime("%Y-%m", time.gmtime(moment))


def _read_ledger(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return {"version": LEDGER_VERSION, "entries": []}
    except (OSError, ValueError) as exc:
        raise SpendLimitError(
            f"the ASR spending ledger at {path!r} is unreadable ({type(exc).__name__}); refusing to guess spending"
        ) from None
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
        raise SpendLimitError(f"the ASR spending ledger at {path!r} has an invalid shape; refusing to guess spending")
    return doc


def _write_ledger(path: str, ledger: dict) -> None:
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=parent, prefix=os.path.basename(path) + ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ledger, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError as exc:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise SpendLimitError(f"could not write the ASR spending ledger at {path!r} ({type(exc).__name__})") from None


@contextlib.contextmanager
def _locked(path: str):
    """Serialise ledger read-modify-write across threads and processes (sidecar flock)."""
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    with _THREAD_LOCK:
        fd = os.open(path + ".lock", os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _amount(entry: dict) -> float:
    value = entry.get("amount_usd")
    if isinstance(value, bool):
        raise SpendLimitError("the ASR spending ledger has an invalid amount")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise SpendLimitError("the ASR spending ledger has an invalid amount") from None
    if not math.isfinite(number) or number < 0:
        raise SpendLimitError("the ASR spending ledger has an invalid amount")
    return number


def _spent_for(ledger: dict, month: str) -> float:
    total = 0.0
    for entry in ledger.get("entries", []):
        if isinstance(entry, dict) and entry.get("month") == month:
            total += _amount(entry)
    return total


def monthly_spend_usd(now: float | None = None, path: str | None = None) -> float:
    """Estimated actual spend recorded for the current UTC month."""
    target = ledger_path() if path is None else path
    ledger = _read_ledger(target)
    return _spent_for(ledger, current_month(now))


def _cost(value) -> float | None:
    """A finite, non-negative int/float cost estimate; strings, bools and NaN are not costs."""
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) and number >= 0 else None


def _reported_cost(value) -> float | None:
    """A provider's reported per-request cost, or None when unknown.

    Providers report ``cost_usd=None`` when the actual cost is unknown. A zero or
    non-numeric value is treated the same way (never zeroing out the reservation) so a
    placeholder cannot make the month look unspent."""
    number = _cost(value)
    return number if number is not None and number > 0 else None


def _no_known_price_error(provider_name: str, limit: float) -> SpendLimitError:
    return SpendLimitError(
        f"ASR provider {provider_name!r} has no known price, so the monthly spending limit "
        f"of ${limit:.2f} ({MONTHLY_LIMIT_ENV}) cannot enforce it; the limit cannot be enforced "
        f"for a service with no known price; set {MONTHLY_LIMIT_ENV}=0 to turn the limit off before using it"
    )


def reserve(provider_name: str, estimate_usd, now: float | None = None, path: str | None = None) -> str | None:
    """Reserve one request's estimated cost or refuse it; returns the ledger entry id.

    Raises :class:`SpendLimitError` when the request would take the month's estimated
    spend over the limit, when the estimate is invalid, or when the limit is on and the
    provider has no known price. A zero estimate is treated as no known price while the
    limit is on, so it never writes a $0 reservation that would let spend grow unchecked;
    with the limit off, an unknown or zero estimate returns None without writing a ledger
    entry. A successful reservation is durable before returning, so another loop or a
    restarted process sees it before this request is sent.
    """
    limit = monthly_limit_usd()
    target = ledger_path() if path is None else path
    moment = _now() if now is None else now
    if estimate_usd is None:
        estimate = None
    else:
        estimate = _cost(estimate_usd)
        if estimate is None:
            raise SpendLimitError(f"ASR provider {provider_name!r} returned an invalid cost estimate {estimate_usd!r}")
    if estimate is None or estimate == 0:
        if limit <= 0:
            return None
        raise _no_known_price_error(provider_name, limit)
    month = current_month(moment)
    with _locked(target):
        ledger = _read_ledger(target)
        spent = _spent_for(ledger, month)
        if limit > 0 and spent + estimate > limit + 1e-9:
            raise SpendLimitError(
                f"monthly ASR spending limit ${limit:.2f} would be exceeded: ${spent:.2f} spent this month "
                f"+ ${estimate:.2f} estimated for {provider_name!r} = ${spent + estimate:.2f}; "
                f"request refused ({MONTHLY_LIMIT_ENV}=0 turns the limit off)"
            )
        entry = {
            "id": uuid.uuid4().hex,
            "at": float(moment),
            "month": month,
            "provider": str(provider_name),
            "estimated_usd": estimate,
            "amount_usd": estimate,
            "status": "reserved",
        }
        ledger.setdefault("entries", []).append(entry)
        ledger["version"] = LEDGER_VERSION
        _write_ledger(target, ledger)
        return entry["id"]


def settle(reservation_id: str | None, cost_usd=None, failed: bool = False, path: str | None = None) -> None:
    """Record the outcome of a reserved request.

    On failure keep the estimate when no billed cost is known (a failed request that may
    be billed still counts), and raise the recorded amount to the provider's reported
    ``cost_usd`` when that is larger than the estimate. On success replace it with the
    provider's reported ``cost_usd`` only when that is a positive finite int/float;
    providers must return ``None`` (not ``0.0``) when the actual cost is unknown, and
    zero, non-numeric and invalid values keep the estimate so a reservation is never
    erased or under-counted.
    """
    if not reservation_id:
        return
    target = ledger_path() if path is None else path
    actual = _reported_cost(cost_usd)
    with _locked(target):
        ledger = _read_ledger(target)
        for entry in ledger.get("entries", []):
            if not isinstance(entry, dict) or entry.get("id") != reservation_id:
                continue
            if failed:
                entry["status"] = "failed"
                if actual is not None and actual > _amount(entry):
                    entry["amount_usd"] = actual
            elif actual is None:
                entry["status"] = "charged"
            else:
                entry["amount_usd"] = actual
                entry["status"] = "charged"
            break
        _write_ledger(target, ledger)


def estimate_sweep(estimates: list, limit_usd: float | None = None, spent_usd: float | None = None) -> dict:
    """Describe a sweep's estimated cost and how many episodes fit under the monthly limit."""
    limit = monthly_limit_usd() if limit_usd is None else float(limit_usd)
    spent = monthly_spend_usd() if spent_usd is None else float(spent_usd)
    clean = [None if estimate is None else _cost(estimate) for estimate in estimates]
    known = bool(clean) and all(estimate is not None for estimate in clean)
    total = sum(clean) if known else None
    if limit <= 0:
        fits = len(clean)
    elif not known:
        fits = 0
    else:
        remaining = max(0.0, limit - spent)
        running = 0.0
        fits = 0
        for estimate in clean:
            if running + estimate <= remaining + 1e-9:
                running += estimate
                fits += 1
            else:
                break
    return {
        "episodes": len(clean),
        "estimated_cost_usd": total,
        "known_price": known,
        "limit_usd": limit,
        "limit_enabled": limit > 0,
        "spent_usd": spent,
        "fits": fits,
    }
