"""Build host only. Check public upstream releases, never send a project SBOM."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import urllib.request


def queries(sbom, sources):
    public=set()
    for item in sbom["components"]:
        purl=item.get("purl","")
        if purl.startswith("pkg:pypi/"):
            ecosystem="PyPI"
        elif purl.startswith("pkg:cargo/") and item["type"]=="library":
            ecosystem="crates.io"
        else:
            continue
        if item["name"].lower().startswith(("xel","unearth")):
            continue
        public.add((ecosystem,item["name"],item["version"]))
    for line in sources.splitlines():
        name,version=line.split("\t")
        public.add(("Debian:12",name,version))
    if {r[0] for r in public}!={"Debian:12","PyPI","crates.io"}:
        raise ValueError("Missing package ecosystem in build inventory")
    return [dict(package=dict(ecosystem=e,name=n),version=v) for e,n,v in sorted(public)]


def lookup(batch):
    request=urllib.request.Request("https://api.osv.dev/v1/querybatch",
        json.dumps({"queries":batch}).encode(),{"Content-Type":"application/json"})
    with urllib.request.urlopen(request,timeout=30) as response:
        return json.load(response)["results"]


def check(items,fetch=lookup):
    results=[]
    for start in range(0,len(items),100):
        batch=items[start:start+100]
        while batch:
            response=fetch(batch)
            if len(response)!=len(batch):raise ValueError("Incomplete OSV response")
            more=[]
            for query,result in zip(batch,response):
                if not isinstance(result,dict):raise ValueError("Invalid OSV result")
                for advisory in result.get("vulns",[]):
                    results.append(dict(package=query["package"],version=query["version"],id=advisory["id"]))
                if result.get("next_page_token"):
                    more.append(dict(query,page_token=result["next_page_token"]))
            batch=more
    return results


def main(archive,output):
    manifest=json.loads(Path(archive+".manifest.json").read_bytes())
    raw=Path(archive+".inventory.txt").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest["dependency_inventory_sha256"]:
        raise ValueError("Untrusted inventory")
    sbom=json.loads(raw.split(b"=== CycloneDX SBOM ===\n",1)[1])
    sources=subprocess.check_output(["docker","run","--rm","--network=none","--pull=never",
        "--cap-drop=ALL","--read-only","--entrypoint","dpkg-query",manifest["image_id"],
        "-W","-f=${source:Package}\\t${source:Version}\\n"],text=True)
    items=queries(sbom,sources)
    report=dict(image=manifest["image_id"],revision=manifest["source_revision"],packages=len(items),
                status="incomplete",scope="Public Debian source, Python distributions and Cargo lock entries. Reachability needs review.")
    try:
        report["matches"]=check(items)
        report["status"]="review required" if report["matches"] else "no advisory returned"
    finally:
        Path(output).write_text(json.dumps(report,indent=2)+"\n")
        print("Run 23 advisory inventory",report["status"],len(items),"versions",flush=True)
    for row in report["matches"]:
        print(row["package"]["name"],row["version"],row["id"])


if __name__=="__main__":main(*sys.argv[1:])
