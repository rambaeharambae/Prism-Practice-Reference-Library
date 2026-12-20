# -*- coding: utf-8 -*-
"""GitHub Releases update checks for Prism Practice, with an HTML fallback."""
from __future__ import annotations

import json
import re
import urllib.request
from html import unescape
from urllib.parse import urlparse
from typing import Callable

REPOSITORY = "rambaeharambae/Prism-Practice-Reference-Library"
RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASE_PAGE = f"https://github.com/{REPOSITORY}/releases"
LATEST_RELEASE_PAGE = f"{RELEASE_PAGE}/latest"
TIMEOUT_SECONDS = 8
USER_AGENT = "Prism-Practice-Update-Checker"


def _version_parts(value: str) -> tuple[int, ...] | None:
    """Return numeric version components; accept an optional v/V prefix."""
    match = re.fullmatch(r"\s*[vV]?([0-9]+(?:\.[0-9]+)*)\s*", str(value or ""))
    if not match:
        return None
    try:
        return tuple(int(part) for part in match.group(1).split("."))
    except ValueError:
        return None


def _tag_version(tag: str) -> str | None:
    """Extract a numeric version from plain, v-prefixed, or project-prefixed tags."""
    value = str(tag or "").strip()
    if _version_parts(value) is not None:
        return value.lstrip("vV")
    match = re.fullmatch(r".*?[-_](?:v)?([0-9]+(?:\.[0-9]+)+)", value, re.I)
    if match and _version_parts(match.group(1)) is not None:
        return match.group(1)
    return None


def is_newer_version(latest: str, current: str) -> bool:
    """Compare numeric release versions, padding missing components with zero."""
    new = _version_parts(latest)
    old = _version_parts(current)
    if new is None or old is None:
        return False
    size = max(len(new), len(old))
    return new + (0,) * (size - len(new)) > old + (0,) * (size - len(old))


def _request(url: str, accept: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={
        "Accept": accept,
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    })


def _safe_release_url(value: str) -> str:
    parsed = urlparse(str(value or ""))
    if parsed.scheme == "https" and parsed.netloc.lower() == "github.com":
        return value
    return RELEASE_PAGE


def _release_from_api(opener: Callable) -> dict:
    request = _request(RELEASE_API, "application/vnd.github+json")
    with opener(request, timeout=TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("draft") or payload.get("prerelease"):
        raise ValueError("GitHub did not return a stable release")
    tag = str(payload.get("tag_name") or "").strip()
    version = _tag_version(tag)
    if version is None:
        raise ValueError("Release tag does not contain a numeric version")
    return {
        "version": version,
        "name": str(payload.get("name") or tag),
        "body": str(payload.get("body") or "").strip(),
        "url": _safe_release_url(payload.get("html_url") or RELEASE_PAGE),
        "published_at": str(payload.get("published_at") or ""),
    }


def _release_from_page(opener: Callable) -> dict:
    """Fallback for networks that block api.github.com but allow github.com."""
    request = _request(LATEST_RELEASE_PAGE, "text/html,application/xhtml+xml")
    with opener(request, timeout=TIMEOUT_SECONDS) as response:
        final_url = response.geturl()
        html = response.read().decode("utf-8", errors="replace")
    final_parsed = urlparse(final_url)
    if final_parsed.scheme != "https" or final_parsed.netloc.lower() != "github.com":
        raise ValueError("GitHub release page redirected to an unexpected host")

    candidates = []
    final_match = re.search(r"/releases/tag/([^/?#]+)", final_url)
    if final_match:
        candidates.append(final_match.group(1))
    for match in re.finditer(r"/releases/tag/([^\"'/?#]+)", html):
        candidates.append(unescape(match.group(1)))
    tag = next((candidate for candidate in candidates if _tag_version(candidate)), None)
    if not tag:
        raise ValueError("Could not determine latest release version from GitHub page")
    version = _tag_version(tag)

    release_url = f"https://github.com/{REPOSITORY}/releases/tag/{tag}"
    title_match = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html, re.I)
    name = unescape(title_match.group(1)) if title_match else tag
    return {"version": version, "name": name, "body": "", "url": release_url, "published_at": ""}


def fetch_latest_release(opener: Callable | None = None) -> dict:
    """Fetch latest stable release using API first and HTML page as a fallback."""
    opener = opener or urllib.request.urlopen
    try:
        return _release_from_api(opener)
    except ValueError:
        # A malformed or prerelease API response is a data problem, not a
        # connectivity problem; do not silently replace it with page scraping.
        raise
    except Exception as api_error:
        try:
            return _release_from_page(opener)
        except Exception as page_error:
            raise RuntimeError(
                f"GitHub API check failed ({type(api_error).__name__}); "
                f"release page fallback failed ({type(page_error).__name__})"
            ) from page_error


def _repository_version_url(branch: str) -> str:
    return f"https://raw.githubusercontent.com/{REPOSITORY}/{branch}/server.py"


def fetch_repository_version(opener: Callable | None = None) -> str:
    """Read VERSION from the repository server.py as a last-resort signal.

    This is deliberately not treated as a published release: callers may report
    that repository code is newer, but must not offer it as a downloadable update.
    """
    opener = opener or urllib.request.urlopen
    errors = []
    for branch in ("main", "master"):
        url = _repository_version_url(branch)
        try:
            request = _request(url, "text/plain, text/x-python, */*")
            with opener(request, timeout=TIMEOUT_SECONDS) as response:
                final_url = response.geturl() if hasattr(response, "geturl") else url
                parsed = urlparse(final_url)
                if parsed.scheme != "https" or parsed.netloc.lower() != "raw.githubusercontent.com":
                    raise ValueError("Repository source redirected to an unexpected host")
                source = response.read().decode("utf-8", errors="replace")
            match = re.search(
                r"^\s*VERSION\s*=\s*(['\"])([^'\"]+)\1\s*(?:#.*)?$",
                source,
                re.MULTILINE,
            )
            if not match or _version_parts(match.group(2)) is None:
                raise ValueError("VERSION was not found in repository server.py")
            return match.group(2).strip()
        except Exception as error:
            errors.append(f"{branch}: {type(error).__name__}")
    raise RuntimeError("Could not read VERSION from GitHub server.py (" + "; ".join(errors) + ")")


def check_for_update(current_version: str, opener: Callable | None = None) -> dict:
    """Check stable Releases first, then use repository VERSION as a safe fallback.

    A newer VERSION in the source repository is informational only. It is not
    advertised as an available update until a stable GitHub Release exists.
    """
    opener = opener or urllib.request.urlopen
    try:
        release = fetch_latest_release(opener)
        return {
            "available": is_newer_version(release["version"], current_version),
            "release": release,
            "source": "release",
        }
    except Exception as release_error:
        try:
            repository_version = fetch_repository_version(opener)
            return {
                "available": False,
                "release": None,
                "source": "repository",
                "repository_version": repository_version,
                "repository_ahead": is_newer_version(repository_version, current_version),
            }
        except Exception as repository_error:
            raise RuntimeError(
                "Could not check GitHub Releases or repository VERSION "
                f"(releases: {type(release_error).__name__}; "
                f"server.py: {type(repository_error).__name__})"
            ) from repository_error
