#pragma once
#include "Arduino.h"
using framesize_t = int;
using esp_err_t = int;
constexpr int ESP_OK = 0;
constexpr int FRAMESIZE_VGA = 0, FRAMESIZE_QXGA = 1, FRAMESIZE_UXGA = 2;
constexpr int LEDC_TIMER_0 = 0, LEDC_CHANNEL_0 = 0, PIXFORMAT_JPEG = 0;
constexpr int CAMERA_FB_IN_PSRAM = 0, CAMERA_GRAB_LATEST = 0, CAMERA_GRAB_WHEN_EMPTY = 1;
struct camera_config_t {
  int pin_pwdn, pin_reset, pin_xclk, pin_sccb_sda, pin_sccb_scl, sccb_i2c_port;
  int pin_d0, pin_d1, pin_d2, pin_d3, pin_d4, pin_d5, pin_d6, pin_d7;
  int pin_vsync, pin_href, pin_pclk, xclk_freq_hz, ledc_timer, ledc_channel;
  int pixel_format, frame_size, jpeg_quality, fb_count, fb_location, grab_mode;
};
struct sensor_t;
using setter_t = int (*)(sensor_t*, int);
struct sensor_t {
  struct { unsigned PID = 0x3660; } id;
  struct {
    int sharpness = 0, denoise = 0, contrast = 0, brightness = 0, saturation = 0;
    int quality = 12, hmirror = 0, vflip = 0, framesize = 0;
  } status;
  setter_t set_sharpness, set_denoise, set_contrast, set_brightness, set_saturation;
  setter_t set_quality, set_hmirror, set_vflip, set_framesize;
};
inline int sensorMutations = 0, sensorReads = 0, frameReads = 0;
inline bool sensorPresent = true;
#define CAMERA_TEST_SETTER(name) inline int set_##name(sensor_t* s, int value) { \
  ++sensorMutations; s->status.name = value; return 0; }
CAMERA_TEST_SETTER(sharpness)
CAMERA_TEST_SETTER(denoise)
CAMERA_TEST_SETTER(contrast)
CAMERA_TEST_SETTER(brightness)
CAMERA_TEST_SETTER(saturation)
CAMERA_TEST_SETTER(quality)
CAMERA_TEST_SETTER(hmirror)
CAMERA_TEST_SETTER(vflip)
CAMERA_TEST_SETTER(framesize)
#undef CAMERA_TEST_SETTER
inline sensor_t fakeSensor = {{}, {}, set_sharpness, set_denoise, set_contrast,
  set_brightness, set_saturation, set_quality, set_hmirror, set_vflip, set_framesize};
inline sensor_t* esp_camera_sensor_get() {
  ++sensorReads; return sensorPresent ? &fakeSensor : nullptr;
}
struct camera_fb_t { uint8_t* buf; size_t len; };
inline uint8_t fakeJpeg[] = {0xff, 0xd8, 0xff, 0xd9};
inline camera_fb_t fakeFrame = {fakeJpeg, sizeof(fakeJpeg)};
inline esp_err_t esp_camera_init(camera_config_t*) { return ESP_OK; }
inline esp_err_t esp_camera_deinit() { return ESP_OK; }
inline camera_fb_t* esp_camera_fb_get() { ++frameReads; return &fakeFrame; }
inline void esp_camera_fb_return(camera_fb_t*) {}
struct ResolutionStub { int width, height; };
inline ResolutionStub resolution[] = {{640,480},{2048,1536},{1600,1200}};
