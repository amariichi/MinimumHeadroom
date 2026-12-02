#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#define F(value) value
class String : public std::string {
public:
  using std::string::string;
  using std::string::operator=;
  String() = default;
  String(const std::string& value) : std::string(value) {}
  long toInt() const { return std::strtol(c_str(), nullptr, 10); }
  char charAt(size_t index) const { return at(index); }
  bool startsWith(const char* prefix) const { return rfind(prefix, 0) == 0; }
  String substring(size_t start) const { return substr(start); }
  void trim() {
    const auto first = find_first_not_of(" \t\r\n");
    if (first == npos) { clear(); return; }
    assign(substr(first, find_last_not_of(" \t\r\n") - first + 1));
  }
};
inline uint32_t fakeMillis = 0;
inline uint32_t millis() { return fakeMillis; }
template <typename T> T constrain(T value, T low, T high) {
  return value < low ? low : value > high ? high : value;
}
struct SerialStub {
  template <typename... Args> void printf(const char*, Args...) {}
  void println(const char*) {}
};
inline SerialStub Serial;
