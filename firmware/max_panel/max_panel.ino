#include <Arduino.h>
#include <atomic>
#include <esp_idf_version.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_ota_ops.h>
#include <esp_partition.h>
#include <esp_wifi.h>
#include <MatcFrame.h>
#include <MatcSourceList.h>
#include "PanelDisplay.h"

#ifndef MATC_PEER_MAC
#define MATC_PEER_MAC ""
#endif

namespace {
constexpr unsigned panelBaud = 115200;
constexpr int panelRx = 44;
constexpr int panelTx = 43;
HardwareSerial &panel = Serial1;
matc::TrackFrameReader reader;
matc::SourceList sources;
PanelDisplay display;
constexpr int joystick[] = {8, 7, 5, 9, 6};
uint8_t peerMac[6]{};
bool ready = false;
uint8_t bootPhase = 0;
std::atomic<uint8_t> presenceSequence{0};
std::atomic<uint32_t> peerAckAt{0};

void receiveAck(const uint8_t *sender, const uint8_t *bytes, int size) {
  if (size != sizeof(matc::PresenceAck) || memcmp(sender, peerMac, sizeof(peerMac))) return;
  matc::PresenceAck ack{};
  memcpy(&ack, bytes, sizeof(ack));
  if (matc::valid(ack) && ack.sequence == presenceSequence.load()) peerAckAt.store(millis());
}

#if ESP_IDF_VERSION_MAJOR >= 5
void receiveRadio(const esp_now_recv_info_t *info, const uint8_t *data, int size) {
  receiveAck(info->src_addr, data, size);
}
#else
void receiveRadio(const uint8_t *sender, const uint8_t *data, int size) {
  receiveAck(sender, data, size);
}
#endif

bool configureRadio() {
  unsigned parsed[6]{};
  char trailing;
  if (sscanf(MATC_PEER_MAC, "%2x:%2x:%2x:%2x:%2x:%2x%c",
             &parsed[0], &parsed[1], &parsed[2], &parsed[3], &parsed[4],
             &parsed[5], &trailing) != 6) return false;
  for (size_t i = 0; i < sizeof(peerMac); ++i) peerMac[i] = parsed[i];
  const uint8_t empty[6]{};
  if ((peerMac[0] & 1) || !memcmp(peerMac, empty, sizeof(peerMac))) return false;
  if (!WiFi.mode(WIFI_STA) ||
      esp_wifi_set_channel(matc::channel, WIFI_SECOND_CHAN_NONE) != ESP_OK ||
      esp_now_init() != ESP_OK) return false;
  esp_now_peer_info_t peer{};
  memcpy(peer.peer_addr, peerMac, sizeof(peerMac));
  peer.channel = matc::channel;
  peer.ifidx = WIFI_IF_STA;
  return esp_now_add_peer(&peer) == ESP_OK && esp_now_register_recv_cb(receiveRadio) == ESP_OK;
}

bool sendTrack(const matc::Track &track) {
  return ready &&
         esp_now_send(peerMac, reinterpret_cast<const uint8_t *>(&track), sizeof(track)) == ESP_OK;
}

bool receiveTrack(const matc::Track &track) {
  return sources.receive(track, millis(), sendTrack);
}

void sendStatus() {
  uint8_t response[] = {0xfe, 0xef, 0x71, 0, 12,
                        matc::version, bootPhase, uint8_t(ready),
                        uint8_t(sources.streaming()), uint8_t(sources.freshCount(millis())),
                        0, 0, 0, 0, 0, 0, 0,
                        0, 0, '\r', '\n'};
  if (ready) {
    esp_wifi_get_mac(WIFI_IF_STA, response + 10);
    const uint32_t ack = peerAckAt.load();
    response[16] = uint8_t(ack && millis() - ack < 3500);
  }
  unsigned checksum = 0;
  for (size_t i = 5; i < 17; ++i) checksum += response[i];
  response[17] = checksum >> 8;
  response[18] = checksum & 255;
  panel.write(response, sizeof(response));
}

void showSources() {
  Serial.printf("ESP-NOW %s | %u fresh sources\n",
                sources.streaming() ? "STARTED" : "STOPPED", unsigned(sources.count()));
  for (size_t row = 0; row < 3; ++row) {
    const char *label = sources.label(row);
    if (*label) Serial.println(label);
  }
}

void drawSources() {
  const uint32_t acknowledgment = peerAckAt.load();
  const bool linked = acknowledgment && millis() - acknowledgment < 3500;
  const char *status = !ready ? "ESP-NOW: NO PEER"
                     : sources.streaming() ? (linked ? "STARTED - AAT LINKED" : "ESP-NOW: STARTED")
                     : linked ? "STOPPED - AAT LINKED" : "ESP-NOW: STOPPED";
  display.line(0, 10, status, sources.streaming() ? 0x07e0 : 0xffff);
  display.line(1, 24, sources.count() ? "SOURCE           LAST SEEN" : "Waiting for Sources");
  const uint32_t now = millis();
  for (size_t row = 0; row < 3; ++row) {
    char line[27]{};
    const char *label = sources.label(row);
    if (*label) snprintf(line, sizeof(line), "%-19.19s %2lus", label,
                         static_cast<unsigned long>(sources.ageMs(row, now) / 1000));
    display.line(row + 2, 38 + 14 * row, line);
  }
}

// Recovery from a bootable Tracker app. The ESP32 bootloader must still
// be independently recoverable if this app never reaches setup().
void requestStockBoot() {
  constexpr int left = joystick[2];
  if (!digitalRead(left)) return;
  display.line(0, 10, "HOLD LEFT FOR STOCK");
  const uint32_t started = millis();
  while (millis() - started < 3000) {
    if (!digitalRead(left)) return;
    delay(10);
  }
  // App-image digest from the verified MAX stock 1.18.4 artifact.
  static const uint8_t stockDigest[] = {
    0x4f,0x60,0x4c,0xde,0x88,0x19,0x1f,0xff,0x68,0x4f,0xde,0xca,0xe4,0x6f,0x8a,0xce,
    0xc3,0x86,0xf2,0x12,0x0e,0x6e,0x28,0x96,0xb3,0x60,0xdb,0x2d,0xb8,0x9e,0x1c,0x2b,
  };
  const esp_partition_t *running = esp_ota_get_running_partition();
  esp_partition_iterator_t iterator =
      esp_partition_find(ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_ANY, nullptr);
  while (iterator) {
    const esp_partition_t *partition = esp_partition_get(iterator);
    uint8_t digest[sizeof(stockDigest)]{};
    if (partition != running && esp_partition_get_sha256(partition, digest) == ESP_OK &&
        !memcmp(digest, stockDigest, sizeof(digest))) {
      esp_partition_iterator_release(iterator);
      if (esp_ota_set_boot_partition(partition) == ESP_OK) ESP.restart();
      break;
    }
    iterator = esp_partition_next(iterator);
  }
  display.line(0, 10, "STOCK RESTORE FAILED");
  delay(1500);
}

void readJoystick(uint32_t now) {
  static uint32_t scanned = 0, changed = 0;
  static unsigned previous = 0, stable = 0;
  if (now - scanned < 5) return;
  scanned = now;
  unsigned pressed = 0;
  for (size_t index = 0; index < sizeof(joystick) / sizeof(joystick[0]); ++index) {
    if (digitalRead(joystick[index])) pressed |= 1u << index;
  }
  if (pressed != previous) {
    changed = now;
    previous = pressed;
    return;
  }
  if (now - changed < 30 || pressed == stable) return;
  stable = pressed;
  switch (stable) {
    case 1: sources.scroll(-1); break;
    case 2: sources.scroll(1); break;
    case 4: sources.setStreaming(false); break;
    case 8: sources.setStreaming(ready); break;
    case 16: sources.setStreaming(ready && !sources.streaming()); break;
  }
}

void sendPresence(uint32_t now) {
  static uint32_t lastSent = 0;
  if (!ready || now - lastSent < 1000) return;
  lastSent = now;
  const matc::Presence presence{matc::presenceTag, matc::version,
                                uint8_t(sources.freshCount(millis())), uint8_t(sources.streaming()), ++presenceSequence};
  esp_now_send(peerMac, reinterpret_cast<const uint8_t *>(&presence), sizeof(presence));
}

void readBenchInput() {
  while (Serial.available()) {
    switch (Serial.read()) {
      case 's':
        if (ready) sources.setStreaming(true);
        else Serial.println("ESP-NOW peer unavailable");
        break;
      case 'x': sources.setStreaming(false); break;
      case 'u': sources.scroll(-1); break;
      case 'd': sources.scroll(1); break;
      case 'm': Serial.println(WiFi.macAddress()); break;
      case '?': break;
      default: continue;
    }
    showSources();
  }
}
}

void setup() {
  Serial.begin(115200);
  panel.begin(panelBaud, SERIAL_8N1, panelRx, panelTx);
  bootPhase = 1;
  sendStatus();
  for (int pin : joystick) pinMode(pin, INPUT_PULLDOWN);
  display.begin();
  bootPhase = 2;
  sendStatus();
  requestStockBoot();
  ready = configureRadio();
  bootPhase = 3;
  sendStatus();
  drawSources();
}

void loop() {
  while (panel.available()) {
    if (reader.accept(static_cast<uint8_t>(panel.read()), receiveTrack, sendStatus)) delay(3);
  }
  const uint32_t now = millis();
  sources.expire(now);
  readJoystick(now);
  readBenchInput();
  sendPresence(now);
  static uint32_t drawn = 0;
  if (now - drawn >= 100) {
    drawn = now;
    drawSources();
  }
  delay(1);
}
