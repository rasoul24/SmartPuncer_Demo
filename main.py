
import numpy as np
import matplotlib.pyplot as plt

# =================================
# SMARTPUNCHER - SIMULATEUR V1
# =================================

FS = 200                  # 200 mesures / seconde (fréquence)
DURATION = 5               # Durée de simulation
THRESHOLD = 10             # Seuil de détection (m/s²)

t = np.arange(0, DURATION, 1 / FS)

# Bruit de fond du capteur
rng = np.random.default_rng(7)
acc = rng.normal(0, 0.8, (len(t), 3))

# Simulation des coups :
# (instant, accélération maximale, direction XYZ)
punches = [
    (0.2, 38, [1.0, 0.15, 0.05]),
    (0.6, 30, [1.0, 0.2, 0.05]),
    (1.5, 32, [1.0, 0.35, 0.05]),  # Jab
    (2.2, 58, [0.85, 0.45, 0.1]),  # Cross
    (3.9, 46, [0.3, 0.9, 0.2])     # Hook
]

for center, peak, direction in punches:
    direction = np.array(direction, dtype=float)
    direction /= np.linalg.norm(direction)

    sigma = 0.055
    pulse = peak * np.exp(
        -0.5 * ((t - center) / sigma) ** 2
    )

    acc += pulse[:, None] * direction[None, :]

# Norme de l'accélération 3D
magnitude = np.linalg.norm(acc, axis=1)

# =================================
# DÉTECTION AUTOMATIQUE DES COUPS
# =================================

active = magnitude > THRESHOLD

edges = np.diff(np.r_[False, active, False].astype(int))
starts = np.where(edges == 1)[0]
ends = np.where(edges == -1)[0]

events = []

for start, end in zip(starts, ends):

    if (end - start) / FS < 0.05:
        continue

    segment = magnitude[start:end]
    segment_xyz = acc[start:end]
    segment_time = t[start:end]

    peak_acc = np.max(segment)
    duration = (end - start) / FS

    impulse_proxy = np.trapezoid(
        segment, segment_time
    )

    delta_v = np.linalg.norm(
        np.trapezoid(segment_xyz, segment_time, axis=0)
    )

    events.append({
        "peak": peak_acc,
        "duration": duration,
        "impulse": impulse_proxy,
        "delta_v": delta_v,
        "time": t[start]
    })

# =================================
# AFFICHAGE DES RÉSULTATS
# =================================

print("\n===== SMARTPUNCHER V1 =====")

for i, event in enumerate(events):

    print(f"\nCOUP {i + 1}")
    print(f"Peak acceleration : {event['peak']:.2f} m/s²")
    print(f"Duration          : {event['duration']:.3f} s")
    print(f"Impulse proxy     : {event['impulse']:.2f} m/s")
    print(f"Delta velocity    : {event['delta_v']:.2f} m/s")

print(f"\nTotal punches : {len(events)}")
print(f"Cadence       : {len(events) / DURATION * 60:.1f} coups/min")

# =================================
# GRAPHIQUE
# =================================

plt.figure(figsize=(12, 5))

plt.plot(t, magnitude, label="Acceleration 3D")
plt.axhline(THRESHOLD, linestyle="--", label="Detection threshold")

plt.xlabel("Time (seconds)")
plt.ylabel("Acceleration (m/s²)")
plt.title("SmartPuncher - Punch Detection V1")
plt.legend()
plt.grid()

plt.show()

