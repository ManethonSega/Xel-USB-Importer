"""Offline installer front end. Never elevate or run setup from the ordinary app."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox

WIN = os.name == "nt"
BASE = Path(sys.executable).resolve().parents[1] if getattr(sys,"frozen",False) else Path(__file__).parent


def invoke(action, pairs=()):
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    if WIN:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        modules = Path(env["SystemRoot"])/"System32/WindowsPowerShell/v1.0"
        env["PSModulePath"] = str(modules/"Modules")
        ps = Path(env["ProgramFiles"])/"PowerShell/7/pwsh.exe"
        if action!="Desktop":
            ps = modules/"powershell.exe"
        elif not ps.is_file():
            raise ValueError("Install PowerShell 7 first or use install-windows.ps1 with a compatible shell.")
        shell = [str(ps),"-NoProfile","-NonInteractive","-File"]
    else:
        env.pop("LD_LIBRARY_PATH",None)
        shell = ["/bin/sh"]
    with tempfile.TemporaryDirectory() as temp:
        if action=="Inventory":
            cmd = [str(BASE/"XelDeviceAuthority"/("XelDeviceAuthority.exe" if WIN else "XelDeviceAuthority")),"--inventory"]
        elif action=="Desktop":
            cmd = shell+[str(BASE/("install-windows.ps1" if WIN else "install-linux.sh"))]
        else:
            cmd = shell+([str(BASE/"setup-windows-authority.ps1"),"-Action",action] if WIN else
                         [str(BASE/"setup-linux-authority.sh"),action.lower()])
            if action=="Install":
                file = Path(temp)/"approvals.json"
                file.write_text(json.dumps(pairs),encoding="ascii")
                cmd += (["-Approvals"] if WIN else [])+[str(file)]
        result = subprocess.run(cmd,env=env,cwd=BASE,capture_output=True,text=True,errors="replace")
        if result.returncode:
            if action=="Receipt":
                raise ValueError("Receipt unavailable. Check the service installation.")
            raise ValueError((result.stderr or result.stdout or "Setup failed")[:500])
        return result.stdout.strip()


def main():
    admin = bool(ctypes.windll.shell32.IsUserAnAdmin()) if WIN else os.geteuid()==0
    root = tk.Tk()
    root.title("Xel Setup   |   Development")
    root.geometry("860x520")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",font=("TkDefaultFont",11),background="#f3f8f7",foreground="#153537")
    style.configure("TButton",background="#00695e",foreground="white",padding=9,width=-1)
    style.map("TButton",background=[("active","#165552")])
    body = ttk.Frame(root,padding=24)
    body.pack(fill="both",expand=True)
    def note(s,title=False):
        ttk.Label(body,text=s,wraplength=790,font=("TkDefaultFont",18 if title else 11,
                  "bold" if title else "normal")).pack(anchor="w",pady=7)
    note("USB protection setup" if admin else "Install Xel USB Importer",True)
    note("Use a verified package and disposable drives only. Close this window before switching accounts.")
    status = tk.StringVar()
    rows = []
    def run(action):
        pairs = []
        if action=="Install":
            pairs = [{k:rows[int(i)][k] for k in ("port","serial")} for i in tree.selection()]
            if not pairs or any(not r["port"] or not r["serial"] for r in pairs):
                status.set("Select a drive with both a serial number and port.")
                return
            if not messagebox.askyesno("Approve only these USB sources?",
                    "\n".join(r["serial"]+" at "+r["port"] for r in pairs),default="no"):
                return
        if action=="Enable" and not messagebox.askyesno("Enable the USB service?",
                "Disconnect approved test drives first. Enable the service now?",default="no"):
            return
        if action=="Disable" and not messagebox.askyesno("Disable the USB service?",
                "Stop transfers first. Disabling access does not make drives writable. Continue?",default="no"):
            return
        status.set("Working…")
        root.update_idletasks()
        try:
            result = invoke(action,pairs)
            if action=="Inventory":
                tree.delete(*tree.get_children())
                rows[:] = json.loads(result)
                for i,r in enumerate(rows):
                    tree.insert("","end",iid=str(i),values=(r["label"],r["port"],r["serial"],f"{r['size']/1e9:.2f} GB"))
                status.set("Select the exact drive and port. Ctrl selects more drives." if rows else "No eligible drives.")
            elif action=="Receipt":
                receipt = json.loads(result)
                if set(receipt)!={"port","key"}:
                    raise ValueError("Unexpected receipt format.")
                dialog = tk.Toplevel(root)
                dialog.title("Private receipt")
                ttk.Label(dialog,text="Select and copy privately. Clear your clipboard after pairing.").pack(padx=16,pady=10)
                entry = ttk.Entry(dialog,width=70,show="*")
                entry.insert(0,result)
                entry.pack(padx=16,pady=6)
                def copy():
                    dialog.clipboard_clear()
                    dialog.clipboard_append(result)
                    entry.delete(0,"end")
                    status.set("Private receipt copied. Clear your clipboard after pairing.")
                ttk.Button(dialog,text="Copy private receipt",command=copy).pack(pady=10)
                status.set("Keep the receipt secret.")
            else:
                status.set({"Desktop":"Installed. Open Xel USB Importer from your application menu.",
                            "Install":"Installed disabled. Disconnect sources before enabling.",
                            "Enable":"Enable requested. Pair in Connected drives, then check read-only status.",
                            "Disable":"Service disabled. Protection was not cleared."}[action])
        except Exception as exc:
            status.set("Setup incomplete. "+str(exc)[:350])
    if admin:
        note("Refresh the list, select test drives and install the service disabled. Disconnect them before enabling. "
             "Pair the ordinary app with the private receipt, then reconnect.")
        tree = ttk.Treeview(body,columns=("Drive","Port","Serial","Capacity"),height=5,show="headings")
        for col in tree["columns"]:
            tree.heading(col,text=col)
            tree.column(col,width=185)
        scroll = ttk.Scrollbar(body,orient="horizontal",command=tree.xview)
        tree.configure(xscrollcommand=scroll.set)
        tree.pack(fill="x")
        scroll.pack(fill="x")
        actions = [("Refresh","Inventory"),("Install disabled","Install"),("Enable","Enable"),
                   ("Disable","Disable"),("Private receipt","Receipt")]
    elif not (BASE/"XelDesktop").exists():
        note("Use Xel.exe directly. Only the optional USB service needs administrator setup. "
             "An administrator must open a verified copy of XelSetup from a protected folder.")
        actions = []
    else:
        note("Install for this account in a new folder. Existing installations are preserved. "
             "The transfer coordinator will start when you sign in.")
        note("Optional USB protection requires a separate administrator session. "
             "Use the administrator’s verified copy of XelSetup. Never elevate XelDesktop.")
        actions = [("Install for me","Desktop")]
    line = ttk.Frame(body)
    line.pack(fill="x",pady=14)
    for label,action in actions:
        ttk.Button(line,text=label,command=lambda a=action:run(a)).pack(side="left",padx=(0,6))
    ttk.Label(body,textvariable=status,wraplength=780).pack(anchor="w")
    if "--smoke" in sys.argv:
        root.after(350,root.destroy)
    root.mainloop()


if __name__=="__main__":
    main()

