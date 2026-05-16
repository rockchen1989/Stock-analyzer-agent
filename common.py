"""
Shared utilities for stock-analyzer agents.

抽出 4 个 agent 都用到的 KOL 缓存逻辑，避免改一处需改四处的漂移风险。
当前只放 KOL 复用相关的常量和函数；Monitor 类各 agent 字段差异较大，
暂不抽象，以保持单文件可读性。
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Tuple

PROJECT_ROOT = Path(__file__).parent.absolute()
REPORTS_DIR = PROJECT_ROOT / "reports"
KOL_REPORTS_DIR = REPORTS_DIR / "kol-tracker"

# 10 天内的 KOL 报告视为"新鲜"，可被 analyze/compare/portfolio/screener-product 复用。
# 改这里 → 4 个 consumer 全部生效。
KOL_FRESHNESS_DAYS = 10

# KOL 报告文件名 pattern（优先级顺序，先匹配的优先）。
# 必须与 kol_tracker.py 写入的文件名保持一致。
KOL_REPORT_PATTERNS = (
    "Weekly_KOL_Report_*.md",
    "13F_Refresh_*.md",
    "Quick_KOL_Update_*.md",
)


def find_recent_kol_report(
    reports_dir: Path = KOL_REPORTS_DIR,
    freshness_days: int = KOL_FRESHNESS_DAYS,
) -> Tuple[Optional[Path], Optional[int]]:
    """
    查找最近 freshness_days 天内的 KOL 报告。
    返回 (报告路径, 报告年龄天数) 或 (None, None)。

    优先级：Weekly_KOL_Report > 13F_Refresh > Quick_KOL_Update
    """
    if not reports_dir.exists():
        return None, None

    cutoff = datetime.now() - timedelta(days=freshness_days)

    for pattern in KOL_REPORT_PATTERNS:
        candidates = sorted(
            reports_dir.glob(pattern),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for path in candidates:
            mtime = datetime.fromtimestamp(path.stat().st_mtime)
            if mtime >= cutoff:
                age_days = (datetime.now() - mtime).days
                return path, age_days

    return None, None
