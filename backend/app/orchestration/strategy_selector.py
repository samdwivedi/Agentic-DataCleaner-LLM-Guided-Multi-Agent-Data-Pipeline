"""
Hardware-Aware Dataset Processing Intelligence & Strategy Selector
──────────────────────────────────────────────────────────────────
Measures live host RAM, CPU cores, and disk capacity before selecting one of:
- direct              (< 10 MB, small dataset -> instant full exact processing)
- memory_aware        (10–100 MB -> Arrow-typed DataFrame + Parquet working store)
- chunked             (100–500 MB -> streaming CSV/NDJSON chunks + disk-backed dedup)
- streaming_partitioned (> 500 MB up to host-safe budget -> partitioned streaming)
- rejected            (exceeds format cap or insufficient host RAM/disk budget)
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


MIB = 1024 * 1024
GIB = 1024 * 1024 * 1024

# Default size boundaries (configurable cleanly via environment)
SMALL_THRESHOLD_BYTES = int(os.getenv("AGENTICDATA_SMALL_MB", "10")) * MIB
MEDIUM_THRESHOLD_BYTES = int(os.getenv("AGENTICDATA_MEDIUM_MB", "100")) * MIB
LARGE_THRESHOLD_BYTES = int(os.getenv("AGENTICDATA_LARGE_MB", "500")) * MIB

# Format-specific maximum accepted file size limits grounded in parser memory physics
FORMAT_MAX_BYTES: dict[str, int] = {
    "csv": int(os.getenv("AGENTICDATA_MAX_CSV_MB", "1024")) * MIB,  # 1 GiB (chunked/streaming CSV)
    "json": int(os.getenv("AGENTICDATA_MAX_JSON_MB", "250")) * MIB,  # 250 MiB (DOM / NDJSON)
    "xlsx": int(os.getenv("AGENTICDATA_MAX_XLSX_MB", "150"))
    * MIB,  # 150 MiB (zipped XML expands 6-10x)
    "xls": int(os.getenv("AGENTICDATA_MAX_XLS_MB", "50")) * MIB,  # 50 MiB (legacy BIFF workbook)
}

DEFAULT_USER_STORAGE_QUOTA_BYTES = (
    int(os.getenv("AGENTICDATA_USER_QUOTA_MB", "2048")) * MIB
)  # 2 GiB/user

_FORMAT_MEMORY_MULTIPLIERS: dict[str, float] = {
    "csv": 3.2,  # Standard Pandas UTF-8 CSV -> object/numeric DataFrame multiplier
    "json": 4.5,  # JSON object AST + normalization overhead
    "xlsx": 8.0,  # Compressed ZIP XML -> in-memory XML DOM + cells
    "xls": 4.0,  # Binary BIFF worksheet buffer
}


@dataclass
class HardwareProfile:
    os_name: str
    cpu_count: int
    total_ram_bytes: int
    available_ram_bytes: int
    memory_load_pct: float
    disk_total_bytes: int
    disk_free_bytes: int
    safe_memory_budget_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "os": self.os_name,
            "cpu_count": self.cpu_count,
            "total_ram_mb": round(self.total_ram_bytes / MIB, 1),
            "available_ram_mb": round(self.available_ram_bytes / MIB, 1),
            "memory_load_pct": round(self.memory_load_pct, 1),
            "disk_free_gb": round(self.disk_free_bytes / GIB, 2),
            "safe_memory_budget_mb": round(self.safe_memory_budget_bytes / MIB, 1),
        }


@dataclass
class ProcessingPlan:
    size_category: str  # small | medium | large | very_large | beyond_capacity
    strategy: str  # direct | memory_aware | chunked | streaming_partitioned | rejected
    strategy_label: str
    file_format: str
    file_size_bytes: int
    estimated_memory_bytes: int
    memory_multiplier: float
    chunk_size_rows: int
    use_arrow: bool
    exact_metrics_supported: bool
    sampling_used: bool
    allowed: bool
    rejection_reason: str | None = None
    warnings: list[str] = field(default_factory=list)
    rationale: str = ""
    hardware: HardwareProfile | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "size_category": self.size_category,
            "strategy": self.strategy,
            "strategy_label": self.strategy_label,
            "file_format": self.file_format,
            "file_size_bytes": self.file_size_bytes,
            "estimated_memory_mb": round(self.estimated_memory_bytes / MIB, 2),
            "memory_multiplier": self.memory_multiplier,
            "chunk_size_rows": self.chunk_size_rows,
            "use_arrow": self.use_arrow,
            "exact_metrics_supported": self.exact_metrics_supported,
            "sampling_used": self.sampling_used,
            "allowed": self.allowed,
            "rejection_reason": self.rejection_reason,
            "warnings": self.warnings,
            "rationale": self.rationale,
            "hardware": self.hardware.to_dict() if self.hardware else None,
        }


def inspect_hardware(storage_path: Path | str = ".") -> HardwareProfile:
    """Measure live OS RAM, CPU logical cores, and disk capacity without external deps."""
    cpu_count = os.cpu_count() or 2
    total_ram = 4 * GIB
    avail_ram = 1 * GIB
    mem_load = 75.0

    system_name = platform.system().lower()
    if system_name == "windows":
        try:

            class _MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMSTAT()
            stat.dwLength = ctypes.sizeof(stat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total_ram = int(stat.ullTotalPhys)
                avail_ram = int(stat.ullAvailPhys)
                mem_load = float(stat.dwMemoryLoad)
        except Exception:
            pass
    elif os.path.exists("/proc/meminfo"):
        try:
            info: dict[str, int] = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    parts = line.split(":")
                    if len(parts) == 2:
                        num = parts[1].strip().split()[0]
                        if num.isdigit():
                            info[parts[0]] = int(num) * 1024
            total_ram = info.get("MemTotal", total_ram)
            avail_ram = info.get("MemAvailable", info.get("MemFree", avail_ram))
            mem_load = (1.0 - (avail_ram / max(total_ram, 1))) * 100.0
        except Exception:
            pass

    target = Path(storage_path)
    if not target.exists():
        target = Path(".")
    disk = shutil.disk_usage(str(target))

    # Reserve OS + companion services headroom: allow at most 45% of free RAM for a single dataset job,
    # bounded conservatively to avoid swap thrashing on 8 GB hosts.
    safe_budget = int(max(64 * MIB, min(avail_ram * 0.45, total_ram * 0.25)))

    return HardwareProfile(
        os_name=platform.platform(),
        cpu_count=cpu_count,
        total_ram_bytes=total_ram,
        available_ram_bytes=avail_ram,
        memory_load_pct=mem_load,
        disk_total_bytes=int(disk.total),
        disk_free_bytes=int(disk.free),
        safe_memory_budget_bytes=safe_budget,
    )


def select_processing_strategy(
    *,
    file_format: str,
    file_size_bytes: int,
    storage_path: Path | str = ".",
    hardware: HardwareProfile | None = None,
) -> ProcessingPlan:
    """
    Classify file size and select the safest memory-aware execution strategy
    using live system resources and format-specific memory amplification factors.
    """
    fmt = file_format.lower().lstrip(".")
    hw = hardware or inspect_hardware(storage_path)
    multiplier = _FORMAT_MEMORY_MULTIPLIERS.get(fmt, 3.5)
    est_mem = int(file_size_bytes * multiplier)
    warnings: list[str] = []

    max_allowed_for_fmt = FORMAT_MAX_BYTES.get(fmt, 250 * MIB)
    if file_size_bytes > max_allowed_for_fmt:
        return ProcessingPlan(
            size_category="beyond_capacity",
            strategy="rejected",
            strategy_label="Exceeds Configured Capacity",
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            estimated_memory_bytes=est_mem,
            memory_multiplier=multiplier,
            chunk_size_rows=0,
            use_arrow=False,
            exact_metrics_supported=False,
            sampling_used=False,
            allowed=False,
            rejection_reason=(
                f"{fmt.upper()} file size ({file_size_bytes / MIB:.1f} MB) exceeds the configured maximum "
                f"for {fmt.upper()} ({max_allowed_for_fmt / MIB:.0f} MB)."
            ),
            rationale="Rejected before parsing to protect host memory stability.",
            hardware=hw,
        )

    # Check disk headroom: require at least 3.5x file size free for canonical artifact + cleaned export + SQLite index
    required_disk = max(50 * MIB, int(file_size_bytes * 3.5))
    if hw.disk_free_bytes < required_disk:
        return ProcessingPlan(
            size_category="beyond_capacity",
            strategy="rejected",
            strategy_label="Insufficient Disk Capacity",
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            estimated_memory_bytes=est_mem,
            memory_multiplier=multiplier,
            chunk_size_rows=0,
            use_arrow=False,
            exact_metrics_supported=False,
            sampling_used=False,
            allowed=False,
            rejection_reason=(
                f"Insufficient temporary disk space ({hw.disk_free_bytes / GIB:.2f} GB free; "
                f"at least {required_disk / GIB:.2f} GB needed for immutable staging + cleaned artifacts)."
            ),
            rationale="Insufficient disk space for safe out-of-core dataset storage.",
            hardware=hw,
        )

    # Non-streamable DOM formats (XLSX / XLS / non-NDJSON JSON) require fitting inside safe RAM budget
    if fmt in ("xlsx", "xls") and est_mem > hw.safe_memory_budget_bytes * 1.4:
        return ProcessingPlan(
            size_category="beyond_capacity",
            strategy="rejected",
            strategy_label="Exceeds In-Memory Workbook Budget",
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            estimated_memory_bytes=est_mem,
            memory_multiplier=multiplier,
            chunk_size_rows=0,
            use_arrow=False,
            exact_metrics_supported=False,
            sampling_used=False,
            allowed=False,
            rejection_reason=(
                f"Estimated uncompressed workbook footprint ({est_mem / MIB:.0f} MB) exceeds available "
                f"safe RAM budget ({hw.safe_memory_budget_bytes / MIB:.0f} MB free). "
                "Convert the sheet to CSV to enable chunked/streaming processing."
            ),
            rationale="Excel workbooks amplify memory consumption dramatically; CSV enables disk-backed streaming.",
            hardware=hw,
        )

    # Classify file size
    if file_size_bytes < SMALL_THRESHOLD_BYTES:
        size_cat = "small"
    elif file_size_bytes < MEDIUM_THRESHOLD_BYTES:
        size_cat = "medium"
    elif file_size_bytes <= LARGE_THRESHOLD_BYTES:
        size_cat = "large"
    else:
        size_cat = "very_large"

    # Strategy selection gated by both size category AND live free memory budget
    if size_cat == "small" and est_mem <= hw.safe_memory_budget_bytes:
        return ProcessingPlan(
            size_category="small",
            strategy="direct",
            strategy_label="Direct In-Memory Processing",
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            estimated_memory_bytes=est_mem,
            memory_multiplier=multiplier,
            chunk_size_rows=0,
            use_arrow=False,
            exact_metrics_supported=True,
            sampling_used=False,
            allowed=True,
            rationale=(
                f"Small dataset ({file_size_bytes / MIB:.2f} MB; est. {est_mem / MIB:.1f} MB RAM) fits cleanly "
                f"within host safe RAM budget ({hw.safe_memory_budget_bytes / MIB:.0f} MB)."
            ),
            hardware=hw,
        )

    if size_cat in ("small", "medium") and est_mem <= hw.safe_memory_budget_bytes:
        return ProcessingPlan(
            size_category=size_cat,
            strategy="memory_aware",
            strategy_label="Memory-Aware Arrow Processing",
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            estimated_memory_bytes=est_mem,
            memory_multiplier=multiplier,
            chunk_size_rows=50_000,
            use_arrow=True,
            exact_metrics_supported=True,
            sampling_used=False,
            allowed=True,
            warnings=(
                [
                    "Host memory pressure is elevated; PyArrow compact dtypes and Parquet caching enabled."
                ]
                if hw.memory_load_pct > 75
                else []
            ),
            rationale=(
                f"Medium/memory-constrained dataset ({file_size_bytes / MIB:.1f} MB) uses PyArrow C++ CSV parser "
                "and disk-backed Parquet staging to reduce object-dtype overhead."
            ),
            hardware=hw,
        )

    # Large or memory-pressured host -> chunked or streaming partitioned processing
    if fmt != "csv" and size_cat in ("large", "very_large"):
        warnings.append(
            f"Large {fmt.upper()} upload will be normalized to canonical UTF-8 CSV first so profiling and cleaning run in bounded chunks."
        )

    chunk_rows = 25_000 if hw.safe_memory_budget_bytes < 250 * MIB else 50_000
    if size_cat == "very_large":
        warnings.append(
            "Very large dataset: exact global counts, missingness, means, variances, and deduplication run incrementally; "
            "median/IQR outlier thresholds & correlation diagnostics use reservoir sampling clearly marked as estimated."
        )
        return ProcessingPlan(
            size_category="very_large",
            strategy="streaming_partitioned",
            strategy_label="Streaming & Partitioned Processing",
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            estimated_memory_bytes=chunk_rows * 512,  # Bounded chunk working set
            memory_multiplier=multiplier,
            chunk_size_rows=chunk_rows,
            use_arrow=True,
            exact_metrics_supported=True,
            sampling_used=True,
            allowed=True,
            warnings=warnings,
            rationale=(
                f"Dataset ({file_size_bytes / MIB:.1f} MB) exceeds direct in-memory limits; using disk-backed "
                f"{chunk_rows:,}-row streaming chunks with SQLite external-memory exact deduplication."
            ),
            hardware=hw,
        )

    warnings.append(
        "Large dataset mode: exact global counts/means/variances/dedup computed across chunks; "
        "quantiles/histograms marked clearly when reservoir-sampled."
    )
    return ProcessingPlan(
        size_category=size_cat,
        strategy="chunked",
        strategy_label="Chunked Incremental Processing",
        file_format=fmt,
        file_size_bytes=file_size_bytes,
        estimated_memory_bytes=chunk_rows * 512,
        memory_multiplier=multiplier,
        chunk_size_rows=chunk_rows,
        use_arrow=True,
        exact_metrics_supported=True,
        sampling_used=True,
        allowed=True,
        warnings=warnings,
        rationale=(
            f"Selected {chunk_rows:,}-row chunked processing based on size ({file_size_bytes / MIB:.1f} MB) "
            f"and available host RAM ({hw.available_ram_bytes / MIB:.0f} MB free)."
        ),
        hardware=hw,
    )
