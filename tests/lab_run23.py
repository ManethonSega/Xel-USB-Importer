"""Known two-volume disk for the isolated C and D+ browser supervisors."""
import base64
import hashlib
import struct
import time

from xel_importer import raw_fixture as fat

OFFSET=134*1024**2
TAIL=b"%PDF-1.4\nrun23 independent tail reference\n%%EOF"


def disk():
    payload=bytearray(136*1024**2)
    first=fat.whole_disk("fixture-a")
    payload[:len(first)]=first
    second=bytearray(fat.whole_disk("fixture-b"))
    start=128*1024**2+fat.START*512
    struct.pack_into("<B3sB3sII",payload,462,0,b"\0\x02\0",6,b"\xfe\xff\xff",start//512,fat.PART_SECTORS)
    struct.pack_into("<I",second,fat.START*512+28,start//512)
    second[fat.cluster(2)+64:fat.cluster(2)+69]=b"OTHER"
    second[fat.ROOT+64:fat.ROOT+96]=bytes(32)
    payload[start:start+fat.PART_SECTORS*512]=second[fat.START*512:(fat.START+fat.PART_SECTORS)*512]
    payload[OFFSET:OFFSET+len(TAIL)]=TAIL
    return bytes(payload)


def tree(root):
    files={str(p.relative_to(root)):p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert files=={"volume-01/DOCS/HELLO.TXT":b"Saved on fixture-a\n",
                   "volume-02/DOCS/OTHER.TXT":b"Saved on fixture-b\n"},list(files)
    for i in ("01","02"):
        assert (root/("volume-"+i)/"EMPTY").is_dir()


def wizard(page,origin,mode):
    from browser_smoke import navigate
    from playwright.sync_api import expect
    navigate(page,"setup-panel")
    expect(page.locator("#setup-steps button")).to_have_count(6,timeout=30000)
    for i in range(6):
        button=page.locator("#setup-steps button").nth(i)
        button.click()
        expect(page.locator("#setup-title")).to_have_text(button.inner_text().strip())
    response=page.request.get(origin+"/api/diagnostics")
    assert response.ok
    data=response.json()
    assert data["mode"]==mode and data["transport"]=="https"
    assert data["state_storage"]["private"] and data["destinations"]["available"]>=1
    assert data["setup_steps"][0]["status"]=="Blocked"
    assert data["source_access"]["physical_protection"]=="unverified"
    print("PASS: setup guide, scoped share, private state and explicit unknown physical protection",mode,
          data["resources"],data["tool_integrity"],flush=True)


def navigate_source(page,evidence):
    from browser_smoke import capture_panel
    from playwright.sync_api import expect
    page.locator("#source-view").select_option("folder")
    listing=page.locator("#selection")
    expect(listing.locator("input")).to_have_count(2)
    listing.get_by_role("button",name="Open volume-02",exact=True).click()
    expect(listing).not_to_contain_text("OTHER.TXT")
    listing.locator("button").filter(has_text="Open").first.click()
    expect(listing).to_contain_text("OTHER.TXT")
    expect(listing).to_contain_text("19 B")
    capture_panel(page,"#import-panel",evidence/"run23-connected.png")
    page.locator("#source-up").click()
    page.locator("#source-path button").first.click()
    expect(page.locator("#source-up")).to_be_disabled()
    page.locator("#source-view").select_option("all")


def navigate_image(page,evidence):
    from browser_smoke import capture_panel
    from playwright.sync_api import expect
    view=page.locator("#file-view")
    view.select_option("folder")
    groups=page.locator("#result-groups")
    entries=page.locator("#recovery-entries")
    groups.get_by_role("button",name="volume-02",exact=True).click()
    expect(entries).not_to_contain_text("OTHER.TXT")
    groups.get_by_role("button",name="DOCS",exact=True).click()
    expect(entries).to_contain_text("OTHER.TXT")
    expect(entries).not_to_contain_text("HELLO.TXT")
    view.select_option("folder-grid")
    expect(entries).to_contain_text("19 B")
    capture_panel(page,"#image-detail-panel",evidence/"run23-saved.png")
    groups.get_by_role("button",name="Up one level",exact=True).click()
    page.locator("#image-path").get_by_role("button",name="Image root",exact=True).click()
    view.select_option("list")
    expect(entries).to_contain_text("HELLO.TXT")
    expect(entries).to_contain_text("OTHER.TXT")
    print("PASS: saved image folder, tiles, up, root and both volume paths",flush=True)


def wait_chain(page,origin,key):
    for _ in range(480):
        parent=page.request.get(origin+"/api/archive-jobs/"+key).json()
        image=parent["image"]
        assert image["chain"]=="metadata" and parent["acquisition_release_recorded"]
        if image["chain_job"]:
            child=page.request.get(origin+"/api/archive-jobs/"+image["chain_job"]).json()
            if child["state"] not in ("queued","running"):
                assert child["state"]=="completed" and child["parent_job"]==key,child["detail"]
                assert child["acquisition_job"]==key and child["acquisition_release_recorded"]
                print("PASS: verified whole image, confirmed source release and linked metadata recovery",flush=True)
                break
        elif image["chain_state"]!="ready":raise AssertionError(image["chain_state"])
        time.sleep(.25)
    else:raise AssertionError("Recovery chain timed out")


def verify(page,origin,key,headers):
    url=origin+"/api/images/"+key
    print("CHECK: detached image inspection",flush=True)
    before=page.request.get(url+"/inspect",timeout=90000)
    assert before.ok,before.text()
    assert any(e["path"][-1]=="OTHER.TXT" for e in before.json()["entries"]),before.json()["note"]
    response=page.request.post(url+"/verify-job",headers=headers)
    assert response.status==202,response.text()
    job=response.json()["job"]
    for _ in range(720):
        report=page.request.get(origin+"/api/archive-jobs/"+job).json()
        if report["state"] not in ("queued","running"):
            assert report["state"]=="completed" and "map matches" in report["detail"],report
            print("PASS: detached queued image verification",flush=True)
            return
        time.sleep(.25)
    raise RuntimeError("Queued image verification stalled")


def search(page,origin,key,headers):
    url=origin+"/api/images/"+key
    print("CHECK: detached signature search",flush=True)
    for attempt in range(720):
        res=page.request.post(url+"/search/"+("start" if not attempt else "status"),headers=headers,data={})
        assert res.ok,res.text()
        state=res.json()
        assert not state["error"],state["error"]
        if not state["running"]:
            break
        time.sleep(.25)
    assert state["offset"]==state["size"]==136*1024**2
    tail,=[e for e in state["entries"] if e["offset"]==OFFSET]
    preview=page.request.post(url+"/preview",headers=headers,data={"mode":"carve","entry":tail["id"],"offset":0})
    assert preview.ok and base64.b64decode(preview.json()["data"])==TAIL
    catalog=page.request.get(url+"/catalog?reconstructed=true",timeout=60000)
    assert catalog.ok and any(e["id"]==tail["id"] for e in catalog.json()["entries"]),catalog.text()[:300]
    source=page.request.get(url+"/inspect",timeout=60000)
    assert source.ok,source.text()
    selected,=[e for e in source.json()["entries"] if e["path"][-1]=="OTHER.TXT"]
    for mode,item in (("extract",selected),("carve",tail)):
        print("CHECK: exporting one selected",mode,flush=True)
        result=page.request.post(url+"/recover",headers=headers,data={
            "root":"root","parts":[],"name":"run23-"+mode,"mode":mode,
            "selection":[item["id"]]},timeout=60000)
        assert result.status==202,result.text()
        child=result.json()["job"]
        for _ in range(720):
            report=page.request.get(origin+"/api/archive-jobs/"+child).json()
            if report["state"] not in ("queued","running"):
                assert report["state"]=="completed" and report["acquisition_job"]==key,report
                break
            time.sleep(.25)
        else:
            raise RuntimeError("Selected saved-image export stalled")
    print("PASS: saved 136 MiB acquisition, matching signature bytes at",OFFSET,hashlib.sha256(TAIL).hexdigest(),flush=True)


def verify_exports(share):
    files=[p for p in (share/"run23-extract").rglob("*") if p.is_file()]
    assert files==[share/"run23-extract"/"volume-02"/"DOCS"/"OTHER.TXT"],files
    assert files[0].read_bytes()==b"Saved on fixture-b\n"
    carved,=[p for p in (share/"run23-carve").rglob("*") if p.is_file()]
    assert carved.read_bytes()==TAIL
    print("PASS: independent CIFS comparison of selected extraction and recovered PDF signature",flush=True)
