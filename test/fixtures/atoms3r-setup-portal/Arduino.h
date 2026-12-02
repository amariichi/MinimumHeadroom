#pragma once
#include <cstdint>
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <iomanip>
#include <sstream>
#include <string>
using byte = unsigned char;
#define F(value) value
class String : public std::string {
public:
  using std::string::string;
  using std::string::operator=;
  String() = default;
  String(const std::string& value) : std::string(value) {}
  String(int value) : std::string(std::to_string(value)) {}
  String(float value, unsigned digits) {
    std::ostringstream stream;
    stream << std::fixed << std::setprecision(digits) << value;
    assign(stream.str());
  }
  long toInt() const { return std::strtol(c_str(), nullptr, 10); }
  char charAt(size_t index) const { return at(index); }
  bool startsWith(const char* prefix) const { return rfind(prefix, 0) == 0; }
  int indexOf(const char* value) const {
    const auto position = find(value);
    return position == npos ? -1 : static_cast<int>(position);
  }
  void trim() {
    const auto first = find_first_not_of(" \t\r\n");
    if (first == npos) { clear(); return; }
    assign(substr(first, find_last_not_of(" \t\r\n") - first + 1));
  }
  void toLowerCase() {
    std::transform(begin(), end(), begin(), [](unsigned char c) { return std::tolower(c); });
  }
  float toFloat() const { return std::strtof(c_str(), nullptr); }
};
struct ESPStub { uint64_t getEfuseMac() const { return 0xAABBCCDDEEFFULL; } };
inline ESPStub ESP;
