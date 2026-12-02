#pragma once
#include <cassert>
#include <cstring>
#include <string>

struct mbedtls_md_info_t {};
constexpr int MBEDTLS_MD_SHA256 = 6;
inline const mbedtls_md_info_t* mbedtls_md_info_from_type(int type) {
  assert(type == MBEDTLS_MD_SHA256);
  static mbedtls_md_info_t info;
  return &info;
}
// Boundary double: assert the exact bytes passed to bundled mbedTLS. Node and
// Python independently calculate this vector's SHA256 HMAC; firmware builds
// link the real implementation. This harness has no cryptographic dependency.
inline int mbedtls_md_hmac(const mbedtls_md_info_t*, const unsigned char* key, size_t keyLength,
                           const unsigned char* message, size_t messageLength, unsigned char* output) {
  assert(std::string(reinterpret_cast<const char*>(key), keyLength) == "proof-test-key");
  assert(std::string(reinterpret_cast<const char*>(message), messageLength) ==
         "minimum-headroom-health-proof-v1\n"
         "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
         "atom-headroom-m12\n192.0.2.55\n");
  const unsigned char digest[] = {0xcf,0xbc,0xb4,0x08,0xc8,0x0e,0x74,0x7e,0x8b,0xbb,0x8e,0xe7,0xf3,0x85,0x22,0xc0,
    0x79,0xdb,0xbf,0xa8,0xfa,0xed,0xe8,0x7a,0x3a,0x2a,0xb4,0xdd,0xb8,0x1b,0xe2,0x57};
  std::memcpy(output, digest, 32);
  return 0;
}
