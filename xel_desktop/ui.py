"""One native-window interface for the Windows and Linux desktop candidates."""
import concurrent.futures
import csv
import json
from pathlib import Path
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from .jobs import Workspace
from .runtime import start_worker

class Desktop:
    def __init__(self,root,workspace,*,smoke=False):
        self.root=root;self.w=workspace;self.image=None;self.parent=();self.category=0;self.after=0
        self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.pending=None
        self.root.title("Xel USB Importer | Desktop development")
        self.root.geometry("1120x735");self.root.minsize(840,590)
        style=ttk.Style(root)
        style.configure("Title.TLabel",font=("TkDefaultFont",17,"bold"))
        style.configure("Treeview",rowheight=27)
        outer=ttk.Frame(root,padding=16);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="Xel USB Importer",style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer,text="Desktop development build · Saved images and approved protected sources").pack(anchor="w",pady=(2,10))
        bar=ttk.Frame(outer);bar.pack(fill="x")
        ttk.Button(bar,text="Add saved raw image",command=self.add).pack(side="left")
        self.images=ttk.Combobox(bar,state="readonly",width=58)
        self.images.pack(side="left",padx=8,fill="x",expand=True)
        self.images.bind("<<ComboboxSelected>>",lambda _:self.select_image())
        ttk.Button(bar,text="Index image",command=self.index).pack(side="left")
        ttk.Button(bar,text="Protected USB",command=self.usb).pack(side="left",padx=(4,0))
        self.status=tk.StringVar(value="Choose a disposable test image to begin.")
        ttk.Label(outer,textvariable=self.status,wraplength=950).pack(anchor="w",pady=8)
        nav=ttk.Frame(outer);nav.pack(fill="x")
        for label,cb in [("Folders",lambda:self.set_view(0)),("Deleted records",lambda:self.set_view(1)),
                         ("Signature search",self.scan),("Up",self.up),("Next page",self.next)]:
            ttk.Button(nav,text=label,command=cb).pack(side="left",padx=(0,4))
        self.search=tk.StringVar()
        ttk.Entry(nav,textvariable=self.search,width=20).pack(side="left",padx=8,fill="x",expand=True)
        ttk.Button(nav,text="Find paths",command=self.find).pack(side="left")
        self.location=tk.StringVar(value="/")
        ttk.Label(outer,textvariable=self.location).pack(anchor="w",pady=5)
        body=ttk.Frame(outer);body.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(body,columns=("name","kind","bytes","note"),show="headings",selectmode="extended")
        for col,name,w in [("name","Name / path",330),("kind","Type",92),("bytes","Bytes",100),("note","Review",330)]:
            self.tree.heading(col,text=name);self.tree.column(col,width=w)
        self.tree.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(body,orient="vertical",command=self.tree.yview);scroll.pack(side="right",fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<Double-1>",lambda _:self.enter())
        actions=ttk.Frame(outer);actions.pack(fill="x",pady=(8,8))
        for label,fn in [("Import all files",lambda:self.submit("files",False)),
                         ("Export selection",lambda:self.submit({0:"files",1:"deleted",2:"signature"}[self.category],True)),
                         ("Create complete disk image",lambda:self.submit("image",False)),("Schedule scan",lambda:self.submit("scan",False))]:
            ttk.Button(actions,text=label,command=fn).pack(side="left",padx=(0,6))
        ttk.Label(actions,text="Delay (minutes)").pack(side="left",padx=(8,4))
        self.delay=tk.StringVar(value="0");ttk.Spinbox(actions,from_=0,to=1440,width=6,textvariable=self.delay).pack(side="left")
        ttk.Separator(outer).pack(fill="x",pady=5)
        ttk.Label(outer,text="Jobs and reports",font=("TkDefaultFont",12,"bold")).pack(anchor="w")
        self.jobs=ttk.Treeview(outer,columns=("status","mode","counts","message"),height=5,show="headings")
        for col,title,w in [("status","Status",110),("mode","Operation",100),("counts","Entries",245),("message","Details",460)]:
            self.jobs.heading(col,text=title);self.jobs.column(col,width=w)
        self.jobs.pack(fill="x")
        controls=ttk.Frame(outer);controls.pack(fill="x",pady=6)
        for label,cb in [("Pause",lambda:self.control("pause")),("Continue",lambda:self.control("resume")),
                          ("Cancel",lambda:self.control("cancel")),("Save report",self.report)]:
            ttk.Button(controls,text=label,command=cb).pack(side="left",padx=(0,6))
        self.rows={}
        self.refresh_images()
        if not smoke:
            start_worker(self.w,"--coordinator")
            self.tick()

    def safe(self,fn):
        try:return fn()
        except Exception as exc:messagebox.showerror("Xel",str(exc),parent=self.root)

    def async_work(self,label,fn,done):
        if self.pending:
            self.status.set("Wait for the current inventory task.")
            return
        self.status.set(label);self.pending=self.pool.submit(fn)
        def poll():
            if not self.pending.done():
                self.root.after(150,poll);return
            result=self.pending;self.pending=None
            try:done(result.result())
            except Exception as exc:self.status.set("Incomplete: "+str(exc))
        self.root.after(150,poll)

    def refresh_images(self,new=None):
        with self.w.connect() as c:
            self.registered=list(c.execute("SELECT * FROM images ORDER BY rowid"))
        self.images["values"]=[Path(r["path"]).name+"  ("+r["status"]+")" for r in self.registered]
        if new:
            self.images.current(next(i for i,r in enumerate(self.registered) if r["id"]==new))
            self.select_image()

    def add(self):
        path=filedialog.askopenfilename(parent=self.root,title="Select a saved raw image")
        if path:
            self.async_work("Hashing and registering the image…",lambda:self.w.register(path),self.refresh_images)

    def select_image(self):
        index=self.images.current()
        if index>=0:
            self.image=self.registered[index]["id"]
            self.status.set("Source registered. Index it to browse folders.")
            self.set_view(0)

    def index(self):
        if not self.image:return
        key=self.image
        self.async_work("Reading filesystem inventory…",lambda:self.w.index(key),
                        lambda _: (self.refresh_images(key),self.status.set("Inventory ready")))

    def scan(self):
        if not self.image:return
        key=self.image
        self.async_work("Searching contiguous signatures…",lambda:self.w.scan_signatures(key),
                        lambda _:(self.refresh_images(key),self.set_view(2),
                                  self.status.set("Signature candidates: completeness and original names unknown.")))

    def usb(self):
        from .live import list_sources, ClientSession, release_source
        target=self.w.state/"device-authority.json"
        if not target.exists():
            value=simpledialog.askstring("Connect device authority", "Enter the local connection receipt from the separately installed device authority. This does not grant administrator access.",show="*",parent=self.root)
            if not value:return
            def configure():
                receipt=json.loads(value)
                session=ClientSession(receipt)
                try:session.request({"op":"list"})
                finally:session.close()
                with open(target,"x",encoding="ascii") as f:json.dump(receipt,f)
            try:configure()
            except Exception as exc:messagebox.showerror("Xel",str(exc),parent=self.root);return
        def display(rows):
            if not rows:
                self.status.set("No approved and verified read-only source is available.");return
            dialog=tk.Toplevel(self.root);dialog.title("Verified read-only sources");dialog.transient(self.root)
            ttk.Label(dialog,text="Select an approved protected source to register. Earlier changes before protection are unknown.",wraplength=550).pack(padx=12,pady=8)
            listing=tk.Listbox(dialog,width=75,height=min(10,len(rows)),exportselection=False)
            for row in rows:listing.insert("end",f"{row['label']} | {row['length']:,} bytes | Read-only verified")
            listing.pack(padx=12,pady=8);listing.selection_set(0)
            def choose():
                if not listing.curselection():return
                key=rows[listing.curselection()[0]]["key"]
                dialog.destroy()
                self.async_work("Verifying the complete protected baseline…",lambda:self.w.register_live(key),self.refresh_images)
            def release():
                if not listing.curselection():return
                key=rows[listing.curselection()[0]]["key"]
                with self.w.connect() as c:
                    active=c.execute("SELECT 1 FROM jobs JOIN live_sources ON jobs.image=live_sources.image WHERE source_key=? AND jobs.status IN ('queued','running','waiting-source') LIMIT 1",(key,)).fetchone()
                if active:
                    messagebox.showwarning("Xel","Pause or cancel the source's active jobs before release.",parent=dialog);return
                try:release_source(self.w.state,key)
                except Exception as exc:messagebox.showerror("Xel",str(exc),parent=dialog);return
                dialog.destroy();self.status.set("Xel released its source handle. Use the operating system's safe removal action. Read-only protection is not cleared.")
            buttons=ttk.Frame(dialog);buttons.pack(pady=8)
            ttk.Button(buttons,text="Register source",command=choose).pack(side="left",padx=4)
            ttk.Button(buttons,text="Release Xel access",command=release).pack(side="left",padx=4)
        self.async_work("Checking approved read-only sources…",lambda:list_sources(self.w.state),display)

    def set_view(self,category):
        self.category=category;self.parent=();self.after=0;self.search.set("");self.show()
        if category==1:self.status.set("Deleted records are candidates. Exported bytes do not prove original contents survived.")

    def show(self):
        self.tree.delete(*self.tree.get_children());self.rows={}
        self.location.set("/"+"/".join(self.parent))
        if not self.image or self.w.image(self.image)["status"]!="indexed":return
        for row in self.w.page(self.image,self.parent,self.search.get(),self.after,self.category):
            rid=str(row["id"]);self.rows[rid]=row
            name="/".join(json.loads(row["path"])) if self.search.get() or self.category else json.loads(row["path"])[-1]
            self.tree.insert("","end",iid=rid,values=(name,row["kind"],row["size"],row["problem"]))
    def enter(self):
        if self.category or len(self.tree.selection())!=1:return
        row=self.rows[self.tree.selection()[0]]
        if row["kind"]=="dir":
            self.parent=tuple(json.loads(row["path"]));self.after=0;self.search.set("");self.show()
    def up(self):
        self.parent=self.parent[:-1];self.after=0;self.show()
    def next(self):
        if self.rows:self.after=max(map(int,self.rows));self.show()
    def find(self):
        self.after=0;self.show()
    def submit(self,mode,selected):
        if not self.image:return
        sel=tuple(map(int,self.tree.selection())) if selected else ()
        if selected and not sel:return
        target=filedialog.askdirectory(parent=self.root,title="Choose a private destination outside the source")
        if not target:return
        def submit():
            delay=int(self.delay.get())
            if not 0<=delay<=1440:raise ValueError("Invalid delay")
            job=self.w.submit(self.image,target,mode,sel,time.time()+delay*60)
            self.status.set("Queued "+job)
            start_worker(self.w,"--coordinator")
        self.safe(submit)
    def control(self,action):
        for key in self.jobs.selection():self.safe(lambda:self.w.control(key,action))
        if action=="resume":start_worker(self.w,"--coordinator")
    def tick(self):
        selection=self.jobs.selection()
        with self.w.connect() as c:
            rows=list(c.execute("SELECT * FROM jobs ORDER BY rowid DESC LIMIT 100"))
        self.jobs.delete(*self.jobs.get_children())
        for row in rows:
            self.jobs.insert("","end",iid=row["id"],values=(row["status"],row["mode"],json.dumps(self.w.status(row["id"])),row["message"]))
        self.jobs.selection_set([key for key in selection if self.jobs.exists(key)])
        self.root.after(1000,self.tick)
    def report(self):
        sel=self.jobs.selection()
        if len(sel)!=1:return
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".json",
                                          filetypes=[("JSON report","*.json"),("CSV entries","*.csv")])
        if not path:return
        def write():
            with open(path,"x",encoding="utf-8",newline="") as out:
                if path.lower().endswith(".csv"):
                    writer=csv.writer(out);writer.writerow(["path","kind","bytes","status","sha256","note"])
                    with self.w.connect() as c:
                        for r in c.execute("SELECT path,kind,size,status,digest,problem FROM items WHERE job=? ORDER BY ordinal",sel):
                            writer.writerow(list(r))
                else:json.dump(self.w.report(sel[0]),out,indent=2)
        self.safe(write)
