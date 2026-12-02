#pragma once
#include <cstddef>
#include <cstdint>
inline void esp_fill_random(void* output, size_t length) {
  static uint8_t generation = 0;
  auto bytes = static_cast<uint8_t*>(output);
  for (size_t i = 0; i < length; ++i) bytes[i] = static_cast<uint8_t>(generation + i);
  ++generation;
}
