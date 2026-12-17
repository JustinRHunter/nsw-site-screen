"""Connectivity and shape probe.

Fetches each target in probe/targets.tsv from wherever this runs (GitHub
Actions in normal use) and writes what came back to data/probe/, so the
endpoints the screen depends on are checked against the live services
rather than assumed.

targets.tsv columns (tab separated):
    name    url    max_bytes(optional)    regex(optional)

For each target we save:
    data/probe/<name>.body     first max_bytes of the response body
    data/probe/<name>.matches  regex hits with context (when regex given)
and one data/probe/summary.json with status, type, size and timing.

Standard library only, so the workflow needs no install step.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "probe"
UA = "nsw-site-screen/0.1 (research screen; python-urllib)"
DEFAULT_MAX = 20_000
READ_CAP = 8_000_000  # never pull more than 8 MB for one probe


def fetch(url: str, timeout: int = 60) -> tuple[int, dict, bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read(READ_CAP), ""
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read(READ_CAP)
        except Exception:
            pass
        return e.code, dict(e.headers or {}), body, f"HTTPError {e.code}"
    except Exception as e:  # DNS, TLS, timeout, reset
        return 0, {}, b"", f"{type(e).__name__}: {e}"


def context_matches(text: str, pattern: str, limit: int = 250, pad: int = 90) -> list[str]:
    """Regex hits with a little context, one per distinct matched string."""
    out, seen = [], set()
    for m in re.finditer(pattern, text, flags=re.I | re.S):
        if m.group(0) in seen:
            continue
        seen.add(m.group(0))
        a, b = max(0, m.start() - pad), min(len(text), m.end() + pad)
        out.append(text[a:b].replace("\n", " "))
        if len(out) >= limit:
            break
    return out


def discover_scripts(name: str, base_url: str, html: str, summary: dict) -> None:
    """Pull a page's script bundles and list the API paths they mention."""
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', html)
    found: dict[str, list[str]] = {}
    for src in srcs[:25]:
        url = urllib.parse.urljoin(base_url, src)
        status, _, body, err = fetch(url)
        text = body.decode("utf-8", "replace")
        hits = sorted(set(re.findall(
            r"(?:ePlanningApi/[A-Za-z_]+|arcgis/rest/services/[A-Za-z0-9_/]+|"
            r"https?://[A-Za-z0-9_.\-]+nsw\.gov\.au/[A-Za-z0-9_./\-]*)", text)))
        found[url] = [f"status={status} bytes={len(body)} {err}".strip()] + hits[:400]
    (OUT / f"{name}.scripts.json").write_text(json.dumps(found, indent=1))
    summary[name]["scripts"] = len(srcs)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    summary: dict[str, dict] = {}
    rows = (ROOT / "probe" / "targets.tsv").read_text().splitlines()
    for row in rows:
        if not row.strip() or row.startswith("#"):
            continue
        parts = row.split("\t")
        name, url = parts[0].strip(), parts[1].strip()
        max_bytes = int(parts[2]) if len(parts) > 2 and parts[2].strip() else DEFAULT_MAX
        regex = parts[3].strip() if len(parts) > 3 else ""
        t0 = time.time()
        status, headers, body, err = fetch(url)
        text = body.decode("utf-8", "replace")
        summary[name] = {
            "url": url,
            "status": status,
            "error": err,
            "content_type": headers.get("Content-Type", ""),
            "bytes_read": len(body),
            "seconds": round(time.time() - t0, 2),
        }
        (OUT / f"{name}.body").write_text(text[:max_bytes])
        if regex == "@scripts":
            discover_scripts(name, url, text, summary)
        elif regex:
            hits = context_matches(text, regex)
            summary[name]["matches"] = len(hits)
            (OUT / f"{name}.matches").write_text("\n---\n".join(hits))
        print(f"{status:>4} {len(body):>9} {summary[name]['seconds']:>6}s  {name}  {err}")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
