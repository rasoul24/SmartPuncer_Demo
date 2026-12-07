
import asyncio
import math
import struct
import time
from collections import deque

import matplotlib.pyplot as plt
from bleak import BleakScanner, BleakClient


# ============================================================
# CONFIGURATION BLUETOOTH
# ============================================================

DEVICE_NAME = "SmartPuncher-Sense"

CHARACTERISTIC_UUID = (
    "7b2a1002-6d3f-4c8a-9b21-5e8f4a1c0001"
)

MAX_SENSORS = 2


# ============================================================
# PARAMETRES DE DETECTION
# Valeurs experimentales a calibrer
# ============================================================

# Seuils de declenchement
ACC_THRESHOLD = 0.35       # g
GYRO_THRESHOLD = 100.0     # degres/seconde

# Seuils de retour au repos
ACC_RELEASE = 0.15         # g
GYRO_RELEASE = 45.0        # degres/seconde

# Duree pendant laquelle le bras doit rester calme
RECOVERY_SECONDS = 0.20

# Attente avant validation d'une frappe
# Permet de verifier si l'autre bras bouge aussi
CROSS_WINDOW = 0.18

# Historique des mouvements
PLOT_SECONDS = 10
MAX_POINTS = 600


# ============================================================
# CAPTEUR
# ============================================================

class Sensor:

    def __init__(self, label):

        self.label = label

        self.times = deque(maxlen=MAX_POINTS)

        self.ax = deque(maxlen=MAX_POINTS)
        self.ay = deque(maxlen=MAX_POINTS)
        self.az = deque(maxlen=MAX_POINTS)

        self.dynamic_acc = deque(maxlen=MAX_POINTS)
        self.gyro_norm = deque(maxlen=MAX_POINTS)

        self.last_activity = None

        # Estimation de la gravite
        self.gravity = None
        self.gravity_alpha = 0.03

        # Machine a etats
        self.armed = True
        self.pending_time = None
        self.suppressed = False

        self.quiet_since = None

        self.punch_count = 0
        self.packet_count = 0

    def process(self, data, now):

        if len(data) != 12:
            return

        values = struct.unpack("<6h", data)

        # Accelerometre en g
        ax = values[0] / 1000.0
        ay = values[1] / 1000.0
        az = values[2] / 1000.0

        # Gyroscope en degres/seconde
        gx = values[3] / 10.0
        gy = values[4] / 10.0
        gz = values[5] / 10.0

        # ----------------------------------------------------
        # ESTIMATION DE LA GRAVITE
        # ----------------------------------------------------

        if self.gravity is None:
            self.gravity = [ax, ay, az]

        else:
            for i, value in enumerate([ax, ay, az]):
                self.gravity[i] += (
                    self.gravity_alpha
                    * (value - self.gravity[i])
                )

        # On retire la composante lente de gravite
        dx = ax - self.gravity[0]
        dy = ay - self.gravity[1]
        dz = az - self.gravity[2]

        # Acceleration dynamique
        dynamic = math.sqrt(dx**2 + dy**2 + dz**2)

        # Norme du gyroscope
        rotation = math.sqrt(gx**2 + gy**2 + gz**2)

        # ----------------------------------------------------
        # STOCKAGE
        # ----------------------------------------------------

        self.times.append(now)

        self.ax.append(ax)
        self.ay.append(ay)
        self.az.append(az)

        self.dynamic_acc.append(dynamic)
        self.gyro_norm.append(rotation)

        self.packet_count += 1

        # ----------------------------------------------------
        # DETECTION D'ACTIVITE
        # ----------------------------------------------------

        active = (
            dynamic >= ACC_THRESHOLD
            and rotation >= GYRO_THRESHOLD
        )

        if active:
            self.last_activity = now
            self.quiet_since = None

        # ----------------------------------------------------
        # REARMEMENT APRES LE RETOUR EN GARDE
        # ----------------------------------------------------

        quiet = (
            dynamic < ACC_RELEASE
            and rotation < GYRO_RELEASE
        )

        if quiet:

            if self.quiet_since is None:
                self.quiet_since = now

            elif now - self.quiet_since >= RECOVERY_SECONDS:

                if not self.armed:
                    print(
                        f"[{self.label}] "
                        "Retour au repos : detection reactivee."
                    )

                self.armed = True
                self.pending_time = None
                self.suppressed = False

        else:
            self.quiet_since = None

        # ----------------------------------------------------
        # NOUVELLE FRAPPE CANDIDATE
        # ----------------------------------------------------

        if active and self.armed:

            self.pending_time = now
            self.armed = False
            self.suppressed = False

            print(
                f"[{self.label}] "
                "Mouvement candidat detecte..."
            )


# ============================================================
# SMARTPUNCHER DUO
# ============================================================

class SmartPuncherDuo:

    def __init__(self):

        self.sensors = {}

        self.start_time = time.monotonic()

        self.total_punches = 0
        self.global_movements = 0

        self.fig = None
        self.axes = None

        self.lines = {}

    def add_sensor(self, label):

        self.sensors[label] = Sensor(label)

    # --------------------------------------------------------
    # RECEPTION DES DONNEES
    # --------------------------------------------------------

    def receive(self, label, sender, data):

        now = time.monotonic()

        sensor = self.sensors[label]

        sensor.process(data, now)

        # ----------------------------------------------------
        # COMPARAISON DES DEUX CAPTEURS
        # ----------------------------------------------------

        if len(self.sensors) == 2:

            other_label = next(
                name for name in self.sensors
                if name != label
            )

            other = self.sensors[other_label]

            current_active = (
                sensor.last_activity is not None
                and now - sensor.last_activity < 0.08
            )

            other_active = (
                other.last_activity is not None
                and now - other.last_activity < CROSS_WINDOW
            )

            # Si les deux bras bougent dans une fenetre
            # temporelle proche, on suspecte un mouvement global.
            if current_active and other_active:

                for item in self.sensors.values():

                    if item.pending_time is not None:

                        if abs(
                            item.pending_time
                            - now
                        ) <= CROSS_WINDOW:

                            item.suppressed = True

        # ----------------------------------------------------
        # VALIDATION DIFFEREE DES CANDIDATS
        # ----------------------------------------------------

        for name, item in self.sensors.items():

            if item.pending_time is None:
                continue

            if now - item.pending_time < CROSS_WINDOW:
                continue

            candidate_time = item.pending_time

            if item.suppressed:

                self.global_movements += 1

                print(
                    "\nMOUVEMENT GLOBAL SUSPECTE "
                    f"({name}) - frappe non comptee."
                )

            else:

                item.punch_count += 1
                self.total_punches += 1

                print(
                    f"\n🥊 FRAPPE {name.upper()} ! "
                    f"Total : {self.total_punches}"
                )

            item.pending_time = None

    # --------------------------------------------------------
    # GRAPHIQUES
    # --------------------------------------------------------

    def create_plot(self):

        plt.ion()

        self.fig, self.axes = plt.subplots(
            3,
            1,
            figsize=(13, 9),
            sharex=True
        )

        self.fig.canvas.manager.set_window_title(
            "SmartPuncher Duo V3"
        )

        self.fig.suptitle(
            "SMARTPUNCHER DUO - ANALYSE DES MOUVEMENTS",
            fontsize=15
        )

        self.ax_dynamic = self.axes[0]
        self.ax_axes = self.axes[1]
        self.ax_gyro = self.axes[2]

        self.ax_dynamic.set_title(
            "Acceleration dynamique"
        )

        self.ax_dynamic.set_ylabel("g")
        self.ax_dynamic.grid(True)

        self.ax_axes.set_title(
            "Accelerometre X / Y / Z"
        )

        self.ax_axes.set_ylabel("g")
        self.ax_axes.grid(True)

        self.ax_gyro.set_title(
            "Norme du gyroscope"
        )

        self.ax_gyro.set_ylabel("deg/s")
        self.ax_gyro.set_xlabel("Temps (s)")
        self.ax_gyro.grid(True)

        colors = ["tab:blue", "tab:orange"]

        for index, (label, sensor) in enumerate(
            self.sensors.items()
        ):

            color = colors[index]

            self.lines[label + "_dynamic"], = (
                self.ax_dynamic.plot(
                    [], [],
                    label=label
                )
            )

            self.lines[label + "_ax"], = (
                self.ax_axes.plot(
                    [], [],
                    label=label + " X"
                )
            )

            self.lines[label + "_ay"], = (
                self.ax_axes.plot(
                    [], [],
                    label=label + " Y"
                )
            )

            self.lines[label + "_az"], = (
                self.ax_axes.plot(
                    [], [],
                    label=label + " Z"
                )
            )

            self.lines[label + "_gyro"], = (
                self.ax_gyro.plot(
                    [], [],
                    label=label
                )
            )

        self.ax_dynamic.axhline(
            ACC_THRESHOLD,
            linestyle="--",
            color="red",
            label="Seuil acceleration"
        )

        self.ax_gyro.axhline(
            GYRO_THRESHOLD,
            linestyle="--",
            color="red",
            label="Seuil rotation"
        )

        self.ax_dynamic.legend()
        self.ax_axes.legend()
        self.ax_gyro.legend()

        self.fig.tight_layout(rect=[0, 0, 1, 0.95])

        plt.show(block=False)

    # --------------------------------------------------------
    # ACTUALISATION
    # --------------------------------------------------------

    def update_plot(self):

        for label, sensor in self.sensors.items():

            if not sensor.times:
                continue

            t = [
                value - self.start_time
                for value in sensor.times
            ]

            self.lines[label + "_dynamic"].set_data(
                t,
                list(sensor.dynamic_acc)
            )

            self.lines[label + "_ax"].set_data(
                t,
                list(sensor.ax)
            )

            self.lines[label + "_ay"].set_data(
                t,
                list(sensor.ay)
            )

            self.lines[label + "_az"].set_data(
                t,
                list(sensor.az)
            )

            self.lines[label + "_gyro"].set_data(
                t,
                list(sensor.gyro_norm)
            )

        latest = max(
            (
                sensor.times[-1]
                for sensor in self.sensors.values()
                if sensor.times
            ),
            default=self.start_time
        )

        right = latest - self.start_time
        left = max(0, right - PLOT_SECONDS)

        for axis in self.axes:

            axis.set_xlim(
                left,
                max(PLOT_SECONDS, right)
            )

            axis.relim()
            axis.autoscale_view(
                scalex=False,
                scaley=True
            )

        left_count = self.sensors.get("GAUCHE")
        right_count = self.sensors.get("DROITE")

        left_value = (
            left_count.punch_count
            if left_count else 0
        )

        right_value = (
            right_count.punch_count
            if right_count else 0
        )

        self.fig.suptitle(
            "SMARTPUNCHER DUO V3 | "
            f"TOTAL : {self.total_punches} | "
            f"GAUCHE : {left_value} | "
            f"DROITE : {right_value} | "
            f"MOUVEMENTS GLOBAUX : {self.global_movements}"
        )

        self.fig.canvas.draw_idle()
        self.fig.canvas.flush_events()


# ============================================================
# CONNEXION BLE
# ============================================================

async def main():

    print("====================================")
    print("SMARTPUNCHER DUO - MONITOR V3")
    print("====================================")

    print("Recherche des capteurs SmartPuncher...")

    devices = await BleakScanner.discover(
        timeout=10.0
    )

    found = [
        device for device in devices
        if device.name
        and DEVICE_NAME in device.name
    ]

    if not found:

        print("Aucun capteur SmartPuncher detecte.")
        return

    found = sorted(
        found,
        key=lambda device: device.address
    )[:MAX_SENSORS]

    print(f"{len(found)} capteur(s) detecte(s).")

    monitor = SmartPuncherDuo()

    labels = ["GAUCHE", "DROITE"]

    clients = []

    for index, device in enumerate(found):

        label = labels[index]

        monitor.add_sensor(label)

        print(
            f"Connexion {label} : {device.name} "
            f"({device.address})"
        )

        client = BleakClient(device)

        await client.connect()

        if not client.is_connected:

            print(f"Echec de connexion : {label}")
            continue

        await client.start_notify(
            CHARACTERISTIC_UUID,
            lambda sender, data, side=label:
                monitor.receive(side, sender, data)
        )

        clients.append(client)

        print(f"{label} connecte !")

    if not clients:

        print("Aucun capteur connecte.")
        return

    monitor.create_plot()

    if len(clients) == 1:

        print(
            "MODE MONOCAPTEUR : "
            "la comparaison gauche/droite est desactivee."
        )

    else:

        print(
            "MODE DUO : comparaison des deux capteurs activee."
        )

    print("Graphiques en direct.")
    print("Ferme la fenetre graphique pour terminer.")

    try:

        while plt.fignum_exists(monitor.fig.number):

            monitor.update_plot()

            plt.pause(0.001)

            await asyncio.sleep(0.02)

    finally:

        for client in clients:

            if client.is_connected:
                await client.stop_notify(
                    CHARACTERISTIC_UUID
                )

                await client.disconnect()

        plt.close("all")

        print("\n========== BILAN ==========")
        print(
            "Total frappes :",
            monitor.total_punches
        )

        for label, sensor in monitor.sensors.items():

            print(
                label,
                ":",
                sensor.punch_count,
                "frappe(s)"
            )

        print(
            "Mouvements globaux suspects :",
            monitor.global_movements
        )


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nArret du moniteur.")

