#pragma once
#include "MatcPanel.h"

namespace matc {

constexpr uint8_t trackerOpcode = 0xf0;
constexpr uint8_t statusOpcode = 0xf1;
using StatusSender = void (*)();

class TrackFrameReader {
 public:
  bool accept(uint8_t byte, TrackSender send, StatusSender reply = nullptr) {
    if (used_ == 0 && byte != 0xfe) return false;
    if (used_ == 1 && byte != 0xef) {
      used_ = byte == 0xfe ? 1 : 0;
      return false;
    }
    frame_[used_++] = byte;
    if (used_ == 5) {
      const bool track = frame_[2] == trackerOpcode && frame_[4] == sizeof(Track);
      const bool status = frame_[2] == statusOpcode && frame_[4] == 0;
      if (frame_[3] != 0 || (!track && !status)) {
        used_ = byte == 0xfe ? 1 : 0;
        return false;
      }
    }
    if (used_ < 5) return false;
    const size_t size = frame_[4];
    if (used_ != size + 9) return false;
    used_ = 0;
    const uint8_t *payload = frame_ + 5;
    uint16_t expected = 0;
    for (size_t index = 0; index < size; ++index) expected += payload[index];
    const uint8_t *tail = payload + size;
    const uint16_t supplied = (uint16_t(tail[0]) << 8) | tail[1];
    if (expected != supplied || tail[2] != '\r' || tail[3] != '\n') return false;
    if (frame_[2] == statusOpcode) {
      if (reply) reply();
      return false;
    }
    return dispatchTrack(trackerOpcode, frame_[2], payload, size, send);
  }

 private:
  uint8_t frame_[sizeof(Track) + 9]{};
  size_t used_ = 0;
};

}
