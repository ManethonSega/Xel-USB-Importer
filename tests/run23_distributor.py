"""Reconcile the archived version query with public distributor records on the build host."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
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
                row.update(status="manual review",ecosystem=group["ecosystem"])
            rows.append(row)
    if len(rows) != index["match_rows"]:
        raise ValueError("Incomplete comparison")
    return rows


def grouped(report, image, revision):
    if (report.get("status") not in {"review required","no advisory returned"} or
        report.get("image")!=image or report.get("revision")!=revision):
        raise ValueError("Unbound or incomplete release query")
    results = {}
    for item in report["matches"]:
        p=item["package"]
        key=(p["ecosystem"],p["name"],item["version"])
        results.setdefault(key,[]).append(item["id"])
    return dict(match_rows=len(report["matches"]),
                results=[dict(ecosystem=e,package=p,version=v,ids=ids) for (e,p,v),ids in sorted(results.items())])


if __name__ == "__main__":
    hashes = {}
    def fetch(url):
        with urllib.request.urlopen(url, timeout=100) as response:
            data = response.read()
        hashes[url] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    report=json.loads(Path("evidence/run23-advisories.json").read_bytes())
    index=grouped(report,sys.argv[1],sys.argv[2])
    Path("evidence/version-index.json").write_text(json.dumps(index))
    matches = compare(index,Path("evidence/packages.tsv").read_text(),
                      fetch("https://security-tracker.debian.org/tracker/data/json"),
                      fetch("https://pypi.org/pypi/pip/25.0.1/json") if any(
                          r["package"]=="pip" and r["version"]=="25.0.1" for r in index["results"]) else {})
    Path("evidence/distributor.json").write_text(json.dumps(dict(inputs=hashes, image=sys.argv[1], revision=sys.argv[2], matches=matches)))
    print(Counter((m["status"], m.get("urgency")) for m in matches))

if __name__ == "__main__":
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
