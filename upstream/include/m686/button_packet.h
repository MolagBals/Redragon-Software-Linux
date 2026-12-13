#ifndef M686_BUTTON_PACKET_H
#define M686_BUTTON_PACKET_H

#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>

namespace redragon_m686 {
inline std::size_t button_pair_index(int key) {
    if (key < 0 || key > 11) throw std::out_of_range("M686 button index must be 0..11");
    return static_cast<std::size_t>(key / 2);
}

// Build one M686 mapping report while preserving the packet's fixed header,
// trailer, and checksum byte. The report carries a pair of 4-byte button slots.
inline std::array<std::uint8_t, 17> button_pair_packet(
    const std::array<std::uint8_t, 17>& base,
    const std::array<std::uint8_t, 4>& first,
    const std::array<std::uint8_t, 4>& second) {
    auto packet = base;
    for (std::size_t i = 0; i < 4; ++i) {
        packet[6 + i] = first[i];
        packet[10 + i] = second[i];
    }
    return packet;
}
} // namespace redragon_m686

// Kept for the standalone packet-builder test and simple consumers.
inline std::array<std::uint8_t, 17> m686_make_button_packet(
    const std::array<std::uint8_t, 17>& base,
    const std::array<std::uint8_t, 4>& first,
    const std::array<std::uint8_t, 4>& second) {
    return redragon_m686::button_pair_packet(base, first, second);
}

#endif
