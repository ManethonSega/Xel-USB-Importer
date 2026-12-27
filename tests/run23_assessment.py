"""Reconcile the verified offline image, its query and distributor evidence.

Usage: python tests/run23_assessment.py EVIDENCE_DIR RECEIPT_JSON OUTPUT_JSON
The input directory is the expanded distributor-comparison artifact. Check its
Actions digest first. A match is a review item, never a reachability verdict.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys


def load_evidence(directory, receipt):
    report, distro, scores = (json.loads((directory / (name + ".json")).read_bytes())
                              for name in ("run23-advisories", "distributor", "ratings"))
    for data in (report, distro):
        if (data["revision"], data["image"]) != (receipt["revision"], receipt["manifest"]["image_id"]):
            raise ValueError("Wrong revision or image")
    if report["status"] not in ("review required", "no advisory returned"):
        raise ValueError("Incomplete advisory check")
    asked = Counter((r["package"]["name"], r["version"], r["id"]) for r in report["matches"])
    compared = Counter((r["source"], r["version"], r["advisory"]) for r in distro["matches"])
    if asked != compared:
        raise ValueError("Distributor comparison changed the set of identifiers")
    expected = {ident.removeprefix("DEBIAN-") for _, _, ident in asked if ident.startswith("DEBIAN-CVE-")}
    if not isinstance(scores, dict) or set(scores) != expected:
        raise ValueError("Missing or unexpected CVE ratings")
    if any(v is not None and (type(v) not in (int, float) or not 0 <= v <= 10) for v in scores.values()):
        raise ValueError("Invalid CVSS score")
    return report, distro, scores


def libraries(directory):
    # A name can be shared by more than one owner. Retain all of them.
    owners = defaultdict(set)
    for line in (directory / "owners.txt").read_text().splitlines():
        package, path = line.split(" ", 1)
        owners[Path(path).name].add(package)
    linked, unmapped = defaultdict(set), set()
    name = None
    for line in (directory / "loader.txt").read_text().splitlines():
        if line.startswith("Program "):
            name = Path(line.split()[1]).name.split(".cpython-")[0]
        elif " => /" in line:
            if name is None:
                raise ValueError("Loader evidence without program")
            dll = Path(line.split(" => ")[1].split()[0]).name
            for package in owners[dll]:
                linked[package].add(name)
            if not owners[dll]:
                unmapped.add(dll)
    if "rsync" not in linked["libc6"] or "_sqlite3" not in linked["libsqlite3-0"]:
        raise ValueError("Missing tool or Python library evidence")
    return linked, sorted(unmapped)


def assess(directory, receipt):
    report, distro, scores = load_evidence(directory, receipt)
    linked, unmapped = libraries(directory)
    groups, counts = {}, Counter()
    for row in distro["matches"]:
        key, ident = row["source"], row["advisory"]
        score = scores.get(ident.removeprefix("DEBIAN-"))
        binaries = dict(row.get("binaries", []))
        group = groups.setdefault(key, dict(version=row["version"], binaries=binaries,
            loader={n: sorted(linked[n]) for n in binaries if linked[n]}, records=[]))
        if (group["version"], group["binaries"]) != (row["version"], binaries):
            raise ValueError("Different source versions or binary sets require separate review")
        group["records"].append([ident, row["status"], row.get("fixed"), score])
        counts[row["status"]] += 1
        counts["unknown score" if score is None else "score >= 7" if score >= 7 else "score < 7"] += 1
    return dict(revision=distro["revision"], image=distro["image"], query_versions=report["packages"],
                media_commits=report["media_commits"], source_hashes=distro["inputs"],
                evidence_sha256={f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                                 for f in sorted(directory.iterdir()) if f.is_file()},
                summary=dict(counts), unmapped_libraries=unmapped,
                columns=["identifier", "distributor_status", "fixed_version", "max_reported_cvss_base_or_null"],
                scope="Loader evidence covers tool manifest and Python standard shared modules. A load does not establish a call, and a missing load cannot exclude runtime loading or static code. See installation.md.",
                packages=groups)


if __name__ == "__main__":
    root, receipt_path, output = map(Path, sys.argv[1:])
    result = assess(root, json.loads(receipt_path.read_bytes()))
    with output.open("x") as handle:
        handle.write(json.dumps(result, indent=1) + "\n")
    print(result["summary"])
