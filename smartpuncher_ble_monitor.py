
import asyncio
import math
import struct
import time
from collections import deque

import matplotlib.pyplot as plt
from bleak import BleakScanner, BleakClient


# ============================================================
# CONFIGURATION SMARTPUNCHER
# ============================================================

DEVICE_NAME = "SmartPuncher-Sense"

SERVICE_UUID = "7b2a1001-6d3f-4c8a-9b21-5e8f4a1c0001"
CHARACTERISTIC_UUID = "7b2a1002-6d3f-4c8a-9b21-5e8f4a1c0001"

# Fenetre temporelle du graphique
WINDOW_SECONDS = 10

# Nombre maximum de mesures conservees
MAX_POINTS = 600

# Frequence d'envoi du firmware : environ 50 Hz
EXPECTED_RATE = 50

# ============================================================
# PARAMETRES DE DETECTION DES COUPS
# A ajuster apres les premiers essais
# ============================================================

# Acceleration dynamique minimale en g
ACC_THRESHOLD = 1.2

# Rotation minimale en degres/seconde
GYRO_THRESHOLD = 180.0

# Temps minimal entre deux coups comptes
COOLDOWN_SECONDS = 0.35


# ============================================================
# MONITEUR
# ============================================================

class SmartPuncherMonitor:

    def __init__(self):

        self.start_time = time.monotonic()

        self.timestamps = deque(maxlen=MAX_POINTS)

        self.ax_values = deque(maxlen=MAX_POINTS)
        self.ay_values = deque(maxlen=MAX_POINTS)
        self.az_values = deque(maxlen=MAX_POINTS)

        self.acc_dynamic = deque(maxlen=MAX_POINTS)
        self.gyro_magnitude = deque(maxlen=MAX_POINTS)

        self.gx_values = deque(maxlen=MAX_POINTS)
        self.gy_values = deque(maxlen=MAX_POINTS)
        self.gz_values = deque(maxlen=MAX_POINTS)

        self.punch_count = 0
        self.last_punch_time = 0
        self.trigger_latched = False

        self.last_packet_time = None
        self.packet_count = 0

        self.fig = None
        self.lines = {}

    # --------------------------------------------------------
    # RECEPTION BLE
    # --------------------------------------------------------

    def on_data(self, sender, data):

        if len(data) != 12:
            print(f"Paquet incorrect : {len(data)} octets")
            return

        # Six entiers signes de 16 bits
        values = struct.unpack("<6h", data)

        # Acceleration en g
        ax = values[0] / 1000.0
        ay = values[1] / 1000.0
        az = values[2] / 1000.0

        # Rotation en degres/seconde
        gx = values[3] / 10.0
        gy = values[4] / 10.0
        gz = values[5] / 10.0

        # Norme de l'acceleration
        acc_norm = math.sqrt(ax**2 + ay**2 + az**2)

        # Approximation de l'acceleration dynamique
        # On retire 1 g pour compenser la gravite au repos
        dynamic_acc = abs(acc_norm - 1.0)

        # Norme de la vitesse angulaire
        gyro_norm = math.sqrt(gx**2 + gy**2 + gz**2)

        now = time.monotonic()
        elapsed = now - self.start_time

        # Stockage des donnees
        self.timestamps.append(elapsed)

        self.ax_values.append(ax)
        self.ay_values.append(ay)
        self.az_values.append(az)

        self.acc_dynamic.append(dynamic_acc)
        self.gyro_magnitude.append(gyro_norm)

        self.gx_values.append(gx)
        self.gy_values.append(gy)
        self.gz_values.append(gz)

        self.packet_count += 1
        self.last_packet_time = now

        # Detection du coup
        self.detect_punch(dynamic_acc, gyro_norm, now)

    # --------------------------------------------------------
    # DETECTION DES COUPS
    # --------------------------------------------------------

    def detect_punch(self, dynamic_acc, gyro_norm, now):

        # Les deux seuils doivent etre depasses
        active = (
            dynamic_acc >= ACC_THRESHOLD
            and gyro_norm >= GYRO_THRESHOLD
        )

        # Rearmer la detection lorsque le mouvement intense cesse
        if not active:
            self.trigger_latched = False
            return

        # Eviter de compter plusieurs fois le meme mouvement
        if self.trigger_latched:
            return

        self.trigger_latched = True

        # Temps minimal entre deux detections
        if now - self.last_punch_time < COOLDOWN_SECONDS:
            return

        self.punch_count += 1
        self.last_punch_time = now

        print(
            f"\n🥊 COUP DETECTE ! "
            f"Total : {self.punch_count} | "
            f"Acc dynamique : {dynamic_acc:.2f} g | "
            f"Rotation : {gyro_norm:.1f} °/s"
        )

    # --------------------------------------------------------
    # CREATION DES GRAPHIQUES
    # --------------------------------------------------------

    def create_plot(self):

        plt.ion()

        self.fig, axes = plt.subplots(
            3,
            1,
            figsize=(12, 9),
            sharex=True
        )

        self.fig.canvas.manager.set_window_title(
            "SmartPuncher - BLE Monitor V2"
        )

        self.fig.suptitle(
            "SMARTPUNCHER - ANALYSE DES COUPS",
            fontsize=16,
            fontweight="bold"
        )

        self.ax_acc = axes[0]
        self.ax_dynamic = axes[1]
        self.ax_gyro = axes[2]

        # Graphique acceleration X/Y/Z
        self.lines["ax"], = self.ax_acc.plot([], [], label="X")
        self.lines["ay"], = self.ax_acc.plot([], [], label="Y")
        self.lines["az"], = self.ax_acc.plot([], [], label="Z")

        self.ax_acc.set_ylabel("Acceleration (g)")
        self.ax_acc.set_title("Accelerometre - 3 axes")
        self.ax_acc.legend(loc="upper left")
        self.ax_acc.grid(True)

        # Graphique acceleration dynamique
        self.lines["dynamic"], = self.ax_dynamic.plot(
            [], [],
            label="Acceleration dynamique"
        )

        self.ax_dynamic.axhline(
            ACC_THRESHOLD,
            linestyle="--",
            label=f"Seuil : {ACC_THRESHOLD} g"
        )

        self.ax_dynamic.set_ylabel("Acceleration (g)")
        self.ax_dynamic.set_title("Detection des impacts")
        self.ax_dynamic.legend(loc="upper left")
        self.ax_dynamic.grid(True)

        # Graphique gyroscope
        self.lines["gyro"], = self.ax_gyro.plot(
            [], [],
            label="Norme gyroscope"
        )

        self.ax_gyro.axhline(
            GYRO_THRESHOLD,
            linestyle="--",
            label=f"Seuil : {GYRO_THRESHOLD} °/s"
        )

        self.ax_gyro.set_ylabel("Rotation (°/s)")
        self.ax_gyro.set_xlabel("Temps (secondes)")
        self.ax_gyro.set_title("Gyroscope - intensite de rotation")
        self.ax_gyro.legend(loc="upper left")
        self.ax_gyro.grid(True)

        self.fig.tight_layout(rect=[0, 0, 1, 0.96])

        plt.show(block=False)

    # --------------------------------------------------------
    # MISE A JOUR DES GRAPHIQUES
    # --------------------------------------------------------

    def update_plot(self):

        if not self.timestamps:
            return

        t = list(self.timestamps)

        self.lines["ax"].set_data(t, list(self.ax_values))
        self.lines["ay"].set_data(t, list(self.ay_values))
        self.lines["az"].set_data(t, list(self.az_values))

        self.lines["dynamic"].set_data(
            t,
            list(self.acc_dynamic)
        )

        self.lines["gyro"].set_data(
            t,
            list(self.gyro_magnitude)
        )

        # Affichage des 10 dernieres secondes
        right = t[-1]
        left = max(0, right - WINDOW_SECONDS)

        for axis in (
            self.ax_acc,
            self.ax_dynamic,
            self.ax_gyro
        ):
            axis.set_xlim(left, max(WINDOW_SECONDS, right))

            axis.relim()
            axis.autoscale_view(scalex=False, scaley=True)

        self.fig.suptitle(
            f"SMARTPUNCHER - COUPS DETECTES : {self.punch_count}",
            fontsize=16,
            fontweight="bold"
        )

        self.fig.canvas.draw_idle()
        self.fig.canvas.flush_events()


# ============================================================
# CONNEXION BLUETOOTH
# ============================================================

async def main():

    monitor = SmartPuncherMonitor()

    print("========================================")
    print("SMARTPUNCHER - BLE MONITOR V2")
    print("========================================")

    print("Recherche de la XIAO Sense...")

    device = await BleakScanner.find_device_by_name(
        DEVICE_NAME,
        timeout=20.0
    )

    if device is None:
        print("Carte introuvable.")
        print("Verifie que le firmware BLE est bien televerse.")
        return

    print(f"Carte trouvee : {device.name}")

    monitor.create_plot()

    try:

        async with BleakClient(device) as client:

            print("Connexion Bluetooth reussie !")

            await client.start_notify(
                CHARACTERISTIC_UUID,
                monitor.on_data
            )

            print("Reception des donnees en direct.")
            print("Fais des mouvements progressifs pour commencer.")
            print("Ferme la fenetre graphique pour arreter.")

            try:

                while plt.fignum_exists(monitor.fig.number):

                    monitor.update_plot()

                    plt.pause(0.001)

                    await asyncio.sleep(0.02)

            finally:

                if client.is_connected:
                    await client.stop_notify(
                        CHARACTERISTIC_UUID
                    )

    except Exception as error:

        print(f"Erreur Bluetooth : {error}")

    finally:

        plt.close("all")

        print("\n========================================")
        print("SESSION TERMINEE")
        print(f"Nombre de coups detectes : {monitor.punch_count}")
        print(f"Nombre de paquets recus : {monitor.packet_count}")
        print("========================================")


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nArret du moniteur SmartPuncher.")
