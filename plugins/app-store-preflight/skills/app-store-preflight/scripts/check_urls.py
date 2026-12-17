#!/usr/bin/env python3
"""Check that store-facing URLs (privacy policy, support, terms, account deletion) load.

Usage:
  python3 check_urls.py https://example.com/privacy https://example.com/support
  python3 check_urls.py --from-scan scan.json      # uses inventory.urls_to_check from scan_project.py

A URL passes when it ends in HTTP 200 without landing on a sign-in page. If this
environment can't reach the internet, every URL reports UNREACHABLE: check them with a
web-fetch tool or a browser instead, and say so in the report.
"""
import argparse
import json
import re
import ssl
import sys
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (preflight URL check)"
LOGIN = re.compile(r"/(login|signin|sign-in|auth|sso)\b|accounts\.google\.com|login\.microsoftonline", re.I)


def check(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            final = r.geturl()
            body = r.read(200_000).decode("utf-8", "ignore")
            status = r.status
    except urllib.error.HTTPError as e:
        return {"url": url, "status": e.code, "result": "FAIL", "note": f"HTTP {e.code}"}
    except Exception as e:  # DNS, TLS, proxy, timeout
        return {"url": url, "status": None, "result": "UNREACHABLE", "note": type(e).__name__ + ": " + str(e)[:120]}
    note, result = "", "OK"
    if LOGIN.search(final):
        result, note = "FAIL", f"redirects to a sign-in page ({final})"
    elif len(re.sub(r"<[^>]+>|\s+", "", body)) < 200:
        result, note = "WARN", "page has almost no text"
    elif re.search(r"<title>[^<]*(404|not found|page not found)[^<]*</title>", body, re.I):
        result, note = "FAIL", "page title says not found"
    return {"url": url, "status": status, "final_url": final, "result": result, "note": note}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--from-scan")
    ap.add_argument("--json")
    args = ap.parse_args()
    urls = list(args.urls)
    if args.from_scan:
        with open(args.from_scan, encoding="utf-8") as fh:
            urls += [u["url"] for u in json.load(fh).get("inventory", {}).get("urls_to_check", [])]
    if not urls:
        sys.exit("no URLs given")
    results = [check(u) for u in dict.fromkeys(urls)]
    for r in results:
        print(f"{r['result']:<11} {r['status'] or '-':<4} {r['url']}" + (f"  ({r['note']})" if r["note"] else ""))
    if all(r["result"] == "UNREACHABLE" for r in results):
        print("\nNo URL was reachable from here: this environment probably has no general internet access. "
              "Check the URLs another way.")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2)


if __name__ == "__main__":
    main()
