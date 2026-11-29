"""Licence policy check for shipped Python runtime packages (spec S3.2, S16.3; plan FND-02).

Policy (spec S3.2): components shipped in the product must have licences compatible with
future commercial use; copyleft licences need explicit review before adoption.

Scope: **Python runtime distributions in ``uv.lock``** (``uv export --no-dev``) only.
Not covered: development tools (exempt by policy), the base images and their operating
system packages, and the third-party images in ``deploy/compose.yaml`` (PostgreSQL,
OpenTelemetry Collector, Jaeger, Prometheus). Those are recorded in ADR-0001 and need
their own review if they are ever shipped.

For each package the licence is read from the installed distribution, which must be the
locked version (run ``make sync`` first). A package passes if every licence it declares
is on the permissive allowlist, or if ``docs/licences/reviews.yaml`` holds a valid human
review that *approved* it for exactly the licence detected now. Everything else fails:
copyleft, unknown, unrecognised, a rejected review, or a review recorded for a different
licence (so a licence change invalidates the old review). Reviews are only ever written
by the named human reviewer.

Usage: ``uv run python -m scripts.check_licences`` (``make licences``).
Exit codes: 0 policy met; 1 a package needs attention; 2 the reviews file is invalid or
the environment does not match ``uv.lock``.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from importlib import metadata
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

REPO_ROOT = Path(__file__).resolve().parent.parent
REVIEWS_FILE = REPO_ROOT / "docs" / "licences" / "reviews.yaml"

#: Licence identifiers and classifier names accepted without review.
PERMISSIVE = frozenset(
    {
        "0BSD",
        "Apache-2.0",
        "Apache Software License",
        "BSD",
        "BSD License",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "3-Clause BSD License",
        "ISC",
        "ISC License (ISCL)",
        "MIT",
        "MIT License",
        "MIT-0",
        "MIT-CMU",
        "PSF-2.0",
        "Python Software Foundation License",
        "The Unlicense (Unlicense)",
        "Unlicense",
        "Zlib",
    }
)
COPYLEFT = re.compile(r"\b(A?GPL|LGPL|SSPL|EUPL|MPL|CDDL|EPL|OSL|GNU|Mozilla)\b", re.IGNORECASE)

NonBlank = Annotated[str, Field(min_length=1)]


class Review(BaseModel):
    """One human licence review (``docs/licences/reviews.yaml``)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    package: NonBlank
    licence: NonBlank
    reviewer: NonBlank
    date: dt.date
    decision: Literal["approved", "rejected"]
    conclusion: NonBlank

    @field_validator("package", "licence", "reviewer", "conclusion")
    @classmethod
    def _not_whitespace(cls, value: str) -> str:
        if not value.strip():
            msg = "must not be blank"
            raise ValueError(msg)
        return value.strip()

    @field_validator("date", mode="before")
    @classmethod
    def _iso_date(cls, value: object) -> object:
        # YAML parses unquoted ISO dates itself; strings must be strict ISO 8601 dates.
        if isinstance(value, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            msg = "must be an ISO date (YYYY-MM-DD)"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _not_in_future(self) -> Self:
        if self.date > dt.datetime.now(dt.UTC).date():
            msg = "review date is in the future"
            raise ValueError(msg)
        return self


class ReviewsFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    reviews: list[Review]

    @model_validator(mode="after")
    def _one_review_per_package(self) -> Self:
        counts = Counter(review.package.lower() for review in self.reviews)
        duplicates = sorted(name for name, count in counts.items() if count > 1)
        if duplicates:
            msg = f"more than one review for: {', '.join(duplicates)}"
            raise ValueError(msg)
        return self


class Status(StrEnum):
    PERMISSIVE = "ok"
    APPROVED = "approved by review"
    NEEDS_REVIEW = "NEEDS REVIEW"
    REVIEW_STALE = "REVIEW INVALID"
    REJECTED = "REJECTED"
    SKIPPED = "skipped"


PASSING = frozenset({Status.PERMISSIVE, Status.APPROVED, Status.SKIPPED})


@dataclass(frozen=True)
class Locked:
    name: str
    version: str
    platform_specific: bool


@dataclass(frozen=True)
class Verdict:
    package: str
    version: str
    licence: str
    status: Status
    reason: str


def licence_label(licences: list[str]) -> str:
    return " / ".join(licences) if licences else "UNKNOWN"


def classify(licences: list[str]) -> tuple[bool, str]:
    """Return (permissive, reason). Unknown and unrecognised licences are not permissive."""
    if not licences:
        return False, "no licence metadata"
    copyleft = [item for item in licences if COPYLEFT.search(item)]
    if copyleft:
        return False, f"copyleft licence: {', '.join(copyleft)}"
    unrecognised = [item for item in licences if item not in PERMISSIVE]
    if unrecognised:
        return False, f"unrecognised licence: {', '.join(unrecognised)}"
    return True, "permissive"


def evaluate(package: Locked, licences: list[str], review: Review | None) -> Verdict:
    """Apply the policy to one package."""
    label = licence_label(licences)
    permissive, reason = classify(licences)
    if permissive:
        return Verdict(package.name, package.version, label, Status.PERMISSIVE, reason)
    if review is None:
        return Verdict(package.name, package.version, label, Status.NEEDS_REVIEW, reason)
    if review.licence != label:
        return Verdict(
            package.name,
            package.version,
            label,
            Status.REVIEW_STALE,
            f"review by {review.reviewer} on {review.date} covers licence "
            f"{review.licence!r}, but {label!r} is detected now: a new review is needed",
        )
    who = f"{review.reviewer} on {review.date.isoformat()}"
    if review.decision == "rejected":
        return Verdict(
            package.name,
            package.version,
            label,
            Status.REJECTED,
            f"rejected by {who}: {review.conclusion}",
        )
    return Verdict(
        package.name, package.version, label, Status.APPROVED, f"{who}: {review.conclusion}"
    )


def parse_export(exported: str) -> list[Locked]:
    """Packages from ``uv export --format requirements-txt`` output."""
    packages = []
    for line in exported.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "-")):
            continue
        match = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", stripped)
        if match is None:
            msg = f"unexpected line in uv export output: {stripped!r}"
            raise ValueError(msg)
        packages.append(Locked(match[1], match[2], ";" in stripped))
    return sorted(set(packages), key=lambda item: item.name.lower())


def licences_of(package: str) -> list[str]:
    """Licence identifiers declared by an installed distribution."""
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


def load_reviews(path: Path) -> dict[str, Review]:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    parsed = ReviewsFile.model_validate(data)
    return {review.package.lower(): review for review in parsed.reviews}


def dependency_path(package: str) -> str:
    """Why a package is installed, from ``uv tree --invert`` (for reviewers)."""
    tree = subprocess.run(  # noqa: S603 - fixed uv command; package comes from uv.lock
        [  # noqa: S607 - uv is the project's package manager (ADR-0001)
            "uv",
            "tree",
            "--frozen",
            "--no-dev",
            "--invert",
            "--package",
            package,
        ],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    return "\n".join(f"      {line}" for line in tree.splitlines())


def runtime_packages() -> list[Locked]:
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
    return parse_export(exported)


def main() -> int:
    print(
        "Licence check: Python runtime distributions from uv.lock (uv export --no-dev).\n"
        "Not covered: development tools, base images and OS packages, third-party Docker "
        "images.\n"
    )
    try:
        reviews = load_reviews(REVIEWS_FILE)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        print(f"invalid reviews file {REVIEWS_FILE.relative_to(REPO_ROOT)}:\n{exc}")
        return 2

    verdicts: list[Verdict] = []
    mismatched: list[str] = []
    for package in runtime_packages():
        try:
            installed = metadata.version(package.name)
        except metadata.PackageNotFoundError:
            if package.platform_specific:
                verdicts.append(
                    Verdict(
                        package.name,
                        package.version,
                        "-",
                        Status.SKIPPED,
                        "not installed on this platform (environment marker); "
                        "CI checks the Linux set shipped in the image",
                    )
                )
                continue
            mismatched.append(f"{package.name} is locked but not installed")
            continue
        if installed != package.version:
            mismatched.append(f"{package.name}: installed {installed}, locked {package.version}")
            continue
        verdicts.append(
            evaluate(package, licences_of(package.name), reviews.get(package.name.lower()))
        )

    if mismatched:
        print("environment does not match uv.lock (run `make sync`):\n  " + "\n  ".join(mismatched))
        return 2

    for verdict in verdicts:
        print(
            f"{verdict.package:42} {verdict.version:12} {verdict.licence:32} "
            f"{verdict.status.value}: {verdict.reason}"
        )
    unused = sorted(set(reviews) - {verdict.package.lower() for verdict in verdicts})
    if unused:
        print(f"\nnote: reviews for packages no longer in the runtime set: {', '.join(unused)}")

    failing = [verdict for verdict in verdicts if verdict.status not in PASSING]
    if not failing:
        print(f"\nAll {len(verdicts)} runtime packages comply with the licence policy.")
        return 0
    print(f"\n{len(failing)} package(s) need a decision from a named reviewer (spec S3.2):")
    for verdict in failing:
        print(f"\n  {verdict.package} {verdict.version}: {verdict.licence}")
        print(f"    {verdict.status.value}: {verdict.reason}")
        print("    required by:")
        print(dependency_path(verdict.package))
    print(
        f"\nRecord the reviewer's decision in {REVIEWS_FILE.relative_to(REPO_ROOT)}. "
        "Never add a review on someone's behalf."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
