#pragma once
#include "Arduino.h"
#include <functional>
#include <map>
#include <utility>
enum HTTPMethod { HTTP_GET, HTTP_POST };
class WebServer {
public:
  inline static WebServer* instance = nullptr;
  std::map<std::pair<std::string, HTTPMethod>, std::function<void()>> handlers;
  std::map<std::string, String> args;
  std::map<std::string, String> headers;
  std::function<void()> notFound;
  int status = 0;
  String body;
  explicit WebServer(int) { instance = this; }
  void on(const char* path, HTTPMethod method, std::function<void()> handler) {
    handlers[{path, method}] = std::move(handler);
  }
  void onNotFound(std::function<void()> handler) { notFound = std::move(handler); }
  void begin() {}
  void handleClient() {}
  bool hasArg(const char* name) const { return args.count(name); }
  String arg(const String& name) const {
    auto found = args.find(name);
    return found == args.end() ? String() : found->second;
  }
  void send(int value, const char*, const String& content) { status = value; body = content; }
  void sendHeader(const char* name, const char* value, bool) { headers[name] = value; }
  void request(HTTPMethod method, const char* path, std::map<std::string, String> values = {}) {
    args = std::move(values);
    status = 0;
    body.clear();
    handlers.at({path, method})();
  }
};
