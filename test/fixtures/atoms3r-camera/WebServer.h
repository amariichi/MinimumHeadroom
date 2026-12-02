#pragma once
#include "Arduino.h"
#include <functional>
#include <map>
#include <utility>
enum HTTPMethod { HTTP_GET, HTTP_POST };
struct ClientStub {
  size_t bytes = 0;
  size_t write(const uint8_t*, size_t length) { bytes += length; return length; }
};
class WebServer {
public:
  std::map<std::pair<std::string, HTTPMethod>, std::function<void()>> handlers;
  std::map<std::string, String> args, requestHeaders, responseHeaders;
  int status = 0;
  String body;
  ClientStub socket;
  explicit WebServer(int) {}
  void on(const char* path, HTTPMethod method, std::function<void()> handler) {
    handlers[{path, method}] = std::move(handler);
  }
  bool hasArg(const char* name) const { return args.count(name); }
  String arg(const String& name) const {
    auto found = args.find(name);
    return found == args.end() ? String() : found->second;
  }
  String header(const char* name) const {
    auto found = requestHeaders.find(name);
    return found == requestHeaders.end() ? String() : found->second;
  }
  void send(int value, const char*, const String& content) { status = value; body = content; }
  void sendHeader(const char* name, const char* value) { responseHeaders[name] = value; }
  void setContentLength(size_t) {}
  ClientStub& client() { return socket; }
  void request(HTTPMethod method, const char* path,
               std::map<std::string, String> values = {},
               std::map<std::string, String> headers = {}) {
    args = std::move(values);
    requestHeaders = std::move(headers);
    responseHeaders.clear();
    status = 404;
    body.clear();
    auto handler = handlers.find({path, method});
    if (handler != handlers.end()) handler->second();
  }
};
