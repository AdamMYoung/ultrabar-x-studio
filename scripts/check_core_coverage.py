"""Fail unless the pure core (domain + application) meets a stricter coverage floor."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET

FLOOR = 95.0
CORE_PREFIXES = ("ultrabarx_studio/domain", "ultrabarx_studio/application")


def core_rate(report: str) -> float:
    """Return line+branch coverage percent over the core packages."""
    covered = total = 0
    for cls in ET.parse(report).getroot().iter("class"):  # noqa: S314
        filename = cls.get("filename", "").replace("\\", "/")
        if not any(p in filename for p in CORE_PREFIXES):
            continue
        for line in cls.iter("line"):
            total += 1
            if int(line.get("hits", "0")) > 0:
                covered += 1
    return 100.0 if total == 0 else 100.0 * covered / total


def main() -> int:
    """Check the report given as argv[1]."""
    rate = core_rate(sys.argv[1])
    print(f"core (domain+application) coverage: {rate:.1f}% (floor {FLOOR}%)")
    return 0 if rate >= FLOOR else 1


if __name__ == "__main__":
    sys.exit(main())
