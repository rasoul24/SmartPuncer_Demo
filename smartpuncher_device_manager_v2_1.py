import asyncio
import json
import threading
import tkinter as tk
from tkinter import ttk
from bleak import BleakClient, BleakScanner

DEVICE_NAME = "SmartPuncher"
SERVICE_UUID = "7b2a0001-6d3f-4c8a-9b21-5e8f4a1c0001"
INFO_UUID = "7b2a0002-6d3f-4c8a-9b21-5e8f4a1c0001"

class App:
    def __init__(self, root):
        self.root = root
        root.title("SmartPuncher Device Manager V2")
        root.geometry("680x500")
        self.status = tk.StringVar(value="Prêt. Allume le bracelet et active le Bluetooth du PC.")
        self.device = tk.StringVar(value="Aucun appareil connecté")
        self.client = None
        self.busy = False

        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="SmartPuncher Device Manager",
                  font=("Segoe UI", 17, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Diagnostic BLE — prototype V2").pack(anchor="w", pady=(0, 14))

        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(0, 10))
        self.scan_btn = ttk.Button(row, text="Scanner, connecter et lire les informations",
                                   command=self.scan)
        self.scan_btn.pack(side="left", fill="x", expand=True)
        self.dis_btn = ttk.Button(row, text="Déconnecter", command=self.disconnect,
                                  state="disabled")
        self.dis_btn.pack(side="left", padx=(8, 0))

        ttk.Label(frame, textvariable=self.status, wraplength=630).pack(anchor="w", pady=4)
        ttk.Label(frame, textvariable=self.device, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=4)
        ttk.Label(frame, text="Journal et informations reçues",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10, 4))
        self.logbox = tk.Text(frame, height=14, wrap="word", font=("Consolas", 10), state="disabled")
        self.logbox.pack(fill="both", expand=True)
        ttk.Label(frame, text="Cette version lit uniquement INFO. Elle ne modifie pas encore la configuration.",
                  wraplength=630).pack(anchor="w", pady=(8, 0))
        root.protocol("WM_DELETE_WINDOW", self.close)

    def log(self, msg):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def ui(self, fn, *args, **kwargs):
        # Exécute une action Tkinter sur le thread principal.
        # Les kwargs permettent notamment configure(state="disabled").
        self.root.after(0, lambda: fn(*args, **kwargs))

    def set_busy(self, value):
        self.busy = value
        self.ui(self.scan_btn.configure, state="disabled" if value else "normal")
        self.ui(self.dis_btn.configure, state="normal" if (not value and self.client and self.client.is_connected) else "disabled")

    def scan(self):
        if self.busy:
            return
        self.set_busy(True)
        self.status.set("Recherche BLE pendant 8 secondes…")
        threading.Thread(target=self.worker_scan, daemon=True).start()

    def worker_scan(self):
        try:
            asyncio.run(self.scan_connect_read())
        except Exception as e:
            self.ui(self.log, f"ERREUR : {e}")
            self.ui(self.status.set, f"Erreur : {e}")
        finally:
            self.set_busy(False)

    async def scan_connect_read(self):
        self.ui(self.log, "Scan BLE…")
        found = await BleakScanner.discover(timeout=8.0, return_adv=True)
        target = None
        for address, (dev, adv) in found.items():
            name = adv.local_name or dev.name or ""
            uuids = [u.lower() for u in (adv.service_uuids or [])]
            if name == DEVICE_NAME or SERVICE_UUID in uuids:
                target = dev
                self.ui(self.log, f"Appareil trouvé : {name or 'nom non annoncé'} — {address}")
                break
        if target is None:
            self.ui(self.status.set, "SmartPuncher introuvable. Vérifie l'alimentation du bracelet et le Bluetooth du PC.")
            self.ui(self.log, "Aucun appareil SmartPuncher détecté.")
            return

        self.ui(self.status.set, "Connexion au bracelet…")
        client = BleakClient(target, timeout=15.0)
        await client.connect()
        if not client.is_connected:
            raise RuntimeError("Connexion BLE impossible.")
        self.client = client
        self.ui(self.device.set, f"Connecté : {target.name or DEVICE_NAME} — {target.address}")
        self.ui(self.log, "Connexion BLE établie.")

        service_found = any(s.uuid.lower() == SERVICE_UUID for s in client.services)
        self.ui(self.log, f"Service GATT SmartPuncher : {'présent' if service_found else 'absent'}")
        if not service_found:
            raise RuntimeError("Le service GATT SmartPuncher n'a pas été trouvé.")

        raw = await client.read_gatt_char(INFO_UUID)
        value = raw.decode("utf-8", errors="replace")
        try:
            data = json.loads(value)
            pretty = json.dumps(data, indent=2, ensure_ascii=False)
            self.ui(self.log, "Lecture INFO réussie :\\n" + pretty)
            self.ui(self.status.set, "Succès : connexion BLE et lecture INFO réussies.")
        except json.JSONDecodeError:
            self.ui(self.log, "Valeur INFO reçue : " + value)
            self.ui(self.status.set, "Connecté, mais la valeur INFO n'est pas un JSON valide.")

    def disconnect(self):
        if self.busy:
            return
        self.set_busy(True)
        threading.Thread(target=self.worker_disconnect, daemon=True).start()

    def worker_disconnect(self):
        try:
            if self.client and self.client.is_connected:
                asyncio.run(self.client.disconnect())
            self.client = None
            self.ui(self.device.set, "Aucun appareil connecté")
            self.ui(self.status.set, "Déconnecté.")
            self.ui(self.log, "Déconnexion effectuée.")
        except Exception as e:
            self.ui(self.status.set, f"Erreur de déconnexion : {e}")
        finally:
            self.set_busy(False)

    def close(self):
        if self.client and self.client.is_connected:
            try:
                asyncio.run(self.client.disconnect())
            except Exception:
                pass
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
