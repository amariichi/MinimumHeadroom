#pragma once
#include "Arduino.h"
struct SpeakerStub {
  int mutations = 0, tones = 0, volume = 112, lastMs = 0;
  float lastFreq = 0;
  bool isEnabled() const { return true; }
  bool isPlaying() const { return false; }
  void begin() { ++mutations; }
  void setVolume(uint8_t value) { ++mutations; volume = value; }
  bool tone(float freq, int ms) {
    ++mutations; ++tones; lastFreq = freq; lastMs = ms; return true;
  }
};
struct M5Stub {
  SpeakerStub Speaker;
  struct { bool isEnabled() const { return true; } } Mic;
  struct { void release() {} } In_I2C;
  int getBoard() const { return 1; }
};
inline M5Stub M5;
