#!/usr/bin/env python3
"""Check that a URL supports HTTP Range (206) or a full GET (200).

Usage:
  python3 scripts/verify-http-range.py http://192.168.50.10/netboot/assets/debian/vmlinuz
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request


def check(url: str, timeout: float) -> int:
    req = urllib.request.Request(url, method="GET")
    req.add_header("Range", "bytes=0-1023")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            length = resp.headers.get("Content-Length", "?")
            crange = resp.headers.get("Content-Range", "")
            if status == 206:
                print(f"OK  206 Partial Content  Content-Length={length}  {crange}")
                return 0
            if status == 200:
                print(
                    "WARN  200 OK (server ignored Range). "
                    "Large ISO/WIM transfers may be less reliable."
                )
                return 0
            print(f"FAIL  unexpected status {status}")
            return 1
    except urllib.error.HTTPError as exc:
        print(f"FAIL  HTTP {exc.code} {exc.reason}")
        return 1
    except urllib.error.URLError as exc:
        print(f"FAIL  {exc.reason}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify HTTP Range support for a netboot asset.")
    parser.add_argument("url", help="Full URL to a kernel, initrd, WIM, or ISO")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()
    return check(args.url, args.timeout)


if __name__ == "__main__":
    sys.exit(main())
