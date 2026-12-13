#include <array>
#include <cassert>
#include <cstdint>
#include "button_packet.h"

int main() {
    const std::array<std::uint8_t, 17> base = {
        0x08, 0x07, 0x00, 0x00, 0x70, 0x08,
        0x05, 0x00, 0x00, 0x50, 0x05, 0x00, 0x00, 0x50, 0x00, 0x00, 0x24
    };
    const std::array<std::uint8_t, 4> first = {0x11, 0x22, 0x33, 0x44};
    const std::array<std::uint8_t, 4> second = {0xaa, 0xbb, 0xcc, 0xdd};
    const auto packet = m686_make_button_packet(base, first, second);

    for (std::size_t i = 0; i < 6; ++i) assert(packet[i] == base[i]);
    for (std::size_t i = 0; i < 4; ++i) {
        assert(packet[6 + i] == first[i]);
        assert(packet[10 + i] == second[i]);
    }
    for (std::size_t i = 14; i < 17; ++i) assert(packet[i] == base[i]);
}
