#pragma once
#include "Arduino.h"
struct IPAddress { String toString() const { return "192.0.2.1"; } };
constexpr int WIFI_AP = 2;
struct WiFiStub {
  String apSsid;
  String apPassword;
  bool succeeds = true;
  int selectedMode = -1;
  void mode(int value) { selectedMode = value; }
  bool softAP(const char* ssid, const char* password = nullptr) {
    apSsid = ssid;
    apPassword = password ? password : "";
    return succeeds;
  }
  IPAddress softAPIP() const { return {}; }
};
inline WiFiStub WiFi;
