#pragma once
#include "Arduino.h"
#include <map>
#include <variant>
class Preferences {
public:
  using Value = std::variant<String, int, bool, float>;
  inline static std::map<std::string, Value> values;
  inline static bool failWrites = false;
  bool begin(const char*, bool readOnly) { return readOnly || !failWrites; }
  void end() {}
  bool isKey(const char* name) const { return values.count(name); }
  template<class T> T get(const char* name, T fallback) const {
    auto found = values.find(name);
    if (found == values.end()) return fallback;
    const auto value = std::get_if<T>(&found->second);
    return value ? *value : fallback;
  }
  String getString(const char* name, const String& fallback) const { return get<String>(name, fallback); }
  int getInt(const char* name, int fallback) const { return get<int>(name, fallback); }
  bool getBool(const char* name, bool fallback) const { return get<bool>(name, fallback); }
  float getFloat(const char* name, float fallback) const { return get<float>(name, fallback); }
  void putString(const char* name, const String& value) { values[name] = value; }
  void putInt(const char* name, int value) { values[name] = value; }
  void putBool(const char* name, bool value) { values[name] = value; }
  void putFloat(const char* name, float value) { values[name] = value; }
};
