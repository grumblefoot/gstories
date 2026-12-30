"""Strict status.json v1 validator and freshness checker for gs-watch (SPEC.md v0.11 W-R5, W-R8).

Pure Python 3 standard library. Never returns raw exception text or offending remote tokens
(E-D4): all failures return fixed error codes and fixed internal reason tags only.
"""

from __future__ import annotations

import datetime
import json
import re
from typing import Any

STATUS_MAX_BYTES = 16384
MAX_NRESTARTS = 4294967295
MAX_COUNTER = (1 << 63) - 1
MAX_UPTIME_S = 10_000_000_000
MAX_MIB = 1_000_000_000
MAX_PACKAGES = 100_000
MIN_TEMP_C = -100
MAX_TEMP_C = 500
MAX_POWER_W = 2000
MAX_CLK_MHZ = 20000
MAX_OFFSET_MS = 86_400_000
FRESHNESS_MAX_AGE_S = 900
FRESHNESS_MAX_FUTURE_S = 60

UTC_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z"
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}\Z")
SLOT_RE = re.compile(r"^[0-9a-f]{2}\Z")
SUB_STATE_RE = re.compile(r"^[a-z0-9_-]{1,24}\Z")

TOP_LEVEL_KEYS = frozenset(
    {
        "schema_version",
        "generated_at",
        "boot_id",
        "uptime_s",
        "units",
        "gpus",
        "cpu",
        "resources",
        "drops",
        "kernel_errors",
        "time_sync",
        "tailscale",
        "update",
        "front_closed",
        "heat_guard",
        "hashes",
    }
)

EXPECTED_UNIT_KEYS = frozenset(
    {
        "egress-rules",
        "gpu-tune",
        "llm-chat",
        "llm-embed",
        "spm-postgres",
        "spm-engine",
        "spm-proxy",
        "sillytavern",
        "stfront",
        "tailscaled",
        "chronyd",
        "gs-heat-guard",
        "gsmon-status.timer",
        "gsmon-hash.timer",
        "gatehouse-home",
        "gatehouse-front",
        "gatehouse-watcher",
    }
)

VALID_ACTIVE_STATES = frozenset(
    {
        "active",
        "reloading",
        "inactive",
        "failed",
        "activating",
        "deactivating",
        "maintenance",
        "not-found",
    }
)

UNIT_ENTRY_KEYS = frozenset({"active", "sub", "restarts"})

GPU_ENTRY_KEYS = frozenset(
    {
        "slot",
        "edge_c",
        "junction_c",
        "mem_c",
        "power_w",
        "sclk_mhz",
        "mclk_mhz",
        "sensors_ok",
    }
)

CPU_KEYS = frozenset({"temp_c", "sensors_ok"})

RESOURCE_KEYS = frozenset(
    {
        "root_used_pct",
        "root_avail_mib",
        "models_used_pct",
        "mem_used_pct",
        "mem_avail_mib",
        "journal_mib",
    }
)

DROPS_KEYS = frozenset(
    {
        "egress_rules_active",
        "egress_last_bad_at",
        "split_enabled",
        "per_account",
        "drop_service",
        "drop_other",
        "kernel_ts_rs",
        "kernel_mcast",
        "forward",
    }
)

PER_ACCOUNT_KEYS = frozenset(
    {
        "stfront",
        "st",
        "spm",
        "llm",
        "gsmon",
        "gsstew",
        "gh_home",
        "gh_front",
        "gh_watcher",
    }
)

DEST_CLASS_KEYS = frozenset({"loopback", "tailnet", "lan_private", "public"})

KERNEL_ERROR_KEYS = frozenset({"mce", "aer", "gpu_ring_timeout", "gpu_reset"})

TIME_SYNC_KEYS = frozenset({"synced", "offset_ms"})

TAILSCALE_KEYS = frozenset({"online", "key_expiry_disabled"})

UPDATE_KEYS = frozenset(
    {
        "unreviewed",
        "active_run_started_at",
        "installing_since",
        "run_started_at",
        "run_finished_at",
        "installed_at",
        "last_result",
        "packages_count",
        "reboot_or_restart_waiting",
        "needs_reboot",
        "services_waiting_count",
    }
)

VALID_UPDATE_RESULTS = frozenset(
    {
        "ok_installed",
        "ok_none",
        "refused_egress_inactive",
        "failed_download",
        "failed_cg_not_empty",
        "failed_install",
    }
)

HEAT_GUARD_KEYS = frozenset(
    {
        "tripped",
        "trip_reason",
        "trip_slot",
        "trip_peak_c",
        "trip_at",
        "cpu_high_60s_at",
        "last_sample_at",
    }
)

VALID_TRIP_REASONS = frozenset({"gpu_junction", "gpu_mem"})

HASHES_KEYS = frozenset({"generated_at", "categories", "perm_checks_ok"})

ALLOWED_HASH_CATEGORIES = frozenset(
    {
        "p_egress_files",
        "p_egress_live",
        "p_gstories",
        "p_usr_local",
        "p_spm_code",
        "p_st_code",
        "p_units",
        "p_net_dnf",
        "p_containers_cron",
        "p_sudoers_d",
        "p_admin_auth",
        "p_amdgpu_mod",
        "p_perms",
        "u_systemd",
        "u_net",
        "u_ssh_pam",
        "u_accounts_sudo",
        "u_cron",
        "u_dnf_sysctl",
        "u_firewall",
        "s_st",
        "s_st_perms",
        "s_spm",
        "s_llm",
        "s_stfront",
    }
)


class ValidationError(Exception):
    """Fixed-code validation error (never carries raw remote text)."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(f"{code}:{reason}")
        self.code = code
        self.reason = reason


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_int_in(v: Any, lo: int, hi: int) -> bool:
    return _is_int(v) and lo <= v <= hi


def _is_opt_int_in(v: Any, lo: int, hi: int) -> bool:
    return v is None or _is_int_in(v, lo, hi)


def _is_nonneg_int(v: Any, hi: int = MAX_COUNTER) -> bool:
    return _is_int_in(v, 0, hi)


def _is_opt_bool(v: Any) -> bool:
    return v is None or isinstance(v, bool)


def parse_utc(value: Any) -> datetime.datetime | None:
    """Parse strict UTC ISO-8601 YYYY-MM-DDThh:mm:ssZ, validating real calendar dates."""
    if not isinstance(value, str) or not UTC_RE.match(value):
        return None
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.UTC
        )
    except ValueError:
        return None


def _is_opt_utc(v: Any) -> bool:
    return v is None or parse_utc(v) is not None


def loads_strict_json(
    raw: bytes,
    *,
    max_bytes: int,
    oversize_code: str = "status_oversize",
    error_code: str = "status_schema_invalid",
) -> dict[str, Any]:
    """Decode strict UTF-8 single JSON object without duplicate keys, trailing bytes, or NaN."""
    if len(raw) > max_bytes:
        raise ValidationError(oversize_code, "exceeds_byte_cap")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValidationError(error_code, "non_utf8") from exc
    if not text.strip():
        raise ValidationError(error_code, "empty_payload")

    def _pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for k, v in pairs:
            if k in obj:
                raise ValidationError(error_code, "duplicate_key")
            obj[k] = v
        return obj

    def _reject_const(_val: str) -> Any:
        raise ValidationError(error_code, "non_finite_number")

    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_pairs_hook,
            parse_constant=_reject_const,
        )
    except ValidationError:
        raise
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ValidationError(error_code, "malformed_json") from exc
    if not isinstance(parsed, dict):
        raise ValidationError(error_code, "root_not_object")
    return parsed


def _require_exact_keys(obj: Any, expected: frozenset[str], reason: str) -> dict[str, Any]:
    if not isinstance(obj, dict) or frozenset(obj.keys()) != expected:
        raise ValidationError("status_schema_invalid", reason)
    return obj


def validate_status_bytes(
    raw: bytes,
    *,
    w4_enabled: bool = False,
) -> dict[str, Any]:
    """Validate raw status.json bytes against SPEC.md v0.11 W-R5."""
    data = loads_strict_json(raw, max_bytes=STATUS_MAX_BYTES, oversize_code="status_oversize")
    return validate_status_dict(data, w4_enabled=w4_enabled)


def validate_status_dict(
    data: dict[str, Any],
    *,
    w4_enabled: bool = False,
) -> dict[str, Any]:
    """Validate a parsed status.json dict against SPEC.md v0.11 W-R5."""
    _require_exact_keys(data, TOP_LEVEL_KEYS, "top_level_keys")

    if not _is_int(data["schema_version"]) or data["schema_version"] != 1:
        raise ValidationError("status_schema_invalid", "schema_version")
    if parse_utc(data["generated_at"]) is None:
        raise ValidationError("status_schema_invalid", "generated_at")
    if not isinstance(data["boot_id"], str) or not UUID_RE.match(data["boot_id"]):
        raise ValidationError("status_schema_invalid", "boot_id")
    if not _is_nonneg_int(data["uptime_s"], MAX_UPTIME_S):
        raise ValidationError("status_schema_invalid", "uptime_s")
    if not isinstance(data["front_closed"], bool):
        raise ValidationError("status_schema_invalid", "front_closed")

    # units
    units = _require_exact_keys(data["units"], EXPECTED_UNIT_KEYS, "units_keys")
    for entry in units.values():
        u = _require_exact_keys(entry, UNIT_ENTRY_KEYS, "unit_entry_keys")
        if not isinstance(u["active"], str) or u["active"] not in VALID_ACTIVE_STATES:
            raise ValidationError("status_schema_invalid", "unit_active_enum")
        if not isinstance(u["sub"], str) or not SUB_STATE_RE.match(u["sub"]):
            raise ValidationError("status_schema_invalid", "unit_sub_format")
        if not _is_int(u["restarts"]) or not (0 <= u["restarts"] <= MAX_NRESTARTS):
            raise ValidationError("status_schema_invalid", "unit_restarts_range")

    # gpus
    gpus = data["gpus"]
    if not isinstance(gpus, list) or len(gpus) > 4:
        raise ValidationError("status_schema_invalid", "gpus_list")
    prev_slot: str | None = None
    for entry in gpus:
        g = _require_exact_keys(entry, GPU_ENTRY_KEYS, "gpu_entry_keys")
        slot = g["slot"]
        if not isinstance(slot, str) or not SLOT_RE.match(slot):
            raise ValidationError("status_schema_invalid", "gpu_slot_format")
        if prev_slot is not None and slot <= prev_slot:
            raise ValidationError("status_schema_invalid", "gpu_slots_order")
        prev_slot = slot
        for k in ("edge_c", "junction_c", "mem_c"):
            if not _is_opt_int_in(g[k], MIN_TEMP_C, MAX_TEMP_C):
                raise ValidationError("status_schema_invalid", "gpu_metric_type")
        if not _is_opt_int_in(g["power_w"], 0, MAX_POWER_W):
            raise ValidationError("status_schema_invalid", "gpu_metric_type")
        for k in ("sclk_mhz", "mclk_mhz"):
            if not _is_opt_int_in(g[k], 0, MAX_CLK_MHZ):
                raise ValidationError("status_schema_invalid", "gpu_metric_type")
        if not isinstance(g["sensors_ok"], bool):
            raise ValidationError("status_schema_invalid", "gpu_sensors_ok")

    # cpu
    cpu = _require_exact_keys(data["cpu"], CPU_KEYS, "cpu_keys")
    if not _is_opt_int_in(cpu["temp_c"], MIN_TEMP_C, MAX_TEMP_C) or not isinstance(
        cpu["sensors_ok"], bool
    ):
        raise ValidationError("status_schema_invalid", "cpu_fields")

    # resources
    res = _require_exact_keys(data["resources"], RESOURCE_KEYS, "resources_keys")
    for k in ("root_used_pct", "models_used_pct", "mem_used_pct"):
        if not _is_int_in(res[k], 0, 100):
            raise ValidationError("status_schema_invalid", "resources_pct_range")
    for k in ("root_avail_mib", "mem_avail_mib", "journal_mib"):
        if not _is_nonneg_int(res[k], MAX_MIB):
            raise ValidationError("status_schema_invalid", "resources_mib_range")

    # drops
    drops = _require_exact_keys(data["drops"], DROPS_KEYS, "drops_keys")
    if not isinstance(drops["egress_rules_active"], bool):
        raise ValidationError("status_schema_invalid", "drops_egress_active")
    if not _is_opt_utc(drops["egress_last_bad_at"]):
        raise ValidationError("status_schema_invalid", "drops_egress_last_bad_at")
    if not isinstance(drops["split_enabled"], bool):
        raise ValidationError("status_schema_invalid", "drops_split_enabled")
    pa = _require_exact_keys(drops["per_account"], PER_ACCOUNT_KEYS, "drops_per_account_keys")
    for v in pa.values():
        if not _is_nonneg_int(v):
            raise ValidationError("status_schema_invalid", "drops_per_account_val")
    for bucket_name in ("drop_service", "drop_other"):
        b = _require_exact_keys(drops[bucket_name], DEST_CLASS_KEYS, f"drops_{bucket_name}_keys")
        for v in b.values():
            if not _is_nonneg_int(v):
                raise ValidationError("status_schema_invalid", f"drops_{bucket_name}_val")
    for k in ("kernel_ts_rs", "kernel_mcast", "forward"):
        if not _is_nonneg_int(drops[k]):
            raise ValidationError("status_schema_invalid", "drops_counter_val")

    # kernel_errors
    ke = _require_exact_keys(data["kernel_errors"], KERNEL_ERROR_KEYS, "kernel_errors_keys")
    for v in ke.values():
        if not _is_nonneg_int(v):
            raise ValidationError("status_schema_invalid", "kernel_errors_val")

    # time_sync
    ts = _require_exact_keys(data["time_sync"], TIME_SYNC_KEYS, "time_sync_keys")
    if not isinstance(ts["synced"], bool) or not _is_opt_int_in(
        ts["offset_ms"], -MAX_OFFSET_MS, MAX_OFFSET_MS
    ):
        raise ValidationError("status_schema_invalid", "time_sync_fields")

    # tailscale
    tscale = _require_exact_keys(data["tailscale"], TAILSCALE_KEYS, "tailscale_keys")
    if not isinstance(tscale["online"], bool) or not _is_opt_bool(tscale["key_expiry_disabled"]):
        raise ValidationError("status_schema_invalid", "tailscale_fields")

    # update
    upd = _require_exact_keys(data["update"], UPDATE_KEYS, "update_keys")
    if not isinstance(upd["unreviewed"], bool):
        raise ValidationError("status_schema_invalid", "update_unreviewed")
    for k in (
        "active_run_started_at",
        "installing_since",
        "run_started_at",
        "run_finished_at",
        "installed_at",
    ):
        if not _is_opt_utc(upd[k]):
            raise ValidationError("status_schema_invalid", "update_timestamp")
    lr = upd["last_result"]
    if lr is not None and (not isinstance(lr, str) or lr not in VALID_UPDATE_RESULTS):
        raise ValidationError("status_schema_invalid", "update_last_result")
    if not _is_nonneg_int(upd["packages_count"], MAX_PACKAGES):
        raise ValidationError("status_schema_invalid", "update_packages_count")
    if not isinstance(upd["reboot_or_restart_waiting"], bool) or not isinstance(
        upd["needs_reboot"], bool
    ):
        raise ValidationError("status_schema_invalid", "update_reboot_bools")
    if not _is_nonneg_int(upd["services_waiting_count"], MAX_PACKAGES):
        raise ValidationError("status_schema_invalid", "update_services_waiting_count")

    # heat_guard
    hg = _require_exact_keys(data["heat_guard"], HEAT_GUARD_KEYS, "heat_guard_keys")
    if not isinstance(hg["tripped"], bool):
        raise ValidationError("status_schema_invalid", "heat_guard_tripped")
    tr = hg["trip_reason"]
    if tr is not None and (not isinstance(tr, str) or tr not in VALID_TRIP_REASONS):
        raise ValidationError("status_schema_invalid", "heat_guard_trip_reason")
    tslot = hg["trip_slot"]
    if tslot is not None and (not isinstance(tslot, str) or not SLOT_RE.match(tslot)):
        raise ValidationError("status_schema_invalid", "heat_guard_trip_slot")
    if not _is_opt_int_in(hg["trip_peak_c"], MIN_TEMP_C, MAX_TEMP_C):
        raise ValidationError("status_schema_invalid", "heat_guard_trip_peak_c")
    for k in ("trip_at", "cpu_high_60s_at", "last_sample_at"):
        if not _is_opt_utc(hg[k]):
            raise ValidationError("status_schema_invalid", "heat_guard_timestamp")

    # hashes
    hashes = _require_exact_keys(data["hashes"], HASHES_KEYS, "hashes_keys")
    if not _is_opt_utc(hashes["generated_at"]):
        raise ValidationError("status_schema_invalid", "hashes_generated_at")
    if not isinstance(hashes["perm_checks_ok"], bool):
        raise ValidationError("status_schema_invalid", "hashes_perm_checks_ok")
    cats = hashes["categories"]
    if not isinstance(cats, dict):
        raise ValidationError("status_schema_invalid", "hashes_categories_type")
    cat_keys = frozenset(cats.keys())
    expected_cats = ALLOWED_HASH_CATEGORIES if w4_enabled else frozenset({"p_egress_live"})
    if not cat_keys.issubset(ALLOWED_HASH_CATEGORIES):
        raise ValidationError("status_schema_invalid", "hashes_unknown_category")
    if "p_egress_live" not in cat_keys:
        raise ValidationError("status_schema_invalid", "hashes_missing_egress_live")
    if cat_keys != expected_cats:
        reason = "hashes_missing_w4_category" if w4_enabled else "hashes_unexpected_pre_w4_category"
        raise ValidationError("status_schema_invalid", reason)
    for digest in cats.values():
        if not isinstance(digest, str) or not SHA256_RE.match(digest):
            raise ValidationError("status_schema_invalid", "hashes_digest_format")

    return data


def check_freshness(
    status: dict[str, Any],
    *,
    now: datetime.datetime | None = None,
) -> int:
    """Verify status.generated_at is within [-60s, +900s] of now_utc; returns age_s."""
    now_dt = datetime.datetime.now(datetime.UTC) if now is None else now
    gen_dt = parse_utc(status.get("generated_at"))
    if gen_dt is None:
        raise ValidationError("status_schema_invalid", "generated_at")
    delta_s = (now_dt - gen_dt).total_seconds()
    if delta_s > FRESHNESS_MAX_AGE_S:
        raise ValidationError("status_stale", "too_old")
    if delta_s < -FRESHNESS_MAX_FUTURE_S:
        raise ValidationError("status_stale", "future_skew")
    return int(delta_s)

