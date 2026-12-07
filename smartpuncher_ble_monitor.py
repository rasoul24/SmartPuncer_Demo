
import asyncio
import struct
import threading
import time
from collections import deque

import matplotlib.pyplot as plt
import matplotlib.animation as animation
from bleak import BleakScanner, BleakClient


# ============================================================
# CONFIGURATION SMARTPUNCHER
# ============================================================

DEVICE_NAME = "SmartPuncher-Sense"

SERVICE_UUID = "7b2a1001-6d3f-4c8a-9b21-5e8f4a1c0001"
CHARACTERISTIC_UUID = "7b2a1002-6d3f-4c8a-9b21-5e8f4a1c0001"

# Seuils expérimentaux de détection
ACC_THRESHOLD = 0.35
GYRO_THRESHOLD = 100.0

ACC_RELEASE = 0.15
GYRO_RELEASE = 45.0

RECOVERY_SECONDS = 0.20
CROSS_WINDOW = 0.18

# Affichage
MAX_POINTS = 600
WINDOW_SECONDS = 10

# Nombre maximum de capteurs
MAX_SENSORS = 2


# ============================================================
# DONNÉES DES CAPTEURS
# ============================================================

class Sensor:

    def __init__(self, name):

        self.name = name

        self.times = deque(maxlen=MAX_POINTS)

        self.acc_dynamic = deque(maxlen=MAX_POINTS)

        self.ax_values = deque(maxlen=MAX_POINTS)
        self.ay_values = deque(maxlen=MAX_POINTS)
        self.az_values = deque(maxlen=MAX_POINTS)

        self.gx_values = deque(maxlen=MAX_POINTS)
        self.gy_values = deque(maxlen=MAX_POINTS)
        self.gz_values = deque(maxlen=MAX_POINTS)

        self.gravity = None

        self.armed = True
        self.last_activity = 0
        self.last_trigger = 0

        self.punch_count = 0

        self.status = "EN GARDE"

        self.last_data_time = 0

        self.lock = threading.Lock()


sensors = []

global_movements = 0


# ============================================================
# TRAITEMENT DES DONNÉES IMU
# ============================================================

def process_data(sensor, data):

    global global_movements

    if len(data) != 12:
        return

    # Décodage des 6 valeurs int16
    values = struct.unpack("<6h", data)

    ax = values[0] / 1000.0
    ay = values[1] / 1000.0
    az = values[2] / 1000.0

    gx = values[3] / 10.0
    gy = values[4] / 10.0
    gz = values[5] / 10.0

    now = time.monotonic()

    # --------------------------------------------------------
    # Estimation de la gravité
    # --------------------------------------------------------

    if sensor.gravity is None:
        sensor.gravity = [ax, ay, az]

    alpha = 0.03

    sensor.gravity[0] += alpha * (ax - sensor.gravity[0])
    sensor.gravity[1] += alpha * (ay - sensor.gravity[1])
    sensor.gravity[2] += alpha * (az - sensor.gravity[2])

    dax = ax - sensor.gravity[0]
    day = ay - sensor.gravity[1]
    daz = az - sensor.gravity[2]

    dynamic_acc = (dax**2 + day**2 + daz**2)**0.5

    gyro_norm = (gx**2 + gy**2 + gz**2)**0.5

    active = (
        dynamic_acc > ACC_THRESHOLD
        and gyro_norm > GYRO_THRESHOLD
    )

    quiet = (
        dynamic_acc < ACC_RELEASE
        and gyro_norm < GYRO_RELEASE
    )

    # --------------------------------------------------------
    # Détection d'activité simultanée
    # --------------------------------------------------------

    if active:
        sensor.last_activity = now

    other_activity = False

    for other in sensors:

        if other is sensor:
            continue

        if now - other.last_activity < CROSS_WINDOW:
            other_activity = True

    # --------------------------------------------------------
    # Détection expérimentale d'un coup
    # --------------------------------------------------------

    if sensor.armed and active:

        if other_activity:

            sensor.status = "MOUVEMENT GLOBAL"
            global_movements += 1

        else:

            sensor.punch_count += 1
            sensor.status = "COUP DETECTE"
            sensor.last_trigger = now

        sensor.armed = False

    # Réarmement après retour au calme
    if not sensor.armed:

        if quiet:

            if sensor.last_data_time == 0:
                sensor.last_data_time = now

            if now - sensor.last_data_time >= RECOVERY_SECONDS:

                sensor.armed = True
                sensor.status = "EN GARDE"

        else:

            sensor.last_data_time = now

    # --------------------------------------------------------
    # Enregistrement des données pour les graphiques
    # --------------------------------------------------------

    elapsed = time.time()

    with sensor.lock:

        sensor.times.append(elapsed)

        sensor.acc_dynamic.append(dynamic_acc)

        sensor.ax_values.append(ax)
        sensor.ay_values.append(ay)
        sensor.az_values.append(az)

        sensor.gx_values.append(gx)
        sensor.gy_values.append(gy)
        sensor.gz_values.append(gz)


# ============================================================
# CONNEXION BLE
# ============================================================

async def connect_sensor(device, sensor):

    print(f"[BLE] Connexion à {device.name}...")

    try:

        async with BleakClient(device) as client:

            print(f"[BLE] {sensor.name} connecté !")

            def notification_handler(sender, data):

                process_data(sensor, data)

            await client.start_notify(
                CHARACTERISTIC_UUID,
                notification_handler
            )

            while client.is_connected:

                await asyncio.sleep(0.1)

    except Exception as error:

        print(f"[BLE] Erreur {sensor.name} : {error}")


async def ble_worker():

    print("\n====================================")
    print(" SMARTPUNCHER - BLE MONITOR V3")
    print("====================================")

    print("[BLE] Recherche des capteurs...")

    devices = await BleakScanner.discover(timeout=5)

    found = []

    for device in devices:

        if device.name and DEVICE_NAME in device.name:

            found.append(device)

    if not found:

        print("[BLE] Aucun capteur SmartPuncher détecté.")
        return

    found = found[:MAX_SENSORS]

    print(f"[BLE] {len(found)} capteur(s) détecté(s).")

    for index, device in enumerate(found):

        sensor = Sensor(f"Capteur {index + 1}")

        sensors.append(sensor)

    tasks = []

    for device, sensor in zip(found, sensors):

        tasks.append(
            asyncio.create_task(
                connect_sensor(device, sensor)
            )
        )

    await asyncio.gather(*tasks)


# ============================================================
# GRAPHIQUES MATPLOTLIB
# ============================================================

plt.ion()

fig, axes = plt.subplots(
    3,
    1,
    figsize=(13, 10)
)

fig.suptitle(
    "SMARTPUNCHER - Analyse IMU en temps réel",
    fontsize=15
)

ax1, ax2, ax3 = axes

ax1.set_title("Accélération dynamique")
ax1.set_ylabel("Accélération (g)")
ax1.grid(True)

ax2.set_title("Accéléromètre - AX / AY / AZ")
ax2.set_ylabel("Accélération (g)")
ax2.grid(True)

ax3.set_title("Gyroscope - GX / GY / GZ")
ax3.set_ylabel("Vitesse angulaire (°/s)")
ax3.set_xlabel("Temps (secondes)")
ax3.grid(True)


# Dictionnaire des courbes
lines = {}


def create_lines():

    for sensor in sensors:

        name = sensor.name

        lines[name] = {

            "acc_dynamic": ax1.plot(
                [], [], label=f"{name}"
            )[0],

            "ax": ax2.plot(
                [], [], label=f"{name} AX"
            )[0],

            "ay": ax2.plot(
                [], [], label=f"{name} AY"
            )[0],

            "az": ax2.plot(
                [], [], label=f"{name} AZ"
            )[0],

            "gx": ax3.plot(
                [], [], label=f"{name} GX"
            )[0],

            "gy": ax3.plot(
                [], [], label=f"{name} GY"
            )[0],

            "gz": ax3.plot(
                [], [], label=f"{name} GZ"
            )[0],
        }

    ax1.legend(loc="upper right")
    ax2.legend(loc="upper right")
    ax3.legend(loc="upper right")


def update_graph(frame):

    for sensor in sensors:

        with sensor.lock:

            if len(sensor.times) < 2:
                continue

            times = list(sensor.times)

            acc_dynamic = list(sensor.acc_dynamic)

            ax_values = list(sensor.ax_values)
            ay_values = list(sensor.ay_values)
            az_values = list(sensor.az_values)

            gx_values = list(sensor.gx_values)
            gy_values = list(sensor.gy_values)
            gz_values = list(sensor.gz_values)

        # Temps relatif : les dernières secondes
        relative_times = [
            t - times[-1] for t in times
        ]

        name = sensor.name
        current_lines = lines[name]

        current_lines["acc_dynamic"].set_data(
            relative_times, acc_dynamic
        )

        current_lines["ax"].set_data(
            relative_times, ax_values
        )

        current_lines["ay"].set_data(
            relative_times, ay_values
        )

        current_lines["az"].set_data(
            relative_times, az_values
        )

        current_lines["gx"].set_data(
            relative_times, gx_values
        )

        current_lines["gy"].set_data(
            relative_times, gy_values
        )

        current_lines["gz"].set_data(
            relative_times, gz_values
        )

    for axis in axes:

        axis.set_xlim(-WINDOW_SECONDS, 0)
        axis.relim()
        axis.autoscale_view(scalex=False, scaley=True)

    status = " | ".join(
        f"{s.name}: {s.status} | Coups: {s.punch_count}"
        for s in sensors
    )

    fig.suptitle(
        "SMARTPUNCHER - " + status,
        fontsize=13
    )

    return []


# ============================================================
# LANCEMENT
# ============================================================

def run_ble():

    asyncio.run(ble_worker())


def main():

    print("[SYSTEME] Démarrage du moniteur...")

    # Démarrage BLE dans un thread séparé
    ble_thread = threading.Thread(
        target=run_ble,
        daemon=True
    )

    ble_thread.start()

    # Attente de la découverte des capteurs
    while not sensors and ble_thread.is_alive():

        plt.pause(0.1)

    if not sensors:

        print("[SYSTEME] Aucun capteur disponible.")
        return

    create_lines()

    ani = animation.FuncAnimation(
        fig,
        update_graph,
        interval=50,
        blit=False,
        cache_frame_data=False
    )

    plt.tight_layout()

    plt.show(block=True)


if __name__ == "__main__":

    main()
