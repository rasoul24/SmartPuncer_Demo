# SmartPuncher Firmware V1 — prototype BLE

Cible : Seeed XIAO ESP32-C6  
Framework : Arduino via PlatformIO  
BLE : NimBLE-Arduino 2.x  
JSON : ArduinoJson 7.x

## Ce que fait cette première version

- Annonce le service BLE SmartPuncher.
- Expose les UUID du document SmartPuncher BLE Protocol Specification V1.0.
- Génère un Device ID de prototype à partir de l'identifiant eFuse du microcontrôleur.
- Stocke Device ID, côté et Pair ID en mémoire persistante (Preferences/NVS).
- Traite les commandes :
  - GET_INFO
  - GET_CONFIG
  - SET_SIDE
  - SET_PAIR_ID
  - CLEAR_PAIR
  - RUN_SELF_TEST (diagnostic partiel)
  - GET_BATTERY (NOT_SUPPORTED pour le moment)
  - SET_CONFIG (NOT_SUPPORTED pour le moment)
  - REBOOT
- Fragmente et réassemble les messages JSON selon l'en-tête 3 octets décrit dans la spécification.

## Limites importantes

Cette version est un prototype de communication, pas un firmware produit fini.

- L'IMU n'est pas encore intégrée.
- La mesure de batterie n'est pas implémentée.
- Les commandes de provisioning ne sont pas encore authentifiées. Ne pas utiliser en production.
- `UNASSIGNED` est utilisé comme état initial de côté ; le Device Manager devra ensuite envoyer SET_SIDE.
- L'identifiant basé sur l'eFuse convient aux essais, mais le système de fabrication devra attribuer et enregistrer les Device ID de manière contrôlée.
- Le serveur BLE et la fragmentation doivent être validés sur la version exacte du core Arduino-ESP32 et de NimBLE-Arduino installée.
- La spécification V1.0 reste un DRAFT ; cette implémentation est un premier sous-ensemble.

## Installation avec PlatformIO

1. Installer Visual Studio Code.
2. Installer l'extension PlatformIO IDE.
3. Décompresser le dossier du projet.
4. Ouvrir le dossier `SmartPuncher_Firmware_V1` dans VS Code.
5. Connecter le XIAO ESP32-C6 en USB-C.
6. Dans `platformio.ini`, vérifier l'environnement `seeed_xiao_esp32c6`.
7. Cliquer sur **Build** pour compiler.
8. Cliquer sur **Upload** pour flasher la carte.
9. Ouvrir le moniteur série à 115200 bauds.

## Première validation attendue

Au démarrage, le moniteur série doit afficher :
- `SmartPuncher BLE server started.`
- un Device ID `SP-D-XXXXXXXX`
- le côté initial `UNASSIGNED`
- un Pair ID vide.

Sur un téléphone ou un PC avec un outil BLE (par exemple nRF Connect), rechercher `SmartPuncher`, se connecter, puis vérifier que le service UUID `7b2a0001-6d3f-4c8a-9b21-5e8f4a1c0001` est présent.

Pour les commandes applicatives, le client doit écrire des fragments dans la caractéristique Command, avec l'en-tête :
`[message_id, fragment_index, fragment_count, payload...]`

Chaque réponse arrive par notifications sur Response, avec le même format de fragmentation.

## Compatibilité du protocole

Les UUID et commandes suivent la proposition SmartPuncher BLE Protocol Specification V1.0. Les détails de transport doivent être testés de bout en bout avec le Device Manager Python : les deux côtés doivent utiliser exactement la même taille de fragment et le même ordre de réassemblage.
