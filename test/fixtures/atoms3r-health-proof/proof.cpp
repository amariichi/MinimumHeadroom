#include "headroom_health_proof.h"
#include <cassert>
#include <iostream>

int main() {
  const String nonce("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef");
  const String id("atom-headroom-m12");
  const auto result = headroomHealthProof("proof-test-key", nonce, id, "192.0.2.55");
  assert(std::string(result.c_str()) == "cfbcb408c80e747e8bbb8ee7f38522c079dbbfa8faede87a3a2ab4ddb81be257");
  assert(!headroomHealthProofFieldsValid("bad", id));
  assert(!headroomHealthProofFieldsValid(nonce, "line\nbreak"));
  assert(!headroomHealthProofFieldsValid(nonce, ""));
  assert(!headroomHealthProofFieldsValid(nonce, std::string(129, 'x').c_str()));
  assert(headroomHealthProof("", nonce, id, "192.0.2.55").length() == 0);
  std::cout << result.c_str();
}
