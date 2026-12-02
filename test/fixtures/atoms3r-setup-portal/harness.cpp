#include "headroom_setup_portal.h"
#include <Preferences.h>
#include <cstdlib>
#include <iostream>

void require(bool condition, const char* message) {
  if (!condition) { std::cerr << message << '\n'; std::exit(1); }
}
void requireNoSecrets(const String& page, const HeadroomSettingsData& data) {
  for (const String* value : {&data.wifiPassword, &data.wifiPassword2, &data.wifiPassword3,
                             &data.authToken, &data.faceHttpBase, &data.faceWsUrl}) {
    require(page.find(*value) == std::string::npos, "saved credential or credential-bearing URL exposed");
  }
  require(page.find(WiFi.apPassword) == std::string::npos, "setup password exposed over HTTP");
}

int main() {
  HeadroomSettings settings;
  settings.begin();
  require(settings.data().authToken == "compile-fixture-token", "compile default missing");
  HeadroomSettingsData saved;
  saved.wifiSsid = "owner-network";
  saved.wifiPassword = "fixture-wifi-one";
  saved.wifiPassword2 = "fixture-wifi-two";
  saved.wifiPassword3 = "fixture-wifi-three";
  saved.authToken = "fixture-operator-token";
  saved.faceHttpBase = "http://user:fixture-url-password@example.test/?token=fixture-http-token";
  saved.faceWsUrl = "ws://example.test/ws?auth_token=fixture-ws-token";
  saved.deviceId = "fixture-device";
  require(settings.save(saved), "fixture initialization failed");

  HeadroomSetupPortal portal(settings);
  require(portal.begin(), "portal should start");
  require(WiFi.selectedMode == WIFI_AP, "AP mode missing");
  require(WiFi.apPassword.length() >= 16, "setup access point has no strong password");
  require(WiFi.apPassword.length() <= 63, "setup access point password exceeds WPA length");
  const String firstPassword = WiFi.apPassword;
  WebServer& server = *WebServer::instance;
  server.request(HTTP_GET, "/");
  require(server.status == 200, "setup page unavailable");
  requireNoSecrets(server.body, saved);
  require(server.body.find(saved.wifiSsid) != std::string::npos, "ordinary SSID display regressed");

  server.request(HTTP_POST, "/save", {{"ssid", "changed-network"}, {"wifi_pw", ""},
                                     {"wifi_pw2", ""}, {"wifi_pw3", ""}, {"auth", ""},
                                     {"http_base", ""}, {"ws_url", ""}});
  require(server.status == 200, "unchanged-secret save failed");
  require(settings.data().wifiSsid == "changed-network", "ordinary settings were not saved");
  require(settings.data().wifiPassword == saved.wifiPassword, "blank erased first password");
  require(settings.data().wifiPassword2 == saved.wifiPassword2, "blank erased second password");
  require(settings.data().wifiPassword3 == saved.wifiPassword3, "blank erased third password");
  require(settings.data().authToken == saved.authToken, "blank erased operator token");
  require(settings.data().faceHttpBase == saved.faceHttpBase, "blank erased HTTP endpoint");
  require(settings.data().faceWsUrl == saved.faceWsUrl, "blank erased WS endpoint");
  requireNoSecrets(server.body, saved);

  server.request(HTTP_POST, "/save", {{"wifi_pw", "replacement-one"}, {"wifi_pw2", "replacement-two"},
                                     {"wifi_pw3", "replacement-three"}, {"auth", "replacement-token"},
                                     {"http_base", "http://replacement.example.test/"},
                                     {"ws_url", "ws://replacement.example.test/ws"}});
  require(server.status == 200, "replacement save failed");
  require(settings.data().wifiPassword == "replacement-one", "password replacement failed");
  require(settings.data().wifiPassword2 == "replacement-two", "second password replacement failed");
  require(settings.data().wifiPassword3 == "replacement-three", "third password replacement failed");
  require(settings.data().authToken == "replacement-token", "token replacement failed");
  require(settings.data().faceHttpBase == "http://replacement.example.test/", "HTTP replacement failed");
  require(settings.data().faceWsUrl == "ws://replacement.example.test/ws", "WS replacement failed");

  for (const char* field : {"wifi_pw", "wifi_pw2", "wifi_pw3", "auth", "http_base", "ws_url"}) {
    require(settings.save(saved), "reset failed");
    const String clear = String("clear_") + field;
    server.request(HTTP_POST, "/save", {{field, "conflicting-value"}, {clear, "1"}});
    require(server.status == 400, "ambiguous replacement and clear accepted");
    require(settings.data().authToken == saved.authToken, "conflicting save mutated settings");
    requireNoSecrets(server.body, saved);
  }

  require(settings.save(saved), "reset failed");
  Preferences::failWrites = true;
  server.request(HTTP_POST, "/save", {});
  require(server.status == 500, "save error response regressed");
  requireNoSecrets(server.body, saved);
  Preferences::failWrites = false;

  server.request(HTTP_POST, "/save", {{"clear_wifi_pw", "1"}, {"clear_wifi_pw2", "1"},
                                     {"clear_wifi_pw3", "1"}, {"clear_auth", "1"},
                                     {"clear_http_base", "1"}, {"clear_ws_url", "1"}});
  require(server.status == 200, "explicit clear failed");
  const auto cleared = settings.data();
  require(cleared.wifiPassword.empty() && cleared.wifiPassword2.empty()
          && cleared.wifiPassword3.empty() && cleared.authToken.empty()
          && cleared.faceHttpBase.empty() && cleared.faceWsUrl.empty(), "explicit clear did not clear secrets");
  HeadroomSettings reloaded;
  reloaded.begin();
  require(reloaded.data().authToken.empty(), "explicit token clear was undone on restart");
  require(reloaded.data().wifiPassword.empty(), "password clear was undone on restart");
  // Older saved empty tokens retain the existing compile-default migration.
  Preferences::values.erase("auth_set");
  HeadroomSettings legacy;
  legacy.begin();
  require(legacy.data().authToken == "compile-fixture-token", "legacy migration regressed");

  HeadroomSetupPortal second(settings);
  require(second.begin(), "second setup start failed");
  require(WiFi.apPassword != firstPassword, "setup key reused across starts");
  WiFi.succeeds = false;
  HeadroomSetupPortal failed(settings);
  require(!failed.begin(), "failed AP creation reported success");
  std::cout << "setup portal security controls passed\n";
}
