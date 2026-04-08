"""Version parsing utilities for component contract compatibility."""

import re

_SEMVER_RE = re.compile(r"^\s*(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?\s*$")


def parse_semver(text):
    match = _SEMVER_RE.match(str(text or ""))
    if match is None:
        raise ValueError("version must be semver: MAJOR.MINOR.PATCH")
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3))
    return major, minor, patch


def major_version(text):
    major, _, _ = parse_semver(text)
    return major
