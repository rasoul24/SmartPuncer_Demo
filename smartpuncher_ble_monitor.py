
import asyncio
import struct
import time

from bleak import BleakScanner, BleakClient

DEVICE_NAME = "SmartPuncher-Sense"

SERVICE_UUID = "7b2a1001-6d3f-4c8a-9b21-5e8f4a1c0001"

CHARACTERISTIC_UUID = (
    "7b2a1002-6d3f-4c8a-9b21-5e8f4a1c0001"
)


def on_data(sender, data):
    if len(data) != 12:
        print(f"Paquet incorrect : {len(data)} octets")
        return

    # Décodage des six valeurs int16
    values = struct.unpack("<6h", data)

    ax = values[0] / 1000.0
    ay = values[1] / 1000.0
    az = values[2] / 1000.0

    gx = values[3] / 10.0
    gy = values[4] / 10.0
    gz = values[5] / 10.0

    magnitude = (ax**2 + ay**2 + az**2) ** 0.5

    print(
        f"\r"
        f"ACC  X:{ax:7.2f}  Y:{ay:7.2f}  Z:{az:7.2f} m/s² | "
        f"GYRO X:{gx:7.1f} Y:{gy:7.1f} Z:{gz:7.1f} °/s | "
        f"NORME:{magnitude:6.2f}",
        end="",
        flush=True
    )


async def main():

    print("======================================")
    print(" SMARTPUNCHER - BLE MONITOR V1")
    print("======================================")

    print("\nRecherche de la XIAO Sense...")

    device = await BleakScanner.find_device_by_name(
        DEVICE_NAME,
        timeout=15.0
    )

    if device is None:
        print("\nCarte introuvable.")
        print("Vérifie qu'elle est alimentée et que le BLE est actif.")
        return

    print(f"\nCarte trouvée : {device.name}")
    print("Connexion BLE...")

    async with BleakClient(device) as client:

        print("Connecté !")

        await client.start_notify(
            CHARACTERISTIC_UUID,
            on_data
        )

        print("\nRéception des accélérations en direct.")
        print("Bouge doucement la carte pour observer les valeurs.")
        print("Appuie sur CTRL+C pour arrêter.\n")

        try:
            while True:
                await asyncio.sleep(1)

        except asyncio.CancelledError:
            pass

        finally:
            await client.stop_notify(CHARACTERISTIC_UUID)


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\n\nArrêt du moniteur SmartPuncher.")
