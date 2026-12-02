/*
 * SmartPuncher BLE Firmware V1 - prototype
 * Target: Seeed XIAO ESP32-C6 / Arduino framework / NimBLE-Arduino 2.x
 *
 * IMPORTANT:
 * - Prototype firmware for laboratory testing only.
 * - Provisioning commands are currently not authenticated/encrypted at the
 *   application layer. Do not use this firmware in a commercial product.
 * - IMU and battery hardware are not connected in this first BLE milestone.
 */

#include <Arduino.h>
#include <Preferences.h>
#include <ArduinoJson.h>
#include <NimBLEDevice.h>

#ifndef SMARTPUNCHER_FIRMWARE_VERSION
#define SMARTPUNCHER_FIRMWARE_VERSION "1.0.0"
#endif

#ifndef SMARTPUNCHER_HARDWARE_REVISION
#define SMARTPUNCHER_HARDWARE_REVISION "REV_A"
#endif

#ifndef SMARTPUNCHER_DEFAULT_SIDE
#define SMARTPUNCHER_DEFAULT_SIDE "UNASSIGNED"
#endif

// -----------------------------------------------------------------------------
// SmartPuncher BLE UUIDs - identical to Protocol Specification V1.0
// -----------------------------------------------------------------------------
static const char* SERVICE_UUID       = "7b2a0001-6d3f-4c8a-9b21-5e8f4a1c0001";
static const char* INFO_UUID          = "7b2a0002-6d3f-4c8a-9b21-5e8f4a1c0001";
static const char* CONFIG_UUID        = "7b2a0003-6d3f-4c8a-9b21-5e8f4a1c0001";
static const char* COMMAND_UUID       = "7b2a0004-6d3f-4c8a-9b21-5e8f4a1c0001";
static const char* RESPONSE_UUID      = "7b2a0005-6d3f-4c8a-9b21-5e8f4a1c0001";
static const char* DIAGNOSTICS_UUID   = "7b2a0006-6d3f-4c8a-9b21-5e8f4a1c0001";
static const char* EVENTS_UUID        = "7b2a0007-6d3f-4c8a-9b21-5e8f4a1c0001";

// The V1 spec defines a 3-byte application fragment header.
// Fixed 17-byte data fragments ensure compatibility with default ATT MTU 23:
// 3-byte header + 17 data bytes = 20-byte ATT payload.
static constexpr size_t FRAGMENT_DATA_SIZE = 17;
static constexpr size_t MAX_JSON_SIZE = 512;
static constexpr uint32_t REASSEMBLY_TIMEOUT_MS = 3000;

Preferences preferences;

struct DeviceConfig {
  String deviceId;
  String side;
  String pairId;
};

DeviceConfig config;

NimBLECharacteristic* infoCharacteristic = nullptr;
NimBLECharacteristic* configCharacteristic = nullptr;
NimBLECharacteristic* commandCharacteristic = nullptr;
NimBLECharacteristic* responseCharacteristic = nullptr;
NimBLECharacteristic* diagnosticsCharacteristic = nullptr;
NimBLECharacteristic* eventsCharacteristic = nullptr;

struct RxAssembly {
  bool active = false;
  uint8_t messageId = 0;
  uint8_t fragmentCount = 0;
  uint8_t receivedCount = 0;
  uint32_t lastFragmentAt = 0;
  String fragments[255];
  bool received[255] = {false};
} rx;

static String jsonString(JsonDocument& doc) {
  String out;
  serializeJson(doc, out);
  return out;
}

static String makeDeviceId() {
  // Stable prototype identifier derived from the ESP32 eFuse MAC.
  // Production Device IDs should be assigned and recorded by factory tooling.
  uint64_t mac = ESP.getEfuseMac();
  char id[24];
  snprintf(id, sizeof(id), "SP-D-%08lX",
           (unsigned long)(mac & 0xFFFFFFFFUL));
  return String(id);
}

static void saveConfig() {
  preferences.begin("smartpuncher", false);
  preferences.putString("device_id", config.deviceId);
  preferences.putString("side", config.side);
  preferences.putString("pair_id", config.pairId);
  preferences.end();
}

static void loadConfig() {
  preferences.begin("smartpuncher", true);
  config.deviceId = preferences.getString("device_id", "");
  config.side = preferences.getString("side", SMARTPUNCHER_DEFAULT_SIDE);
  config.pairId = preferences.getString("pair_id", "");
  preferences.end();

  if (config.deviceId.length() == 0) {
    config.deviceId = makeDeviceId();
    saveConfig();
  }
}

static void updateReadableCharacteristics() {
  if (!infoCharacteristic || !configCharacteristic || !diagnosticsCharacteristic) return;

  JsonDocument info;
  info["device_id"] = config.deviceId;
  info["side"] = config.side;
  info["firmware"] = SMARTPUNCHER_FIRMWARE_VERSION;
  info["hardware"] = SMARTPUNCHER_HARDWARE_REVISION;
  if (config.pairId.length()) info["pair_id"] = config.pairId;
  else info["pair_id"] = nullptr;
  info["protocol_version"] = 1;
  String infoText = jsonString(info);
  infoCharacteristic->setValue(infoText.c_str());

  JsonDocument cfg;
  cfg["device_id"] = config.deviceId;
  cfg["side"] = config.side;
  if (config.pairId.length()) cfg["pair_id"] = config.pairId;
  else cfg["pair_id"] = nullptr;
  cfg["firmware"] = SMARTPUNCHER_FIRMWARE_VERSION;
  cfg["hardware"] = SMARTPUNCHER_HARDWARE_REVISION;
  String cfgText = jsonString(cfg);
  configCharacteristic->setValue(cfgText.c_str());

  JsonDocument diag;
  diag["overall"] = "PARTIAL";
  diag["ble"] = "PASS";
  diag["imu"] = "NOT_CONNECTED";
  diag["battery_monitor"] = "NOT_SUPPORTED";
  String diagText = jsonString(diag);
  diagnosticsCharacteristic->setValue(diagText.c_str());
}

static void sendFragmented(const String& json) {
  if (!responseCharacteristic || json.length() == 0 || json.length() > MAX_JSON_SIZE) return;

  const size_t total = json.length();
  const uint8_t count = (uint8_t)((total + FRAGMENT_DATA_SIZE - 1) / FRAGMENT_DATA_SIZE);
  static uint8_t messageId = 0;
  messageId++;

  for (uint8_t index = 0; index < count; ++index) {
    uint8_t packet[3 + FRAGMENT_DATA_SIZE];
    packet[0] = messageId;
    packet[1] = index;
    packet[2] = count;

    size_t offset = (size_t)index * FRAGMENT_DATA_SIZE;
    size_t len = min(FRAGMENT_DATA_SIZE, total - offset);
    memcpy(packet + 3, json.c_str() + offset, len);

    responseCharacteristic->setValue(packet, 3 + len);
    responseCharacteristic->notify();
    delay(8); // modest pacing for reliable prototype notifications
  }
}

static void sendResponse(uint32_t requestId, const char* status,
                         const char* error, JsonDocument& data) {
  JsonDocument response;
  response["protocol_version"] = 1;
  response["request_id"] = requestId;
  response["status"] = status;
  if (error) response["error"] = error;
  else response["error"] = nullptr;
  response["data"] = data.as<JsonVariant>();
  sendFragmented(jsonString(response));
}

static void sendError(uint32_t requestId, const char* error,
                      const char* field = nullptr) {
  JsonDocument data;
  if (field) data["field"] = field;
  sendResponse(requestId, "ERROR", error, data);
}

static bool validPairId(const String& pairId) {
  if (pairId.length() < 6 || pairId.length() > 32) return false;
  return pairId.startsWith("PAIR-");
}

static void processCommand(const String& payload) {
  JsonDocument request;
  DeserializationError parseError = deserializeJson(request, payload);
  if (parseError) {
    sendError(0, "INVALID_PARAMETER", "json");
    return;
  }

  uint32_t requestId = request["request_id"] | 0;
  int protocolVersion = request["protocol_version"] | 0;
  const char* command = request["command"] | "";

  if (protocolVersion != 1) {
    sendError(requestId, "INVALID_PARAMETER", "protocol_version");
    return;
  }
  if (strlen(command) == 0) {
    sendError(requestId, "INVALID_PARAMETER", "command");
    return;
  }

  JsonObjectConst params = request["params"].as<JsonObjectConst>();

  if (strcmp(command, "GET_INFO") == 0) {
    JsonDocument data;
    data["device_id"] = config.deviceId;
    data["side"] = config.side;
    data["firmware"] = SMARTPUNCHER_FIRMWARE_VERSION;
    data["hardware"] = SMARTPUNCHER_HARDWARE_REVISION;
    if (config.pairId.length()) data["pair_id"] = config.pairId;
    else data["pair_id"] = nullptr;
    data["protocol_version"] = 1;
    sendResponse(requestId, "OK", nullptr, data);
    return;
  }

  if (strcmp(command, "GET_CONFIG") == 0) {
    JsonDocument data;
    data["device_id"] = config.deviceId;
    data["side"] = config.side;
    if (config.pairId.length()) data["pair_id"] = config.pairId;
    else data["pair_id"] = nullptr;
    sendResponse(requestId, "OK", nullptr, data);
    return;
  }

  if (strcmp(command, "SET_SIDE") == 0) {
    const char* side = params["side"] | "";
    if (strcmp(side, "LEFT") != 0 && strcmp(side, "RIGHT") != 0) {
      sendError(requestId, "INVALID_PARAMETER", "side");
      return;
    }
    config.side = side;
    saveConfig();
    updateReadableCharacteristics();
    JsonDocument data;
    data["side"] = config.side;
    sendResponse(requestId, "OK", nullptr, data);
    return;
  }

  if (strcmp(command, "SET_PAIR_ID") == 0) {
    const char* pair = params["pair_id"] | "";
    String pairId(pair);
    if (!validPairId(pairId)) {
      sendError(requestId, "INVALID_PARAMETER", "pair_id");
      return;
    }
    config.pairId = pairId;
    saveConfig();
    updateReadableCharacteristics();
    JsonDocument data;
    data["pair_id"] = config.pairId;
    sendResponse(requestId, "OK", nullptr, data);
    return;
  }

  if (strcmp(command, "CLEAR_PAIR") == 0) {
    config.pairId = "";
    saveConfig();
    updateReadableCharacteristics();
    JsonDocument data;
    data["pair_id"] = nullptr;
    data["device_id"] = config.deviceId;
    sendResponse(requestId, "OK", nullptr, data);
    return;
  }

  if (strcmp(command, "SET_CONFIG") == 0) {
    // No generic settings are enabled until their schema is explicitly defined.
    sendError(requestId, "NOT_SUPPORTED");
    return;
  }

  if (strcmp(command, "RUN_SELF_TEST") == 0) {
    JsonDocument data;
    data["overall"] = "PARTIAL";
    JsonObject tests = data["tests"].to<JsonObject>();
    tests["ble"] = "PASS";
    tests["imu_detected"] = "NOT_CONNECTED";
    tests["battery_monitor"] = "NOT_SUPPORTED";
    sendResponse(requestId, "OK", nullptr, data);
    return;
  }

  if (strcmp(command, "GET_BATTERY") == 0) {
    sendError(requestId, "NOT_SUPPORTED");
    return;
  }

  if (strcmp(command, "REBOOT") == 0) {
    JsonDocument data;
    data["rebooting"] = true;
    sendResponse(requestId, "OK", nullptr, data);
    delay(150);
    ESP.restart();
    return;
  }

  sendError(requestId, "UNKNOWN_COMMAND");
}

static void resetAssembly() {
  rx.active = false;
  rx.messageId = 0;
  rx.fragmentCount = 0;
  rx.receivedCount = 0;
  rx.lastFragmentAt = 0;
  for (int i = 0; i < 255; ++i) {
    rx.fragments[i] = "";
    rx.received[i] = false;
  }
}

static void handleIncomingFragment(const uint8_t* bytes, size_t length) {
  if (length < 4) return; // 3-byte header + at least one data byte

  uint8_t messageId = bytes[0];
  uint8_t fragmentIndex = bytes[1];
  uint8_t fragmentCount = bytes[2];

  if (fragmentCount == 0 || fragmentIndex >= fragmentCount) {
    resetAssembly();
    return;
  }

  if (!rx.active || rx.messageId != messageId || rx.fragmentCount != fragmentCount) {
    resetAssembly();
    rx.active = true;
    rx.messageId = messageId;
    rx.fragmentCount = fragmentCount;
  }

  String part;
  part.reserve(length - 3);
  for (size_t i = 3; i < length; ++i) part += (char)bytes[i];

  if (rx.received[fragmentIndex]) {
    if (rx.fragments[fragmentIndex] != part) resetAssembly();
    return;
  }

  rx.fragments[fragmentIndex] = part;
  rx.received[fragmentIndex] = true;
  rx.receivedCount++;
  rx.lastFragmentAt = millis();

  if (rx.receivedCount == rx.fragmentCount) {
    String fullMessage;
    for (uint16_t i = 0; i < rx.fragmentCount; ++i) {
      fullMessage += rx.fragments[i];
      if (fullMessage.length() > MAX_JSON_SIZE) {
        resetAssembly();
        return;
      }
    }
    resetAssembly();
    processCommand(fullMessage);
  }
}

class CommandCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* characteristic, NimBLEConnInfo& connInfo) override {
    (void)connInfo;
    std::string value = characteristic->getValue();
    if (value.empty()) return;
    handleIncomingFragment(reinterpret_cast<const uint8_t*>(value.data()), value.size());
  }
};

static void startBleServer() {

  NimBLEDevice::init("SmartPuncher");
  NimBLEDevice::setPower(ESP_PWR_LVL_P9);

  NimBLEServer* server = NimBLEDevice::createServer();
  NimBLEService* service = server->createService(SERVICE_UUID);

  infoCharacteristic = service->createCharacteristic(
      INFO_UUID, NIMBLE_PROPERTY::READ);
  configCharacteristic = service->createCharacteristic(
      CONFIG_UUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::WRITE);
  commandCharacteristic = service->createCharacteristic(
      COMMAND_UUID, NIMBLE_PROPERTY::WRITE);
  responseCharacteristic = service->createCharacteristic(
      RESPONSE_UUID, NIMBLE_PROPERTY::NOTIFY);
  diagnosticsCharacteristic = service->createCharacteristic(
      DIAGNOSTICS_UUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY);
  eventsCharacteristic = service->createCharacteristic(
      EVENTS_UUID, NIMBLE_PROPERTY::NOTIFY);

  commandCharacteristic->setCallbacks(new CommandCallbacks());

  updateReadableCharacteristics();

  NimBLEAdvertising* advertising = NimBLEDevice::getAdvertising();

  // 1. Préparer le nom dans le paquet principal
  advertising->enableScanResponse(false);

  bool nameSet = advertising->setName("SmartPuncher");

  // 2. Activer la réponse au scan
  advertising->enableScanResponse(true);

  // 3. Ajouter l'UUID du service
  // Si le paquet principal est plein, NimBLE le placera
  // dans la réponse au scan.
  bool uuidSet = advertising->addServiceUUID(SERVICE_UUID);

  // 4. Démarrer la publicité
  bool advertisingStarted = advertising->start();

  Serial.print("BLE name configured: ");
  Serial.println(nameSet ? "YES" : "NO");

  Serial.print("BLE service UUID configured: ");
  Serial.println(uuidSet ? "YES" : "NO");

  Serial.print("BLE advertising started: ");
  Serial.println(advertisingStarted ? "YES" : "NO");

}

void setup() {
  Serial.begin(115200);
  delay(500);

  Serial.println();
  Serial.println("==================================");
  Serial.println(" SmartPuncher Firmware V1.0");
  Serial.println("==================================");

  loadConfig();
  startBleServer();
}

void loop() {
  if (rx.active && millis() - rx.lastFragmentAt > REASSEMBLY_TIMEOUT_MS) {
    resetAssembly();
    Serial.println("BLE fragment reassembly timeout.");
  }
  delay(5);
}
