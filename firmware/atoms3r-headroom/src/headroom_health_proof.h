#pragma once

#include <Arduino.h>
#include <mbedtls/md.h>

// Wire v1 shared with scripts/atoms3r_health_proof.mjs and health_proof.py:
// UTF-8 "minimum-headroom-health-proof-v1\n<nonce>\n<deviceId>\n<IPv4>\n".
// Nonce is exactly 64 lowercase hex chars; ID is 1..128 printable ASCII.
inline bool headroomHealthProofFieldsValid(const String& nonce, const String& deviceId) {
  if (nonce.length() != 64 || deviceId.length() < 1 || deviceId.length() > 128) return false;
  for (size_t i = 0; i < nonce.length(); ++i) {
    const char c = nonce.charAt(i);
    if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
  }
  for (size_t i = 0; i < deviceId.length(); ++i) {
    const uint8_t c = static_cast<uint8_t>(deviceId.charAt(i));
    if (c < 0x20 || c > 0x7e) return false;
  }
  return true;
}

inline String headroomHealthProof(const String& token, const String& nonce, const String& deviceId,
                                  const String& actualIp) {
  if (token.length() == 0 || !headroomHealthProofFieldsValid(nonce, deviceId)) return String();
  String message = F("minimum-headroom-health-proof-v1\n");
  message += nonce;
  message += '\n';
  message += deviceId;
  message += '\n';
  message += actualIp;
  message += '\n';
  unsigned char digest[32];
  const mbedtls_md_info_t* info = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if (!info || mbedtls_md_hmac(info, reinterpret_cast<const unsigned char*>(token.c_str()), token.length(),
                              reinterpret_cast<const unsigned char*>(message.c_str()), message.length(), digest) != 0) {
    return String();
  }
  const char* hex = "0123456789abcdef";
  String result;
  result.reserve(64);
  for (size_t i = 0; i < sizeof(digest); ++i) {
    result += hex[digest[i] >> 4];
    result += hex[digest[i] & 15];
  }
  return result;
}
