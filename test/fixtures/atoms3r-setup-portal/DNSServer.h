#pragma once
#include "WiFi.h"
struct DNSServer {
  void start(byte, const char*, IPAddress) {}
  void processNextRequest() {}
};
