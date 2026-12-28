"""Whole GUI journey with disposable images on the two native runners."""
from pathlib import Path
import json
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
from PIL import ImageGrab
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from xel_desktop.jobs import Workspace
from xel_desktop.ui import Desktop, PAGES
from xel_importer.raw_fixture import whole_disk

root = tk.Tk()
errors = []
root.report_callback_exception = lambda *exc:errors.append(exc)
platform = "windows" if sys.platform=="win32" else "linux"
root.geometry("+0+0")

def wait(condition):
    deadline = time.monotonic()+15
    while not condition():
        root.update()
        time.sleep(.025)
        assert time.monotonic()<deadline, "Window did not settle"
    root.update()
    assert not errors, errors

def screen(name):
    root.update()
    time.sleep(.25)
    root.update()
    x,y = root.winfo_rootx(),root.winfo_rooty()
    image = ImageGrab.grab((x,y,x+root.winfo_width(),y+root.winfo_height()))
    assert max(a[1]-a[0] for a in image.getextrema())>30, "Empty GUI capture"
    image.save(f"{platform}-{name}.png")

with tempfile.TemporaryDirectory() as td:
    folder = Path(td)
    w = Workspace(folder/"state")
    for title,fixture in (("Travel","fixture-a"),("Photos","fixture-b")):
        path = folder/(title+".raw")
        path.write_bytes(whole_disk(fixture))
        key = w.register(path)
        w.index(key)
        out = folder/title
        out.mkdir()
        job = w.submit(key,out)
    ui = Desktop(root,w,smoke=True)
    root.geometry("998x645+0+0" if platform=="windows" else "1140x720+0+0")
    wait(lambda:len(ui.snapshot)==2)
    assert len({ui.jobs.item(k,"values")[0] for k in ui.snapshot})==2
    screen("dashboard")
    ui.open(6)
    wait(lambda:len(ui.snapshot)==2)
    ui.jobs.selection_set(job)
    root.update()
    ui.controls["pause"].invoke()
    wait(lambda:ui.snapshot[job]["status"]=="paused")
    assert len([r for r in ui.snapshot.values() if r["status"]=="queued"])==1
    ui.controls["resume"].invoke()
    wait(lambda:ui.snapshot[job]["status"]=="queued")
    with patch("xel_desktop.ui.messagebox.askyesno",return_value=False):
        ui.controls["cancel"].invoke()
    assert w.job(job)["status"]=="queued"
    w.run(job)
    assert w.report(job)["status"]=="verified"
    cancelled = w.submit(key,out,"image")
    w.control(cancelled,"cancel")
    assert "No complete result confirmed" in w.report(cancelled)["meaning"]
    ui.chosen(key)
    root.update()
    with w.connect() as c:
        c.executemany("INSERT INTO entries(image,path,parent,volume,offset,inode,kind,size,deleted,problem) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      [(key,json.dumps([f"Photo {i:04d}.jpg"]),"[]",1,0,i,"file",2400000,0,"") for i in range(260)])
    ui.find()
    first = list(ui.rows)[-1]
    ui.tree.selection_set(first)
    ui.next.invoke()
    root.update()
    assert first in ui.basket and ui.next.instate(["disabled"])
    ui.tree.selection_set(list(ui.rows)[0])
    ui.prev.invoke()
    root.update()
    assert first in ui.tree.selection() and len(ui.basket)==2
    ui.tree.see(first)
    screen("selection")
    ui.search.set("Photo 0259")
    ui.find()
    wait(lambda:len(ui.rows)==1)
    assert len(ui.basket)==2
    ui.category_view(0)
    assert len(ui.basket)==2
    ui.dark.set(True)
    ui.theme()
    ui.open(7)
    wait(lambda:len(ui.snapshot)==3)
    ui.jobs.selection_set(cancelled)
    root.update()
    assert not ui.controls["resume"].instate(["!disabled"])
    assert "No complete result confirmed" in ui.detail.cget("text")
    screen("history")
    for i in range(len(PAGES)):
        ui.open(i)
        root.update()
    assert not errors, errors
    root.destroy()
    ui.pool.shutdown()
    print("PASS grouped desktop navigation, transfer, selection and verification journey")

