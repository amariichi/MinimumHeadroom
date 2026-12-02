#include "headroom_camera.h"
#include "esp_camera.h"
#include "M5Unified.h"
#include <cstdlib>
#include <iostream>
#include <limits>

void expect(bool condition, const char* message) {
  if (!condition) { std::cerr << message << '\n'; std::exit(1); }
}
using Values = std::map<std::string, String>;
const Values validHeader = {{"X-Headroom-Auth", "diagnostic-test-key"}};

int main() {
  WebServer server(80);
  HeadroomCamera camera;
  expect(camera.begin(), "camera test fixture failed to initialize");
  camera.registerRoutes(server, "diagnostic-test-key");
  sensorMutations = sensorReads = 0;
  for (const char* route : {"/camera/tune", "/audiotest"}) {
    const int beforeAudio = M5.Speaker.mutations;
    server.request(HTTP_GET, route, {{"hmirror", "1"}, {"vol", "200"}});
    expect(sensorMutations == 0 && M5.Speaker.mutations == beforeAudio,
           "unauthenticated GET changed device state");
    expect(server.status == 405 && server.responseHeaders["Allow"] == "POST",
           "GET diagnostic mutation was not rejected");
    server.request(HTTP_GET, route, {}, validHeader);
    expect(server.status == 405, "authenticated GET changed method policy");
    for (const Values& headers : {Values{}, Values{{"X-Headroom-Auth", "wrong"}},
                                 Values{{"Authorization", "Bearer wrong"}}}) {
      server.request(HTTP_POST, route, {{"hmirror", "1"}}, headers);
      expect(server.status == 401, "missing or invalid credential reached diagnostic");
      expect(sensorMutations == 0 && sensorReads == 0
             && M5.Speaker.mutations == beforeAudio,
             "unauthorized diagnostic had hardware side effects");
    }
    server.request(HTTP_POST, route, {{"token", "wrong"}});
    expect(server.status == 401, "wrong query token reached diagnostic");
  }
  for (const auto& credentials : {
      std::pair<Values, Values>{{}, validHeader},
      std::pair<Values, Values>{{}, {{"Authorization", "Bearer diagnostic-test-key"}}},
      std::pair<Values, Values>{{{"token", "diagnostic-test-key"}}, {}},
      std::pair<Values, Values>{{{"auth_token", "diagnostic-test-key"}}, {}}}) {
    Values args = credentials.first;
    args["hmirror"] = "1";
    server.request(HTTP_POST, "/camera/tune", args, credentials.second);
    expect(server.status == 200 && fakeSensor.status.hmirror == 1,
           "legitimate authenticated tuning stopped working");
  }
  for (const auto& invalid : {
      std::pair<const char*, const char*>{"vol", "201"}, {"vol", "-1"},
      {"vol", "1tail"}, {"vol", ""}, {"freq", "99"}, {"freq", "4001"},
      {"freq", "nan"}, {"ms", "0"}, {"ms", "1001"}, {"ms", "-1"},
      {"ms", "400.5"}, {"ms", "4294967295"}}) {
    const int before = M5.Speaker.mutations;
    server.request(HTTP_POST, "/audiotest", {{invalid.first, invalid.second}}, validHeader);
    expect(server.status == 400 && M5.Speaker.mutations == before,
           "invalid audio parameter reached the speaker");
  }
  fakeMillis = std::numeric_limits<uint32_t>::max() - 499;
  server.request(HTTP_POST, "/audiotest", {}, validHeader);
  expect(server.status == 200 && M5.Speaker.tones == 1
         && M5.Speaker.lastFreq == 880 && M5.Speaker.lastMs == 400,
         "legitimate default test tone failed");
  const int before = M5.Speaker.mutations;
  server.request(HTTP_POST, "/audiotest", {}, validHeader);
  expect(server.status == 429 && M5.Speaker.mutations == before,
         "repeated test tone bypassed rate limit");
  fakeMillis = 499;
  server.request(HTTP_POST, "/audiotest", {}, validHeader);
  expect(server.status == 429, "clock rollover bypassed rate limit");
  fakeMillis = 500;
  server.request(HTTP_POST, "/audiotest", {{"vol", "0"}, {"freq", "100"}, {"ms", "1"}}, validHeader);
  expect(server.status == 200 && M5.Speaker.volume == 0
         && M5.Speaker.lastFreq == 100 && M5.Speaker.lastMs == 1,
         "lower audio boundary or clock rollover failed");
  fakeMillis += 1000;
  server.request(HTTP_POST, "/audiotest", {{"vol", "200"}, {"freq", "4000"}, {"ms", "1000"}}, validHeader);
  expect(server.status == 200 && M5.Speaker.volume == 200
         && M5.Speaker.lastFreq == 4000 && M5.Speaker.lastMs == 1000,
         "upper audio boundary failed");
  const int framesBefore = frameReads;
  server.request(HTTP_GET, "/snapshot");
  expect(server.status == 401 && frameReads == framesBefore,
         "snapshot authentication regressed");
  server.request(HTTP_GET, "/snapshot", {}, validHeader);
  expect(server.status == 200 && server.socket.bytes == sizeof(fakeJpeg),
         "legitimate snapshot stopped working");
  server.request(HTTP_GET, "/camera");
  expect(server.status == 200, "read-only camera status stopped working");
  sensorPresent = false;
  server.request(HTTP_POST, "/camera/tune");
  expect(server.status == 401, "camera absence bypassed authorization");
  server.request(HTTP_POST, "/camera/tune", {}, validHeader);
  expect(server.status == 503, "authenticated missing-camera error changed");
  camera.registerRoutes(server, "");
  const int beforeDisabled = M5.Speaker.mutations;
  for (const char* route : {"/camera/tune", "/audiotest"}) {
    server.request(HTTP_POST, route, {}, validHeader);
    expect(server.status == 401 && M5.Speaker.mutations == beforeDisabled,
           "diagnostics allowed without a provisioned key");
  }
  std::cout << "camera diagnostic security controls passed\n";
}
