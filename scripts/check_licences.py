"""Check licences of shipped (runtime) Python dependencies (spec S3.2, S16.3; plan FND-02).

Policy (spec S3.2): components shipped in the product must have licences compatible with
future commercial use. Copyleft licences, strong or weak, need explicit review before
adoption. Development-only tools are exempt.

The runtime dependency set comes from the lock file (``uv export --no-dev``). Each
package is classified from its installed metadata:

* **allowed**: every licence it names is on the permissive allowlist;
* **review**: copyleft, unknown or unrecognised. These fail the check unless listed in
  ``REVIEWED`` below with the reviewer, date and conclusion.

Usage: ``uv run python -m scripts.check_licences`` (``make licences``).
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata

PERMISSIVE = frozenset(
    {
        "MIT",
        "MIT-CMU",
        "BSD",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "3-Clause BSD License",
        "Apache-2.0",
        "Apache Software License",
        "MIT License",
        "BSD License",
        "ISC",
        "ISC License (ISCL)",
        "PSF-2.0",
        "Python Software Foundation License",
        "Unlicense",
        "The Unlicense (Unlicense)",
        "0BSD",
        "Zlib",
    }
)

COPYLEFT_PATTERN = re.compile(r"\b(A?GPL|LGPL|SSPL|EUPL|MPL|CDDL|EPL|OSL|GNU)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Review:
    """A recorded human decision to ship a package that needs review."""

    licence: str
    reviewer: str
    date: str
    conclusion: str


#: Packages reviewed and approved despite needing review. Add entries only with the
#: reviewer's name and date, through a pull request.
REVIEWED: dict[str, Review] = {}


def runtime_packages() -> list[tuple[str, bool]]:
    """Runtime packages from the lock file as (name, has_environment_marker)."""
    exported = subprocess.run(
        [  # noqa: S607 - uv is the project's package manager (ADR-0001)
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--no-hashes",
            "--no-emit-project",
            "--format",
            "requirements-txt",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    names = []
    for line in exported.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        names.append((re.split(r"[=<>!~;\[ ]", stripped, maxsplit=1)[0], ";" in stripped))
    return sorted(set(names))


def licences_of(package: str) -> list[str]:
    """Licence identifiers declared by an installed package."""
    meta = metadata.metadata(package)
    expression = meta.get("License-Expression")
    if expression:
        return [part.strip("() ") for part in re.split(r"\s+(?:OR|AND|WITH)\s+", expression)]
    classifiers = [
        value.split(" :: ")[-1]
        for value in meta.get_all("Classifier") or []
        if value.startswith("License ::") and value != "License :: OSI Approved"
    ]
    if classifiers:
        return classifiers
    raw = (meta.get("License") or "").strip()
    return [raw.splitlines()[0]] if raw else []


def needs_review(licences: list[str]) -> bool:
    if not licences:
        return True
    return any(COPYLEFT_PATTERN.search(item) or item not in PERMISSIVE for item in licences)


def main() -> int:
    failures = []
    for package, has_marker in runtime_packages():
        try:
            licences = licences_of(package)
        except metadata.PackageNotFoundError:
            if has_marker:
                # e.g. tzdata, required only on Windows. CI checks the Linux set.
                print(f"{package:45} {'-':40} skipped: not for this platform")
                continue
            raise
        label = " / ".join(licences) or "UNKNOWN"
        if not needs_review(licences):
            status = "ok"
        elif package in REVIEWED:
            review = REVIEWED[package]
            status = f"reviewed by {review.reviewer} on {review.date}"
        else:
            status = "NEEDS REVIEW"
            failures.append(package)
        print(f"{package:45} {label:40} {status}")
    if failures:
        print(
            f"\n{len(failures)} runtime package(s) need licence review (spec S3.2): "
            f"{', '.join(failures)}"
        )
        return 1
    print("\nAll runtime licences comply with the policy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
