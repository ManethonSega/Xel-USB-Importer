"""Shared, unprivileged Windows and Linux user interface."""
import concurrent.futures
import csv
import json
import os
from pathlib import Path
import time
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .runtime import start_worker

PAGES = ("Dashboard", "Connected drives", "Import files", "Create disk image",
         "Recover files", "Image library", "Transfers", "History and reports", "Settings")
MODES = dict(files="Import", image="Disk image", deleted="Deleted files",
             signature="Deep recovery", scan="Scan")


def size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:,.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1000


class Desktop:
    def __init__(self, root, workspace, *, smoke=False):
        self.root, self.w, self.smoke = root, workspace, smoke
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        self.pending = self.image = self.page = None
        self.baskets, self.samples, self.links = {}, {}, {}
        self.delay = tk.StringVar(value="0")
        self.status = tk.StringVar(value="Development build   •   Use disposable test media only.")
        self.dark = tk.BooleanVar(value=(workspace.state/"dark").is_dir())
        self.large = tk.BooleanVar(value=(workspace.state/"large").is_dir())
        self.style = ttk.Style(root)
        self.filter = ""
        self.style.theme_use("clam")
        root.geometry(f"{min(1160,root.winfo_screenwidth()-32)}x{min(740,root.winfo_screenheight()-108)}")
        root.minsize(890, 620)
        root.title("Xel USB Importer   |   Portable preview" if getattr(sys,"xel_portable",False) else "Xel USB Importer   |   Development")
        self.nav = tk.Frame(root, bg="#103135")
        self.nav.pack(side="left", fill="y")
        tk.Label(self.nav, text="Xel   /   USB", bg="#103135", fg="#86ebd4",
                 font=("TkDefaultFont", 17, "bold")).pack(anchor="w", padx=19, pady=26)
        for i, title in enumerate(PAGES):
            def go(event=None, n=i):
                self.open(n)
            link = tk.Button(self.nav, text=title, command=go, anchor="w", relief="flat",
                             borderwidth=0, padx=14, pady=9, fg="white", highlightthickness=2,
                             activebackground="#19665e", activeforeground="white",
                             highlightbackground="#103135", highlightcolor="#83ffe3")
            link.pack(fill="x", padx=7, pady=(12 if i in (2, 6) else 1, 0))
            link.bind("<Return>", go)
            root.bind(f"<Alt-Key-{i+1}>", go)
            self.links[i] = link
        main = ttk.Frame(root, padding=(22, 16))
        main.pack(fill="both", expand=True)
        self.heading = ttk.Label(main, style="Title.TLabel")
        self.heading.pack(anchor="w", pady=(0, 10))
        self.foot = ttk.Label(main, textvariable=self.status, wraplength=640)
        self.foot.pack(side="bottom", anchor="w", pady=(10, 0))
        self.body = ttk.Frame(main)
        self.body.pack(fill="both", expand=True)
        self.theme()
        self.open(0)
        if not smoke:
            start_worker(self.w, "--coordinator")
            self.tick()

    def theme(self):
        bg, ink, field = ("#172629", "#effffc", "#203739") if self.dark.get() else (
            "#f3f8f7", "#123636", "#ffffff")
        n = 12 if self.large.get() else 10
        s = self.style
        s.configure(".", font=("TkDefaultFont", n), background=bg, foreground=ink)
        s.configure("Title.TLabel", font=("TkDefaultFont", n+10, "bold"))
        s.configure("Sub.TLabel", font=("TkDefaultFont", n+2, "bold"))
        s.configure("Treeview", background=field, fieldbackground=field,
                    foreground=ink, rowheight=n*3+4)
        s.configure("Treeview.Heading", background=bg, foreground=ink, padding=6)
        for name in ("Treeview", "TEntry", "TSpinbox", "TCombobox"):
            s.configure(name, fieldbackground=field, foreground=ink, insertcolor=ink)
            s.map(name, background=[("selected", "#076c62")],
                  foreground=[("selected", "white"), ("readonly", ink)],
                  fieldbackground=[("readonly", field)])
        for name, normal, color in (("TButton", field, ink), ("Go.TButton", "#00695e", "white")):
            s.configure(name, background=normal, foreground=color, padding=(9, 7), width=-1)
            s.map(name, background=[("disabled", bg), ("active", "#105c58")],
                  foreground=[("disabled", "#839594"), ("active", "white")])
        s.map("TCheckbutton", background=[("active", bg)])
        s.configure("Horizontal.TProgressbar", background="#018575", troughcolor=field)
        for link in self.links.values():
            link.configure(font=("TkDefaultFont", n))

    def bar(self):
        bar = ttk.Frame(self.body)
        bar.pack(fill="x", pady=4)
        return bar

    def note(self, text, strong=False):
        w = ttk.Label(self.body, text=text, style="Sub.TLabel" if strong else "TLabel",
                      wraplength=620, justify="left")
        w.pack(anchor="w", pady=5)
        return w

    def button(self, bar, label, fn, primary=False):
        b = ttk.Button(bar, text=label, command=fn, style="Go.TButton" if primary else "TButton")
        b.pack(side="left", padx=(0, 6))
        return b

    def table(self, columns, multi=False):
        box = ttk.Frame(self.body)
        box.pack(fill="both", expand=True, pady=6)
        tree = ttk.Treeview(box, columns=list(columns), show="headings", height=3,
                            selectmode="extended" if multi else "browse")
        for col, width in columns.items():
            tree.heading(col, text=col, anchor="w")
            tree.column(col, width=width, minwidth=width, anchor="w")
        for direction, side, fill in (("x", "bottom", "x"), ("y", "right", "y")):
            scroll = ttk.Scrollbar(box, orient="horizontal" if direction=="x" else "vertical",
                                   command=getattr(tree, direction+"view"))
            scroll.pack(side=side, fill=fill)
            tree[direction+"scrollcommand"] = scroll.set
        tree.pack(fill="both", expand=True)
        return tree

    def work(self, label, fn, done):
        if self.pending:
            self.status.set("Please wait for the current task to finish.")
            return
        self.status.set(label)
        self.pending = self.pool.submit(fn)
        def poll():
            if not self.pending.done():
                self.root.after(100, poll)
                return
            result, self.pending = self.pending, None
            try:
                self.status.set("Ready")
                done(result.result())
            except Exception as exc:
                self.status.set("Could not finish. " + str(exc)[:280])
        self.root.after(100, poll)

    def open(self, n):
        if self.page in (2, 4) and hasattr(self, "tree") and self.tree.winfo_exists():
            self.remember()
        self.page, self.offset = n, 0
        self.heading.configure(text=PAGES[n])
        for i, link in self.links.items():
            link.configure(bg="#12675e" if n==i else "#103135")
        for child in self.body.winfo_children():
            child.destroy()
        if n in (0, 6, 7):
            self.transfers()
        elif n == 1:
            self.drives()
        elif n == 8:
            self.settings()
        else:
            self.source_page()

    def settings(self):
        self.note("Display", True)
        def save(key, variable):
            path = self.w.state/key
            try:
                if variable.get():
                    path.mkdir(exist_ok=True)
                elif path.is_dir():
                    path.rmdir()
            except OSError as exc:
                self.status.set(str(exc))
            self.theme()
        for key, label, var in (("dark", "Dark mode", self.dark), ("large", "Larger text", self.large)):
            ttk.Checkbutton(self.body, text=label, variable=var,
                            command=lambda k=key,v=var:save(k,v)).pack(anchor="w", pady=6)
        self.note("Keyboard", True)
        self.note("Alt + 1 through 9 opens each section. Tab moves between controls. "
                  "Enter opens a folder. Backspace goes up. Hold Ctrl or Shift to select more files.")
        self.note("Drive protection", True)
        self.note("Use XelSetup from the verified package to install, enable or disable protection. "
                  "Keep this app running as a normal user. Pair it using the private setup receipt.")
        self.button(self.bar(), "Connected drives", lambda:self.open(1), True)
        self.note("Local diagnostics", True)
        self.note("Workspace  •  "+str(self.w.state)+"\n"+self.pair_status()+
                  "\nSee History and reports for transfer errors and verification details.")

    def pair_status(self):
        return ("Pairing saved. Refresh drives to verify availability." if
                (self.w.state/"device-authority.json").exists() else "No pairing saved.")

    def drives(self):
        self.note("Only approved drives with verified read-only access appear here. "
                  "Changes made before protection began are unknown.")
        self.note(self.pair_status())
        bar = self.bar()
        self.button(bar, "Refresh drives", self.refresh_drives, True)
        self.button(bar, "Pair with USB service", self.pair)
        self.devices = self.table({"Drive":165,"Capacity":95,"Protection":150,"Protected since":170,"Identity":150})
        self.device_rows = {}
        bar = self.bar()
        self.button(bar, "Use selected drive", lambda:self.device(False), True)
        self.button(bar, "Release Xel access", lambda:self.device(True))
        if (self.w.state/"device-authority.json").exists():
            self.refresh_drives()
        else:
            self.status.set("USB tools contains the optional XelSetup. Approve only disposable drives."
                            if getattr(sys,"xel_portable",False) else "Open XelSetup to approve disposable drives first.")

    def pair(self):
        from .live import ClientSession
        path = self.w.state/"device-authority.json"
        if path.exists():
            self.status.set("Already paired. Use Refresh drives to reconnect.")
            return
        value = simpledialog.askstring("Pair USB service", "Paste the private receipt from XelSetup.",
                                       show="*", parent=self.root)
        if not value:
            return
        def configure():
            receipt = json.loads(value)
            session = ClientSession(receipt)
            try:
                session.request({"op":"list"})
            finally:
                session.close()
            with os.fdopen(os.open(path, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600),"w") as f:
                json.dump(receipt, f)
        self.work("Checking service…", configure, lambda _:self.open(1))

    def refresh_drives(self):
        from .live import list_sources
        widget = self.devices
        widget.delete(*widget.get_children())
        def render(rows):
            if not widget.winfo_exists():
                return
            self.device_rows = {r["key"]:r for r in rows}
            for key, r in self.device_rows.items():
                widget.insert("", "end", iid=key, values=(r["label"], size(r["length"]),
                                                          "Read-only verified", time.strftime("%d %b %Y %H:%M",time.localtime(r["protected_since"])), key[:16]))
            self.status.set("Choose a drive." if rows else "No approved read-only drives found.")
        self.work("Checking approved drives…", lambda:list_sources(self.w.state), render)

    def device(self, release):
        if not self.devices.selection():
            self.status.set("Select a drive first.")
            return
        key = self.devices.selection()[0]
        if not release:
            self.work("Reading the entire source to confirm its identity…",
                      lambda:self.w.register_live(key), self.chosen)
            return
        def close():
            from .live import release_source
            with self.w.connect() as c:
                if c.execute("""SELECT 1 FROM jobs JOIN live_sources ON jobs.image=live_sources.image
                    WHERE source_key=? AND jobs.status IN ('queued','running','waiting-source')""",
                    (key,)).fetchone():
                    raise ValueError("Pause or cancel this drive's transfers before release.")
            release_source(self.w.state,key)
        def finished(_):
            if self.page==1:
                self.devices.delete(*self.devices.get_children())
            self.status.set("Xel released access. Use safe removal in your operating system. Protection remains on.")
        self.work("Releasing access…", close, finished)

    def chosen(self, key):
        self.image = key
        self.open(self.page if self.page in (2,3,4) else 2)

    def sample(self):
        def prepare():
            from xel_importer.raw_fixture import whole_disk
            path = self.w.state/"Sample drive.raw"
            data = whole_disk("fixture-a")
            try:
                with path.open("xb") as f:
                    f.write(data)
            except FileExistsError:
                from .paths import read_file
                with read_file(path) as f:
                    if f.read(len(data)+1)!=data:
                        raise ValueError("An existing sample has changed. It was left untouched.")
            with self.w.connect() as c:
                row = c.execute("SELECT id FROM images WHERE path=? ORDER BY rowid DESC LIMIT 1",
                                (str(path),)).fetchone()
            key = row[0] if row else self.w.register(path)
            self.w.index(key)
            return key
        self.work("Opening a disposable sample…",prepare,self.chosen)

    def add(self):
        path = filedialog.askopenfilename(parent=self.root, title="Open a saved raw disk image")
        if path:
            self.work("Checking image identity…", lambda:self.w.register(path), self.chosen)

    def source_page(self):
        with self.w.connect() as c:
            sources = list(c.execute("SELECT * FROM images ORDER BY rowid DESC"))
        bar = self.bar()
        self.button(bar, "Open image", self.add, True)
        self.button(bar, "USB drives", lambda:self.open(1))
        if not sources:
            self.note("Choose a saved raw disk image or connect an approved USB drive to begin.")
            return
        names = {r["id"]:Path(r["path"]).name+"   ·   "+r["id"][:8] for r in sources}
        if self.page == 5:
            self.note("Saved images and registered drives. Registration does not confirm a drive is still connected.")
            listing = self.table({"Source":240,"Size":100,"Inventory":110,"Location":280})
            for r in sources:
                listing.insert("", "end", iid=r["id"], values=(names[r["id"]],size(json.loads(r["stamp"])[2]),
                                                            r["status"].capitalize(), r["path"]))
            def choose(*_):
                if listing.selection():
                    self.chosen(listing.selection()[0])
            self.button(self.bar(), "Browse selected source", choose, True)
            listing.bind("<Return>", choose)
            listing.bind("<Double-1>", choose)
            return
        if self.image not in names:
            self.image = sources[0]["id"]
        key = self.image
        src = self.w.image(key)
        dropdown = ttk.Combobox(bar, state="readonly", values=list(names.values()), width=28)
        dropdown.current(list(names).index(key))
        dropdown.pack(side="left", fill="x", expand=True)
        dropdown.bind("<<ComboboxSelected>>", lambda _:self.chosen(list(names)[dropdown.current()]))
        self.note(size(json.loads(src["stamp"])[2])+"   /   "+src["path"])
        if self.page == 3:
            self.note("Create a complete raw copy", True)
            self.note("This reads the entire source, including unused space. Choose a different drive with "
                      "enough free space. If reading fails, Xel keeps checkpoints and reports the interruption.")
            self.schedule()
            self.button(self.bar(), "Choose destination and create image", lambda:self.submit("image"), True)
            return
        if src["status"]!="indexed":
            self.note("Read the folder list before selecting files. Large drives can take some time.")
            self.button(self.bar(), "Read folders", lambda:self.work("Reading folders…",
                        lambda:self.w.index(key),lambda _:self.chosen(key)), True)
            if self.page==4:
                self.schedule()
                self.button(self.bar(), "Schedule full scan", lambda:self.submit("scan"))
            return
        self.category = 1 if self.page==4 else 0
        if self.page == 4:
            self.note("Possible matches may have missing names or damaged contents. Verify exported files manually.")
            bar = self.bar()
            self.button(bar, "Deleted files", lambda:self.category_view(1))
            self.button(bar, "Deep matches", lambda:self.category_view(2))
            self.button(bar, "Run deep scan", lambda:self.work("Searching for file signatures…",
                        lambda:self.w.scan_signatures(key),lambda _:self.scanned(key)))
            self.button(bar, "Schedule full scan", lambda:self.submit("scan"))
        self.parent, self.pages, self.rows, self.filter = (), [0], {}, ""
        bar = self.bar()
        if not self.category:
            self.button(bar, "Up", self.up)
        self.search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.search, width=15)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        entry.bind("<Return>", lambda _:self.find())
        self.button(bar, "Find paths", self.find)
        self.button(bar, "Reset", lambda:self.category_view(self.category))
        self.location = self.note("")
        self.tree = self.table({"Name or path":250,"Type":85,"Size":100,"Review":170}, True)
        self.tree.bind("<Double-1>", self.enter)
        self.tree.bind("<Return>", self.enter)
        self.tree.bind("<BackSpace>", self.up)
        self.tree.bind("<<TreeviewSelect>>", lambda _:self.remember())
        bar = self.bar()
        self.prev = self.button(bar, "Previous", lambda:self.turn(-1))
        self.next = self.button(bar, "Next", lambda:self.turn(1))
        self.button(bar, "Clear selection", self.clear)
        self.count = ttk.Label(bar)
        self.count.pack(side="left")
        bar = self.schedule()
        self.export = self.button(bar, "Save selected" if self.category else "Import selected",
                                  lambda:self.submit(("files","deleted","signature")[self.category], True), True)
        if not self.category:
            self.button(bar, "Import all files", lambda:self.submit("files"))
        self.show()

    def schedule(self):
        bar = self.bar()
        ttk.Label(bar, text="Delay (minutes)").pack(side="left", padx=(0,5))
        ttk.Spinbox(bar, from_=0, to=1440, width=5, textvariable=self.delay).pack(side="left", padx=(0,14))
        return bar

    def scanned(self, key):
        self.image = key
        self.open(4)
        self.category_view(2)

    def category_view(self, category):
        self.remember()
        self.category, self.parent, self.pages = category, (), [0]
        self.search.set("")
        self.find()

    def remember(self):
        self.basket.difference_update(self.rows)
        self.basket.update(self.tree.selection())
        self.count.configure(text=f"{len(self.basket):,} selected across all pages")
        self.export.configure(state="normal" if self.basket else "disabled")

    def clear(self):
        self.tree.selection_set([])
        self.basket.clear()
        self.remember()

    def show(self):
        self.basket = self.baskets.setdefault((self.image,self.category), set())
        self.tree.delete(*self.tree.get_children())
        tree = self.tree
        query = (self.image,self.parent,self.filter,self.pages[-1],self.category)
        self.lookup = token = object()
        self.prev.configure(state="disabled")
        self.next.configure(state="disabled")
        self.rows = {}
        self.remember()
        if self.filter:
            self.location.configure(text="Searching all folders…")
            future = self.pool.submit(self.w.page,*query,lookahead=True)
            def poll():
                if not tree.winfo_exists() or self.lookup is not token:
                    return
                if not future.done():
                    self.root.after(70,poll)
                    return
                try:
                    self.render_files(future.result())
                except Exception as exc:
                    self.location.configure(text="Search failed. "+str(exc))
            poll()
        else:
            self.render_files(self.w.page(*query,lookahead=True))

    def render_files(self, data):
        self.rows = {str(r["id"]):r for r in data[:256]}
        for iid, row in self.rows.items():
            path = json.loads(row["path"])
            name = "/".join(path) if self.category or self.filter else path[-1]
            self.tree.insert("", "end", iid=iid, values=(name, "Folder" if row["kind"]=="dir" else row["kind"].title(),
                                                          size(row["size"]),row["problem"]))
        self.tree.selection_set(list(self.basket.intersection(self.rows)))
        self.remember()
        self.prev.configure(state="normal" if len(self.pages)>1 else "disabled")
        self.next.configure(state="normal" if len(data)>256 else "disabled")
        label = ("/"+"/".join(self.parent), "Deleted files", "Deep matches")[self.category]
        if self.filter:
            label = f"Matches for {self.filter[:40]}"
        self.location.configure(text=f"{label}    •    Page {len(self.pages)}    •    {len(self.rows)} shown")
        self.tree.yview_moveto(0)

    def turn(self, direction):
        self.remember()
        if direction==1 and self.next.instate(["!disabled"]):
            self.pages.append(max(map(int,self.rows)))
        elif direction==-1 and len(self.pages)>1:
            self.pages.pop()
        else:
            return
        self.show()

    def enter(self, *_):
        if not self.category and len(self.tree.selection())==1:
            iid = self.tree.selection()[0]
            row = self.rows[iid]
            if row["kind"]=="dir":
                self.remember()
                self.basket.discard(iid)
                self.parent = tuple(json.loads(row["path"]))
                self.search.set("")
                self.tree.selection_set([])
                self.rows = {}
                self.find()

    def up(self, *_):
        self.remember()
        self.parent = self.parent[:-1]
        self.search.set("")
        self.find()

    def find(self):
        self.remember()
        self.filter = self.search.get()
        self.pages = [0]
        self.show()

    def submit(self, mode, selected=False):
        if self.pending:
            self.status.set("Wait for the current task before starting a transfer.")
            return
        key = self.image
        if selected:
            self.remember()
        ids = tuple(map(int,self.basket)) if selected else ()
        if selected and not ids:
            return
        try:
            delay = int(self.delay.get())
            if not 0<=delay<=1440:
                raise ValueError()
        except ValueError:
            self.status.set("Enter a whole number from 0 to 1440 minutes.")
            return
        target = filedialog.askdirectory(parent=self.root,title="Choose a private destination on another drive")
        if not target:
            return
        scope = (f"{len(ids)} selected entries including folder contents" if selected else
                 {"files":"All files and folders","scan":"Find candidates without exporting","image":"Entire disk"}[mode])
        if not messagebox.askokcancel(MODES[mode], f"{scope}\nFrom  {self.w.image(key)['path']}\n"
                                      f"To  {target} (new folder)\nDelay  {delay} minutes", parent=self.root):
            return
        def queued(job):
            self.open(6)
            self.status.set("Queued transfer "+job[:8])
            if not self.smoke:
                start_worker(self.w,"--coordinator")
        self.work("Preparing transfer…", lambda:self.w.submit(key,target,mode,ids,time.time()+delay*60),queued)

    def transfers(self):
        if self.page==0:
            self.note("Start with a protected drive or a saved disk image.",True)
            bar = self.bar()
            self.button(bar, "Connected drives", lambda:self.open(1), True)
            self.button(bar, "Open disk image", self.add)
            self.button(bar, "Try sample", self.sample)
            self.button(bar, "History and reports", lambda:self.open(7))
            self.note("Current transfers",True)
        else:
            self.note("Select one transfer to see its destination, verification and next steps.")
        self.jobs = self.table({"Source":155,"Task":110,"Status":120,"Progress":100,"Destination":175,"ID":90})
        self.jobs.bind("<<TreeviewSelect>>", lambda _:self.details())
        self.jobs.bind("<Return>", lambda _:self.view_report())
        self.summary = self.note("Checking transfers…")
        self.progress = ttk.Progressbar(self.body)
        self.progress.pack(fill="x", pady=4)
        self.detail = self.note("")
        bar = self.bar()
        self.controls = {}
        for label, action in (("Pause","pause"),("Resume","resume"),("Cancel","cancel")):
            self.controls[action] = self.button(bar,label,lambda a=action:self.control(a))
        self.controls["read"] = self.button(bar,"View report",self.view_report)
        self.controls["save"] = self.button(bar,"Save report",self.report)
        bar = self.bar()
        self.back = self.button(bar,"Previous",lambda:self.change(-100))
        self.forward = self.button(bar,"Next",lambda:self.change(100))
        self.snapshot = {}
        self.details()
        self.refresh()

    def change(self, n):
        self.offset = max(0, self.offset+n)
        self.refresh()

    def tick(self):
        if self.page in (0,6,7):
            self.refresh()
        self.root.after(2000, self.tick)

    def refresh(self):
        widget, offset = self.jobs, self.offset
        if getattr(widget, "updating", False):
            return
        widget.updating = True
        future = self.pool.submit(self.w.summaries,self.page==7,offset)
        def poll():
            if not widget.winfo_exists():
                return
            if not future.done():
                self.root.after(80,poll)
                return
            widget.updating = False
            if offset!=self.offset:
                self.refresh()
                return
            try:
                rows, more = future.result()
            except Exception as exc:
                self.status.set("Transfer information unavailable. "+str(exc))
                return
            if not rows and offset:
                self.change(-100)
                return
            self.snapshot = {r["id"]:r for r in rows}
            for key in widget.get_children():
                if key not in self.snapshot:
                    widget.delete(key)
            for i, r in enumerate(rows):
                key = r["id"]
                r["percent"] = (100*r["done"]/r["total"] if r["total"] else
                                100 if r["status"] in ("verified","completed") else 0)
                label = r["status"].replace("-", " ").capitalize()
                if r["status"]=="queued" and r["due"]>time.time():
                    label = "Scheduled"
                values = (r["drive"] or Path(r["source"]).name, MODES[r["mode"]], label,
                          f"{r['percent']:.1f}%" if r["total"] else "See details",
                          Path(r["root"]).name or r["root"], key[:8])
                if widget.exists(key):
                    widget.item(key,values=values)
                    widget.move(key,"",i)
                else:
                    widget.insert("",i,iid=key,values=values)
            self.back.configure(state="normal" if offset else "disabled")
            self.forward.configure(state="normal" if more else "disabled")
            self.summary.configure(text=(f"Showing {offset+1} to {offset+len(rows)}" if rows else
                    "No transfers recorded." if self.page==7 else "No active transfers. Check History and reports for results."))
            self.details()
        poll()

    def current(self):
        sel = self.jobs.selection()
        return self.snapshot.get(sel[0]) if len(sel)==1 else None

    def details(self):
        r = self.current()
        state = r["status"] if r else None
        for action, button in self.controls.items():
            enable = {"pause":state in ("running","queued","waiting-source"),
                      "resume":state in ("paused","interrupted"),
                      "cancel":state in ("queued","paused","running","interrupted","waiting-source")}.get(action,bool(r))
            button.configure(state="normal" if enable else "disabled")
        self.progress["value"] = r["percent"] if r else 0
        if not r:
            self.detail.configure(text="Select a row to inspect one transfer." if self.snapshot else "")
            return
        counts = r["counts"]
        amount = f"{size(r['done'])} of {size(r['total'])}   •   " if r["total"] else ""
        amount += "   •   ".join(f"{n:,} {k}" for k,n in counts.items())
        now = time.monotonic()
        key = r["id"]
        if state=="running":
            start, initial = self.samples.setdefault(key,(now,r["done"]))
            speed = (r["done"]-initial)/max(now-start,0.01)
            if speed>0:
                amount += f"   •   {size(speed)}/s   •   about {max(1,round((r['total']-r['done'])/speed))} s left"
            else:
                amount += "   •   Estimating speed and time"
        else:
            self.samples.pop(key,None)
        note = r["message"] or {"waiting-source":"Reconnect the same approved drive.",
                               "interrupted":"Check the source and destination before resuming.",
                               "cancelled":"Cancelled. No complete result confirmed.",
                               "incomplete":"Some entries were excluded. Review the report."}.get(state,"")
        if state=="queued" and r["due"]>time.time():
            note = time.strftime("Scheduled for %d %b %Y at %H:%M",time.localtime(r["due"]))
        if r["mode"]=="image" and state!="verified":
            amount = "Checkpointed   •   "+amount
        def short(value):
            return value if len(value)<65 else "…"+value[-62:]
        self.detail.configure(text=f"{short(r['source'])}   →   {short(r['output'])}\n{amount}\n{note[:110]}")

    def control(self, action):
        r = self.current()
        if not r:
            return
        key = r["id"]
        if action=="cancel" and not messagebox.askyesno("Cancel this transfer?",
                f"{MODES[r['mode']]}  {key[:8]}\n{r['source']}\n{r['output']}\n"
                "This job cannot resume after cancellation. Existing output stays in place.",
                parent=self.root,default="no"):
            return
        try:
            self.w.control(key,action)
            if action=="resume" and not self.smoke:
                start_worker(self.w,"--coordinator")
            self.refresh()
        except Exception as exc:
            self.status.set(str(exc))

    def view_report(self):
        r = self.current()
        if r:
            def display(j):
                messagebox.showinfo(MODES[j["mode"]]+"  •  "+j["status"].capitalize(),
                    f"{j['meaning']}\n\n{j['source']}\n{j['output']}\n{j['message']}\n"+
                    "\n".join(f"{count:,} {name}" for name,count in j["counts"].items()), parent=self.root)
            self.work("Reading report…",lambda:self.w.report(r["id"]),display)

    def report(self):
        r = self.current()
        if not r:
            return
        key = r["id"]
        path = filedialog.asksaveasfilename(parent=self.root,defaultextension=".json",
                                          filetypes=[("JSON report","*.json"),("CSV entries","*.csv")])
        if not path:
            return
        def write():
            with open(path,"x",encoding="utf-8",newline="") as out:
                if path.lower().endswith(".csv"):
                    writer=csv.writer(out)
                    writer.writerow(["path","kind","bytes","status","sha256","note"])
                    with self.w.connect() as c:
                        for item in c.execute("SELECT path,kind,size,status,digest,problem FROM items WHERE job=? ORDER BY ordinal",(key,)):
                            writer.writerow(list(item))
                else:
                    json.dump(self.w.report(key),out,indent=2)
        self.work("Saving report…",write,lambda _:self.status.set("Report saved to "+path))

