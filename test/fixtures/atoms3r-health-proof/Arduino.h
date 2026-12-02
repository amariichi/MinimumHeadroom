#pragma once
#include <cstdint>
#include <string>
#define F(value) value

class String {
 public:
  String() = default;
  String(const char* value) : value_(value) {}
  size_t length() const { return value_.length(); }
  char charAt(size_t index) const { return value_.at(index); }
  const char* c_str() const { return value_.c_str(); }
  void reserve(size_t size) { value_.reserve(size); }
  String& operator+=(const String& value) { value_ += value.value_; return *this; }
  String& operator+=(char value) { value_ += value; return *this; }
 private:
  std::string value_;
};
