import asyncio
import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from bleak import BleakClient, BleakScanner

NAME = "SmartPuncher"
SERVICE = "7b2a0001-6d3f-4c8a-9b21-5e8f4a1c0001"
INFO = "7b2a0002-6d3f-4c8a-9b21-5e8f4a1c0001"
COMMAND = "7b2a0004-6d3f-4c8a-9b21-5e8f4a1c0001"
RESPONSE = "7b2a0005-6d3f-4c8a-9b21-5e8f4a1c0001"
FRAGMENT_SIZE = 17

class Reassembler:
    def __init__(self):
        self.mid = None
        self.count = None
        self.parts = {}
        self.queue = asyncio.Queue()

    def feed(self, data):
        if len(data) < 4:
            return
        mid, index, count = data[0], data[1], data[2]
        if count == 0 or index >= count:
            self.mid, self.count, self.parts = None, None, {}
            return
        if mid != self.mid or count != self.count:
            self.mid, self.count, self.parts = mid, count, {}
        self.parts[index] = bytes(data[3:])
        if len(self.parts) == count:
            try:
                payload = b"".join(self.parts[i] for i in range(count)).decode("utf-8")
                self.queue.put_nowait(payload)
            except (KeyError, UnicodeDecodeError):
                pass
            self.mid, self.count, self.parts = None, None, {}

class App:
    def __init__(self, root):
        self.root = root
        root.title("SmartPuncher Device Manager V3")
        root.geometry("760x640")
        root.minsize(680, 560)
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop_worker, daemon=True).start()
        self.client = None
        self.rx = None
        self.request_id = 0
        self.message_id = 0
        self.busy = False

        self.status = tk.StringVar(value="Prêt — allume ton SmartPuncher.")
        self.device = tk.StringVar(value="Aucun bracelet connecté")
        self.side = tk.StringVar(value="LEFT")
        self.pair = tk.StringVar(value="")

        body = ttk.Frame(root, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="SmartPuncher Device Manager",
                  font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(body, text="Configuration Bluetooth Low Energy — V3").pack(anchor="w", pady=(2, 12))

        row = ttk.Frame(body); row.pack(fill="x", pady=5)
        self.scan_btn = ttk.Button(row, text="Scanner et connecter", command=self.scan)
        self.scan_btn.pack(side="left", fill="x", expand=True)
        self.read_btn = ttk.Button(row, text="Relire INFO", command=self.read_info, state="disabled")
        self.read_btn.pack(side="left", padx=6)
        self.disconnect_btn = ttk.Button(row, text="Déconnecter", command=self.disconnect, state="disabled")
        self.disconnect_btn.pack(side="left")

        ttk.Label(body, textvariable=self.status, wraplength=720).pack(anchor="w", pady=4)
        ttk.Label(body, textvariable=self.device, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 10))

        box = ttk.LabelFrame(body, text="Configuration du bracelet", padding=10)
        box.pack(fill="x", pady=6)
        r1 = ttk.Frame(box); r1.pack(fill="x", pady=4)
        ttk.Label(r1, text="Côté :", width=18).pack(side="left")
        ttk.Combobox(r1, textvariable=self.side, values=("LEFT", "RIGHT"),
                     state="readonly", width=16).pack(side="left")
        self.side_btn = ttk.Button(r1, text="Enregistrer le côté", command=self.set_side, state="disabled")
        self.side_btn.pack(side="left", padx=10)

        r2 = ttk.Frame(box); r2.pack(fill="x", pady=4)
        ttk.Label(r2, text="Pair ID :", width=18).pack(side="left")
        ttk.Entry(r2, textvariable=self.pair, width=22).pack(side="left")
        self.pair_btn = ttk.Button(r2, text="Enregistrer le Pair ID", command=self.set_pair, state="disabled")
        self.pair_btn.pack(side="left", padx=10)
        self.clear_btn = ttk.Button(box, text="Effacer le Pair ID", command=self.clear_pair, state="disabled")
        self.clear_btn.pack(anchor="w", pady=5)

        logframe = ttk.LabelFrame(body, text="Informations et journal", padding=8)
        logframe.pack(fill="both", expand=True, pady=8)
        self.logbox = tk.Text(logframe, height=14, wrap="word", font=("Consolas", 10), state="disabled")
        self.logbox.pack(fill="both", expand=True)
        ttk.Label(body, text="Les modifications sont vérifiées par une nouvelle lecture INFO.",
                  foreground="#555").pack(anchor="w")
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _loop_worker(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def ui(self, fn, *args, **kwargs):
        self.root.after(0, lambda: fn(*args, **kwargs))

    def log(self, text):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", text + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def controls(self):
        connected = bool(self.client and self.client.is_connected)
        normal = "normal" if connected and not self.busy else "disabled"
        for widget in (self.read_btn, self.side_btn, self.pair_btn, self.clear_btn):
            widget.configure(state=normal)
        self.disconnect_btn.configure(state=normal)
        self.scan_btn.configure(state="disabled" if self.busy else "normal")

    def run_task(self, coro):
        if self.busy:
            coro.close()
            return
        self.busy = True
        self.controls()
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        def done(f):
            try:
                f.result()
            except Exception as exc:
                self.ui(self.log, "ERREUR : " + str(exc))
                self.ui(self.status.set, "Erreur : " + str(exc))
            finally:
                self.busy = False
                self.ui(self.controls)
        future.add_done_callback(done)

    def scan(self):
        self.status.set("Recherche BLE pendant 8 secondes…")
        self.run_task(self.scan_async())

    async def scan_async(self):
        self.ui(self.log, "Scan BLE…")
        devices = await BleakScanner.discover(timeout=8, return_adv=True)
        target = None
        for address, (dev, adv) in devices.items():
            name = adv.local_name or dev.name or ""
            uuids = [x.lower() for x in (adv.service_uuids or [])]
            if name == NAME or SERVICE in uuids:
                target = dev
                self.ui(self.log, f"Appareil trouvé : {name or NAME} — {address}")
                break
        if target is None:
            raise RuntimeError("SmartPuncher introuvable. Vérifie son alimentation et le Bluetooth du PC.")
        self.ui(self.status.set, "Connexion au bracelet…")
        self.client = BleakClient(target, timeout=15)
        await self.client.connect()
        if not self.client.is_connected:
            self.client = None
            raise RuntimeError("Connexion BLE impossible.")
        self.rx = Reassembler()
        self.ui(self.device.set, f"Connecté : {target.name or NAME} — {target.address}")
        self.ui(self.log, "Connexion BLE établie.")
        if SERVICE not in [s.uuid.lower() for s in self.client.services]:
            raise RuntimeError("Service GATT SmartPuncher absent.")
        self.ui(self.log, "Service GATT SmartPuncher : présent")
        await self.client.start_notify(RESPONSE, self.on_notify)
        self.ui(self.log, "Notifications RESPONSE activées.")
        await self.read_async()

    def on_notify(self, sender, data):
        if self.rx:
            self.rx.feed(bytearray(data))

    async def read_async(self):
        raw = await self.client.read_gatt_char(INFO)
        data = json.loads(raw.decode("utf-8"))
        self.ui(self.log, "Lecture INFO réussie :\n" + json.dumps(data, indent=2, ensure_ascii=False))
        self.ui(self.side.set, data.get("side") if data.get("side") in ("LEFT", "RIGHT") else "LEFT")
        self.ui(self.pair.set, data.get("pair_id") or "")
        self.ui(self.status.set, "Connecté — informations à jour.")

    def read_info(self):
        if not self.client or not self.client.is_connected:
            messagebox.showwarning("Non connecté", "Connecte d'abord un bracelet.")
            return
        self.ui(self.log, "Nouvelle lecture INFO…")
        self.run_task(self.read_async())

    async def command(self, name, params=None):
        if not self.client or not self.client.is_connected:
            raise RuntimeError("Aucun bracelet connecté.")
        self.request_id += 1
        self.message_id = (self.message_id + 1) & 0xFF
        request = {"protocol_version": 1, "request_id": self.request_id,
                   "command": name, "params": params or {}}
        payload = json.dumps(request, separators=(",", ":")).encode("utf-8")
        count = (len(payload) + FRAGMENT_SIZE - 1) // FRAGMENT_SIZE
        while not self.rx.queue.empty():
            try: self.rx.queue.get_nowait()
            except asyncio.QueueEmpty: break
        for index in range(count):
            part = payload[index * FRAGMENT_SIZE:(index + 1) * FRAGMENT_SIZE]
            packet = bytes((self.message_id, index, count)) + part
            await self.client.write_gatt_char(COMMAND, packet, response=True)
            await asyncio.sleep(0.012)
        try:
            response = json.loads(await asyncio.wait_for(self.rx.queue.get(), timeout=8))
        except asyncio.TimeoutError:
            raise RuntimeError("Aucune réponse du bracelet. Notifications ou protocole à vérifier.")
        self.ui(self.log, f"Réponse {name} :\n" + json.dumps(response, indent=2, ensure_ascii=False))
        if response.get("request_id") != self.request_id:
            raise RuntimeError("Identifiant de réponse inattendu.")
        if response.get("status") != "OK":
            raise RuntimeError("Commande refusée : " + str(response.get("error")))
        return response

    def set_side(self):
        value = self.side.get()
        self.ui(self.log, f"Commande SET_SIDE : {value}")
        self.run_task(self.set_side_async(value))

    async def set_side_async(self, value):
        await self.command("SET_SIDE", {"side": value})
        await self.read_async()
        self.ui(self.status.set, f"Côté {value} enregistré et relu.")

    def set_pair(self):
        value = self.pair.get().strip()
        if not value.startswith("PAIR-") or not 6 <= len(value) <= 32:
            messagebox.showwarning("Pair ID invalide", "Il doit commencer par PAIR- et contenir 6 à 32 caractères.")
            return
        self.ui(self.log, f"Commande SET_PAIR_ID : {value}")
        self.run_task(self.set_pair_async(value))

    async def set_pair_async(self, value):
        await self.command("SET_PAIR_ID", {"pair_id": value})
        await self.read_async()
        self.ui(self.status.set, "Pair ID enregistré et relu.")

    def clear_pair(self):
        if not messagebox.askyesno("Confirmation", "Effacer le Pair ID de ce bracelet ?"):
            return
        self.run_task(self.clear_pair_async())

    async def clear_pair_async(self):
        await self.command("CLEAR_PAIR")
        await self.read_async()
        self.ui(self.status.set, "Pair ID effacé et vérifié.")

    def disconnect(self):
        if self.client:
            self.run_task(self.disconnect_async())

    async def disconnect_async(self):
        try:
            await self.client.stop_notify(RESPONSE)
        except Exception:
            pass
        await self.client.disconnect()
        self.client = None
        self.rx = None
        self.ui(self.device.set, "Aucun bracelet connecté")
        self.ui(self.status.set, "Déconnecté.")
        self.ui(self.log, "Déconnexion effectuée.")

    def close(self):
        async def shutdown():
            if self.client and self.client.is_connected:
                try: await self.client.stop_notify(RESPONSE)
                except Exception: pass
                await self.client.disconnect()
        try:
            asyncio.run_coroutine_threadsafe(shutdown(), self.loop).result(timeout=3)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
