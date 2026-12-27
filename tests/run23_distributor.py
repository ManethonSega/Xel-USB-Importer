"""Reconcile the archived version query with public distributor records on the build host."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request


def compare(index, packages, tracker, pip):
    installed = {}
    for line in packages.splitlines():
        source, version, binary, release = line.split("\t")
        installed.setdefault((source, version), []).append([binary, release])
    rows = []
    for group in index["results"]:
        name, version = group["package"], group["version"]
        for advisory in group["ids"]:
            row = dict(source=name, version=version, advisory=advisory)
            if group["ecosystem"] == "Debian:12":
                entry = tracker.get(name, {}).get(advisory.removeprefix("DEBIAN-"), {})
                bookworm = entry.get("releases", {}).get("bookworm", {})
                fixed = bookworm.get("fixed_version")
                status = bookworm.get("status", "unknown")
                if fixed and fixed != "0":
                    result = subprocess.run(["dpkg", "--compare-versions", version, "ge", fixed])
                    if result.returncode not in (0, 1):
                        raise ValueError("Invalid Debian version")
                    status = "patched" if not result.returncode else "update required"
                elif status == "resolved" and fixed == "0":
                    status = "unaffected"
                elif status == "resolved":
                    status = "unknown"
                row.update(binaries=installed[name, version], status=status, fixed=fixed,
                           urgency=bookworm.get("urgency"), reason=bookworm.get("nodsa_reason"),
                           description=entry.get("description"))
            elif (group["ecosystem"], name, version) == ("PyPI", "pip", "25.0.1"):
                records = [v for v in pip["vulnerabilities"] if advisory in [v["id"], *v["aliases"]]]
                row.update(status="installer" if records else "unknown", records=records)
            else:
                raise ValueError("Missing distributor")
            rows.append(row)
    if len(rows) != index["match_rows"]:
        raise ValueError("Incomplete comparison")
    return rows


if __name__ == "__main__":
    hashes = {}
    def fetch(url):
        with urllib.request.urlopen(url, timeout=100) as response:
            data = response.read()
        hashes[url] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    matches = compare(json.loads(Path("docs/evidence/run23/advisory-index.json").read_bytes()),
                      Path("evidence/packages.tsv").read_text(),
                      fetch("https://security-tracker.debian.org/tracker/data/json"),
                      fetch("https://pypi.org/pypi/pip/25.0.1/json"))
    Path("evidence/distributor.json").write_text(json.dumps(dict(inputs=hashes, matches=matches)))
    print(Counter((m["status"], m.get("urgency")) for m in matches))

if __name__ == "__main__" and "--ratings" in __import__("sys").argv:
    import concurrent.futures
    import re
    def rating(cve):
        if not re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,}", cve):
            raise ValueError(cve)
        year, number = cve.split("-")[1:]
        path = f"{year}/{number[:-3]}xxx/{cve}.json"
        try:
            with urllib.request.urlopen("https://raw.githubusercontent.com/CVEProject/cvelistV5/main/cves/" + path, timeout=12) as result:
                data = json.load(result)
            if data["cveMetadata"]["cveId"] != cve:
                raise ValueError("Unexpected record")
            containers = data["containers"]
            scores = [metric[k]["baseScore"] for source in [containers["cna"], *containers.get("adp", [])]
                      for metric in source.get("metrics", []) for k in metric if k.startswith("cvssV")
                      and "baseScore" in metric[k]]
            return cve, max(scores, default=None)
        except (OSError, KeyError, ValueError):
            return cve, None

    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        scores = dict(pool.map(rating, sorted({r["advisory"][7:] for r in matches if r["advisory"].startswith("DEBIAN-CVE-")})))
    Path("evidence/ratings.json").write_text(json.dumps(scores))
    print("Ratings", len(scores), "unknown", sum(n is None for n in scores.values()))
