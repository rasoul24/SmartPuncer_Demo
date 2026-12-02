import sqlite3
import uuid
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).with_name("smartpuncher_devices.db")

def timestamp():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

def uid(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"

class Store:
    def __init__(self):
        self.db = sqlite3.connect(DB)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS devices(
          device_id TEXT PRIMARY KEY, side TEXT NOT NULL CHECK(side IN ('LEFT','RIGHT')),
          firmware TEXT NOT NULL, hardware TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ACTIVE',
          pair_id TEXT, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pairs(
          pair_id TEXT PRIMARY KEY, left_id TEXT UNIQUE, right_id TEXT UNIQUE,
          status TEXT NOT NULL, created_at TEXT NOT NULL,
          FOREIGN KEY(left_id) REFERENCES devices(device_id),
          FOREIGN KEY(right_id) REFERENCES devices(device_id));
        CREATE TABLE IF NOT EXISTS history(
          id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, action TEXT NOT NULL,
          pair_id TEXT, device_id TEXT, details TEXT);
        """)
        self.db.commit()

    def log(self, action, pair=None, device=None, details=""):
        self.db.execute("INSERT INTO history(at,action,pair_id,device_id,details) VALUES(?,?,?,?,?)",
                        (timestamp(), action, pair, device, details))

    def create_device(self, side, firmware, hardware):
        if side not in ("LEFT", "RIGHT"):
            raise ValueError("Côté invalide.")
        device = uid("SP-D")
        with self.db:
            self.db.execute("INSERT INTO devices VALUES(?,?,?,?,?,?,?)",
                            (device, side, firmware, hardware, "ACTIVE", None, timestamp()))
            self.log("DEVICE_CREATED", device=device,
                     details=f"side={side}; firmware={firmware}; hardware={hardware}")
        return device

    def available(self, side=None):
        sql = "SELECT * FROM devices WHERE status='ACTIVE' AND pair_id IS NULL"
        args = ()
        if side:
            sql += " AND side=?"
            args = (side,)
        return self.db.execute(sql + " ORDER BY created_at DESC", args).fetchall()

    def devices(self):
        return self.db.execute("SELECT * FROM devices ORDER BY created_at DESC").fetchall()

    def pairs(self):
        return self.db.execute("SELECT * FROM pairs ORDER BY created_at DESC").fetchall()

    def create_pair(self, left, right):
        if left == right:
            raise ValueError("Un bracelet ne peut pas être associé à lui-même.")
        with self.db:
            l = self.db.execute("SELECT * FROM devices WHERE device_id=?", (left,)).fetchone()
            r = self.db.execute("SELECT * FROM devices WHERE device_id=?", (right,)).fetchone()
            if not l or not r or l["side"] != "LEFT" or r["side"] != "RIGHT":
                raise ValueError("Sélectionne un LEFT et un RIGHT existants.")
            if l["status"] != "ACTIVE" or r["status"] != "ACTIVE" or l["pair_id"] or r["pair_id"]:
                raise ValueError("Les deux appareils doivent être actifs et non associés.")
            pair = uid("PAIR")
            self.db.execute("INSERT INTO pairs VALUES(?,?,?,?,?)",
                            (pair, left, right, "ACTIVE", timestamp()))
            self.db.execute("UPDATE devices SET pair_id=? WHERE device_id IN (?,?)",
                            (pair, left, right))
            self.log("PAIR_CREATED", pair, left, f"left={left}; right={right}")
        return pair

    def replace(self, pair, side, new_device):
        if side not in ("LEFT", "RIGHT"):
            raise ValueError("Côté invalide.")
        column = "left_id" if side == "LEFT" else "right_id"
        with self.db:
            p = self.db.execute("SELECT * FROM pairs WHERE pair_id=?", (pair,)).fetchone()
            d = self.db.execute("SELECT * FROM devices WHERE device_id=?", (new_device,)).fetchone()
            if not p or not d:
                raise ValueError("Paire ou appareil introuvable.")
            if d["side"] != side or d["status"] != "ACTIVE" or d["pair_id"]:
                raise ValueError(f"Le nouvel appareil doit être un {side} actif et non associé.")
            old = p[column]
            self.db.execute("UPDATE devices SET pair_id=NULL WHERE device_id=?", (old,)) if old else None
            self.db.execute(f"UPDATE pairs SET {column}=? WHERE pair_id=?", (new_device, pair))
            self.db.execute("UPDATE devices SET pair_id=? WHERE device_id=?", (pair, new_device))
            updated = self.db.execute("SELECT left_id,right_id FROM pairs WHERE pair_id=?", (pair,)).fetchone()
            status = "ACTIVE" if updated["left_id"] and updated["right_id"] else "INCOMPLETE"
            self.db.execute("UPDATE pairs SET status=? WHERE pair_id=?", (status, pair))
            self.log("DEVICE_REPLACED", pair, new_device, f"side={side}; old={old}; new={new_device}")
        return old

    def reset_device(self, device):
        with self.db:
            d = self.db.execute("SELECT * FROM devices WHERE device_id=?", (device,)).fetchone()
            if not d:
                raise ValueError("Appareil introuvable.")
            pair = d["pair_id"]
            if pair:
                column = "left_id" if d["side"] == "LEFT" else "right_id"
                self.db.execute(f"UPDATE pairs SET {column}=NULL,status='INCOMPLETE' WHERE pair_id=?", (pair,))
            self.db.execute("UPDATE devices SET pair_id=NULL WHERE device_id=?", (device,))
            self.log("FACTORY_RESET_SIMULATED", pair, device,
                     "Association effacée; Device ID conservé.")
        return pair

    def history(self):
        return self.db.execute("SELECT * FROM history ORDER BY id DESC LIMIT 500").fetchall()

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SmartPuncher Device Manager V1")
        self.geometry("1120x700")
        self.minsize(900, 560)
        self.store = Store()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.ui()
        self.refresh()

    def ui(self):
        top = ttk.Frame(self, padding=12); top.pack(fill="x")
        ttk.Label(top, text="SMARTPUNCHER", font=("Arial", 19, "bold")).pack(anchor="w")
        ttk.Label(top, text="Device Manager • Provisioning & Pairing Simulator").pack(anchor="w")

        create = ttk.LabelFrame(self, text="Provisioning — créer un appareil virtuel", padding=10)
        create.pack(fill="x", padx=12, pady=5)
        self.side = tk.StringVar(value="LEFT")
        self.fw = tk.StringVar(value="1.0.0")
        self.hw = tk.StringVar(value="REV_A")
        ttk.Label(create, text="Côté").grid(row=0,column=0,sticky="w")
        ttk.Combobox(create,textvariable=self.side,values=("LEFT","RIGHT"),state="readonly",width=12).grid(row=1,column=0,padx=4)
        ttk.Label(create,text="Firmware").grid(row=0,column=1,sticky="w")
        ttk.Entry(create,textvariable=self.fw,width=16).grid(row=1,column=1,padx=4)
        ttk.Label(create,text="Hardware").grid(row=0,column=2,sticky="w")
        ttk.Entry(create,textvariable=self.hw,width=16).grid(row=1,column=2,padx=4)
        ttk.Button(create,text="Créer le bracelet",command=self.create_device).grid(row=1,column=3,padx=12)

        pairbox = ttk.LabelFrame(self,text="Associer deux bracelets disponibles",padding=10)
        pairbox.pack(fill="x",padx=12,pady=5)
        self.left = tk.StringVar(); self.right = tk.StringVar()
        ttk.Label(pairbox,text="Bracelet LEFT").grid(row=0,column=0,sticky="w")
        ttk.Label(pairbox,text="Bracelet RIGHT").grid(row=0,column=1,sticky="w")
        self.lcombo=ttk.Combobox(pairbox,textvariable=self.left,state="readonly")
        self.rcombo=ttk.Combobox(pairbox,textvariable=self.right,state="readonly")
        self.lcombo.grid(row=1,column=0,sticky="ew",padx=(0,8))
        self.rcombo.grid(row=1,column=1,sticky="ew",padx=(0,8))
        ttk.Button(pairbox,text="Créer la paire",command=self.create_pair).grid(row=1,column=2)
        pairbox.columnconfigure(0,weight=1); pairbox.columnconfigure(1,weight=1)

        tabs=ttk.Notebook(self); tabs.pack(fill="both",expand=True,padx=12,pady=8)
        dtab=ttk.Frame(tabs,padding=6); ptab=ttk.Frame(tabs,padding=6); htab=ttk.Frame(tabs,padding=6)
        tabs.add(dtab,text="Appareils"); tabs.add(ptab,text="Paires"); tabs.add(htab,text="Historique")
        self.devices_tree=self.tree(dtab,("device_id","side","firmware","hardware","status","pair_id","created_at"),
                                    ("Device ID","Côté","Firmware","Hardware","État","Pair ID","Créé le"))
        self.pairs_tree=self.tree(ptab,("pair_id","left_id","right_id","status","created_at"),
                                  ("Pair ID","Bracelet LEFT","Bracelet RIGHT","État","Créée le"))
        self.history_tree=self.tree(htab,("at","action","pair_id","device_id","details"),
                                    ("Date","Action","Pair ID","Device ID","Détails"))
        bar=ttk.Frame(ptab); bar.pack(fill="x",pady=8)
        self.rep_side=tk.StringVar(value="RIGHT")
        ttk.Label(bar,text="Côté à remplacer").pack(side="left")
        ttk.Combobox(bar,textvariable=self.rep_side,values=("LEFT","RIGHT"),state="readonly",width=9).pack(side="left",padx=5)
        ttk.Button(bar,text="Remplacer avec un appareil disponible",command=self.replace).pack(side="left",padx=5)
        ttk.Button(bar,text="Réinitialiser l'appareil sélectionné",command=self.reset).pack(side="left",padx=5)
        ttk.Label(self,text=f"Base locale : {DB.name} • Simulation logicielle, pas un outil de production certifié",
                  foreground="#555").pack(anchor="w",padx=14,pady=5)

    def tree(self,parent,keys,titles):
        frame=ttk.Frame(parent); frame.pack(fill="both",expand=True)
        t=ttk.Treeview(frame,columns=keys,show="headings",selectmode="browse")
        widths=[185 if "id" in k else 115 for k in keys]
        for k,title,w in zip(keys,titles,widths):
            t.heading(k,text=title); t.column(k,width=w,minwidth=65,anchor="w")
        sy=ttk.Scrollbar(frame,orient="vertical",command=t.yview)
        sx=ttk.Scrollbar(frame,orient="horizontal",command=t.xview)
        t.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        t.grid(row=0,column=0,sticky="nsew"); sy.grid(row=0,column=1,sticky="ns")
        sx.grid(row=1,column=0,sticky="ew")
        frame.rowconfigure(0,weight=1); frame.columnconfigure(0,weight=1)
        return t

    def create_device(self):
        try:
            if not self.fw.get().strip() or not self.hw.get().strip():
                raise ValueError("Firmware et hardware sont obligatoires.")
            dev=self.store.create_device(self.side.get(),self.fw.get().strip(),self.hw.get().strip())
            self.refresh(); messagebox.showinfo("Création réussie",f"Device ID : {dev}")
        except Exception as e: messagebox.showerror("Erreur",str(e))

    @staticmethod
    def selected_id(value):
        return value.split(" | ")[0] if value else None

    def create_pair(self):
        try:
            l=self.selected_id(self.left.get()); r=self.selected_id(self.right.get())
            if not l or not r: raise ValueError("Sélectionne un bracelet de chaque côté.")
            pair=self.store.create_pair(l,r); self.refresh()
            messagebox.showinfo("Association réussie",f"Pair ID : {pair}")
        except Exception as e: messagebox.showerror("Erreur",str(e))

    def replace(self):
        sel=self.pairs_tree.selection()
        if not sel:
            messagebox.showwarning("Sélection requise","Sélectionne une paire dans l'onglet Paires."); return
        pair=self.pairs_tree.item(sel[0],"values")[0]; side=self.rep_side.get()
        available=self.store.available(side)
        if not available:
            messagebox.showinfo("Aucun appareil disponible",f"Crée d'abord un appareil {side} libre."); return
        candidate=available[0]["device_id"]
        if not messagebox.askyesno("Confirmer",f"Remplacer le côté {side} de {pair} par {candidate} ?"): return
        try:
            old=self.store.replace(pair,side,candidate); self.refresh()
            messagebox.showinfo("Remplacement terminé",f"Ancien : {old or 'aucun'}\nNouveau : {candidate}")
        except Exception as e: messagebox.showerror("Erreur",str(e))

    def reset(self):
        sel=self.devices_tree.selection()
        if not sel:
            messagebox.showwarning("Sélection requise","Sélectionne un appareil dans l'onglet Appareils."); return
        device=self.devices_tree.item(sel[0],"values")[0]
        if not messagebox.askyesno("Confirmer",f"Retirer {device} de sa paire ?\nLe Device ID sera conservé."): return
        try:
            pair=self.store.reset_device(device); self.refresh()
            messagebox.showinfo("Réinitialisation simulée",f"Association retirée.\nPaire : {pair or 'aucune'}")
        except Exception as e: messagebox.showerror("Erreur",str(e))

    def refresh(self):
        for tree in (self.devices_tree,self.pairs_tree,self.history_tree):
            tree.delete(*tree.get_children())
        for d in self.store.devices():
            self.devices_tree.insert("", "end", values=(d["device_id"],d["side"],d["firmware"],
                d["hardware"],d["status"],d["pair_id"] or "—",d["created_at"]))
        for p in self.store.pairs():
            self.pairs_tree.insert("", "end", values=(p["pair_id"],p["left_id"] or "—",
                p["right_id"] or "—",p["status"],p["created_at"]))
        for h in self.store.history():
            self.history_tree.insert("", "end", values=(h["at"],h["action"],h["pair_id"] or "—",
                h["device_id"] or "—",h["details"] or ""))
        lv=[f'{d["device_id"]} | LEFT' for d in self.store.available("LEFT")]
        rv=[f'{d["device_id"]} | RIGHT' for d in self.store.available("RIGHT")]
        self.lcombo["values"]=lv; self.rcombo["values"]=rv
        self.left.set(lv[0] if lv else ""); self.right.set(rv[0] if rv else "")

    def close(self):
        self.store.db.close(); self.destroy()

if __name__ == "__main__":
    App().mainloop()
