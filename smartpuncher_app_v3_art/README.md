# SmartPuncher V2 — prototype Flutter

Cette version fait évoluer le socle V1 avec un premier parcours d'entraînement interactif.

## Lancer
Depuis le dossier `smartpuncher_app_v2` :
```bash
flutter pub get
flutter run -d chrome
```
Vérifier le code :
```bash
flutter analyze
```

## Inclus dans V2
- Navigation Accueil / Séance / Appareils / Stats / Profil.
- Configuration des rounds, durée, repos, échauffement et retour au calme.
- Chronomètre avec transitions de phases, pause, reprise et arrêt.
- Compteurs gauche/droite et total via boutons de simulation.
- Interface claire blanc/rouge adaptée au prototype SmartPuncher.

## Limites importantes
- Les coups sont simulés manuellement : aucun capteur n'est lu.
- Les statistiques et appareils sont encore des écrans de présentation.
- Les séances ne sont pas encore sauvegardées durablement.
- BLE, synchronisation des deux XIAO ESP32-C6, acquisition IMU, détection et classification des coups ne sont pas intégrés.
- Aucune force en Newton ni puissance en watts n'est affichée : ces grandeurs nécessitent un modèle et une calibration validés.

## Notes
Le projet vise Android et iOS avec Flutter. La compilation Android nécessite Android SDK ; la compilation iOS nécessite macOS et Xcode.
