#!/usr/bin/env python3
import colorsys
import signal
import subprocess
import sys
import time

import spidev


LED_COUNT = 12
SPI_BUS = 0
SPI_DEVICE = 0
SPI_SPEED_HZ = 1_000_000
BRIGHTNESS = 16
ENABLE_GPIO_CHIP = "gpiochip0"
ENABLE_GPIO_LINE = "GPIO5"
ANIMATION_SECONDS = 3.0
FRAME_DELAY_SECONDS = 0.05


def build_frame(pixels):
    frame = [0, 0, 0, 0]
    for red, green, blue in pixels:
        frame.extend(
            [
                0b11100000 | BRIGHTNESS,
                blue & 0xFF,
                green & 0xFF,
                red & 0xFF,
            ]
        )
    frame.extend([0xFF] * (LED_COUNT // 2 + 8))
    return frame


def hsv_ring(offset):
    pixels = []
    for index in range(LED_COUNT):
        hue = (index / LED_COUNT + offset) % 1.0
        red, green, blue = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
        pixels.append((int(red * 255), int(green * 255), int(blue * 255)))
    return pixels


def write_pixels(spi, pixels):
    spi.xfer2(build_frame(pixels))


def main():
    gpio_process = subprocess.Popen(
        ["gpioset", "-c", ENABLE_GPIO_CHIP, f"{ENABLE_GPIO_LINE}=1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    spi = spidev.SpiDev()
    try:
        time.sleep(0.1)
        spi.open(SPI_BUS, SPI_DEVICE)
        spi.max_speed_hz = SPI_SPEED_HZ
        spi.mode = 0

        start = time.monotonic()
        while True:
            elapsed = time.monotonic() - start
            if elapsed >= ANIMATION_SECONDS:
                break
            offset = elapsed / 1.2
            write_pixels(spi, hsv_ring(offset))
            time.sleep(FRAME_DELAY_SECONDS)

        write_pixels(spi, [(0, 0, 0)] * LED_COUNT)
        return 0
    finally:
        try:
            spi.close()
        except Exception:
            pass
        if gpio_process.poll() is None:
            gpio_process.send_signal(signal.SIGTERM)
            try:
                gpio_process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                gpio_process.kill()
                gpio_process.wait(timeout=1.0)


if __name__ == "__main__":
    sys.exit(main())
