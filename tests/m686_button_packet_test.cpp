#include <array>
#include <cstdint>
#include <iostream>

#include "../upstream/include/m686/button_packet.h"

int main() {
    std::array<std::uint8_t, 17> base{};
    for (std::size_t i = 0; i < base.size(); ++i) base[i] = static_cast<std::uint8_t>(i);
    const std::array<std::uint8_t, 4> first{0xa1, 0xa2, 0xa3, 0xa4};
    const std::array<std::uint8_t, 4> second{0xb1, 0xb2, 0xb3, 0xb4};

    const auto packet = redragon_m686::button_pair_packet(base, first, second);
    for (std::size_t i = 0; i < packet.size(); ++i) {
        std::uint8_t expected = base[i];
        if (i >= 6 && i <= 9) expected = first[i - 6];
        if (i >= 10 && i <= 13) expected = second[i - 10];
        if (packet[i] != expected) {
            std::cerr << "wrong byte at " << i << '\n';
            return 1;
        }
    }

    if (redragon_m686::button_pair_index(0) != 0 ||
        redragon_m686::button_pair_index(1) != 0 ||
        redragon_m686::button_pair_index(10) != 5 ||
        redragon_m686::button_pair_index(11) != 5) {
        std::cerr << "wrong button pair index\n";
        return 1;
    }

    try {
        (void)redragon_m686::button_pair_index(12);
    } catch (const std::out_of_range&) {
        return 0;
    }
    std::cerr << "invalid key index was accepted\n";
    return 1;
}
