#!/usr/bin/env python3
import argparse
import colorsys
import os
import subprocess
import sys
import time

import numpy as np

try:
    import spidev
except ModuleNotFoundError:
    dist_packages = "/usr/lib/python3/dist-packages"
    if dist_packages not in sys.path:
        sys.path.append(dist_packages)
    import spidev

try:
    import gpiod
except ModuleNotFoundError:
    dist_packages = "/usr/lib/python3/dist-packages"
    if dist_packages not in sys.path:
        sys.path.append(dist_packages)
    import gpiod


LED_COUNT = 12
LED_GPIO = 5
LED_SPI_BUS = 0
LED_SPI_DEVICE = 0
LED_BRIGHTNESS = 16


class PixelRing:
    def __init__(
        self,
        led_count: int = LED_COUNT,
        gpio_pin: int = LED_GPIO,
        spi_bus: int = LED_SPI_BUS,
        spi_device: int = LED_SPI_DEVICE,
        brightness: int = LED_BRIGHTNESS,
    ):
        self.led_count = led_count
        self.gpio_pin = gpio_pin
        self.brightness = max(1, min(31, brightness))
        self.spi = spidev.SpiDev()
        self.spi.open(spi_bus, spi_device)
        self.spi.max_speed_hz = 8000000

        self._gpio_request = None
        self._enable_gpio()

        self.clear()

    def _enable_gpio(self):
        try:
            self._gpio_request = gpiod.request_lines(
                "/dev/gpiochip0",
                consumer="wakeword_listen",
                config={
                    self.gpio_pin: gpiod.LineSettings(
                        direction=gpiod.line.Direction.OUTPUT,
                        output_value=gpiod.line.Value.ACTIVE,
                    )
                },
            )
        except OSError as exc:
            print(f"LED GPIO enable skipped: {exc}", file=sys.stderr, flush=True)

    def _write(self, pixels):
        frame = [0x00] * 4
        for red, green, blue in pixels:
            frame.extend([0xE0 | self.brightness, blue, green, red])
        frame.extend([0xFF] * max(4, (self.led_count + 15) // 16))
        self.spi.xfer2(frame)

    def clear(self):
        self._write([(0, 0, 0)] * self.led_count)

    def rainbow(self, seconds: float = 3.0, fps: int = 24):
        frames = max(1, int(seconds * fps))
        for frame_idx in range(frames):
            offset = frame_idx / frames
            pixels = []
            for pixel_idx in range(self.led_count):
                hue = (pixel_idx / self.led_count + offset) % 1.0
                red, green, blue = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
                pixels.append((int(red * 255), int(green * 255), int(blue * 255)))
            self._write(pixels)
            time.sleep(1 / fps)
        self.clear()

    def close(self):
        try:
            self.clear()
        finally:
            self.spi.close()
            if self._gpio_request is not None:
                self._gpio_request.release()


def parse_args():
    parser = argparse.ArgumentParser(description="openWakeWord listener for ReSpeaker mic array")
    parser.add_argument(
        "--model-path",
        default=os.path.expanduser("~/models/homeshan.tflite"),
        help="Path to custom wake word .tflite model (default: ~/models/homeshan.tflite)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.5,
        help="Detection threshold (default: 0.5)",
    )
    parser.add_argument(
        "--device",
        default="plughw:CARD=seeed4micvoicec,DEV=0",
        help="ALSA capture device string for arecord (default: plughw:CARD=seeed4micvoicec,DEV=0)",
    )
    parser.add_argument(
        "--led-seconds",
        type=float,
        default=3.0,
        help="How long to animate the LED ring after detection (default: 3.0)",
    )
    parser.add_argument(
        "--led-spi-device",
        type=int,
        default=LED_SPI_DEVICE,
        help="SPI chip-select used by the LED ring (default: 0)",
    )
    parser.add_argument(
        "--led-gpio",
        type=int,
        default=LED_GPIO,
        help="GPIO pin used to enable LED ring power (default BCM 5)",
    )
    parser.add_argument(
        "--no-leds",
        action="store_true",
        help="Disable LED ring animation on detection",
    )
    parser.add_argument(
        "--test-leds",
        action="store_true",
        help="Run the rainbow animation once and exit",
    )
    parser.add_argument(
        "--print-scores",
        action="store_true",
        help="Print wake-word scores for each audio chunk",
    )
    return parser.parse_args()


def build_model(model_path: str):
    try:
        from openwakeword.model import Model
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "openwakeword is not installed in this Python environment. "
            "Activate /home/homeshan/openwakeword-venv before running wake-word detection."
        ) from exc

    if os.path.exists(model_path):
        return Model(wakeword_model_paths=[model_path])
    print(
        f"Custom model not found at {model_path}. Falling back to built-in 'hey_mycroft'.",
        file=sys.stderr,
        flush=True,
    )
    return Model()


def main():
    args = parse_args()
    pixel_ring = None
    if not args.no_leds:
        try:
            pixel_ring = PixelRing(
                gpio_pin=args.led_gpio,
                spi_device=args.led_spi_device,
            )
        except Exception as exc:
            print(f"LED ring disabled: {exc}", file=sys.stderr, flush=True)

    if args.test_leds:
        if pixel_ring is None:
            raise RuntimeError("LED test requested, but the LED ring could not be initialized")
        pixel_ring.rainbow(seconds=args.led_seconds)
        pixel_ring.close()
        return

    model = build_model(args.model_path)

    cmd = [
        "arecord",
        "-D",
        args.device,
        "-f",
        "S16_LE",
        "-c",
        "1",
        "-r",
        "16000",
        "-t",
        "raw",
        "-q",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.stdout is None:
        raise RuntimeError("Failed to open arecord stdout")

    chunk_bytes = 1280 * 2
    print("Listening...", flush=True)
    try:
        while True:
            raw = proc.stdout.read(chunk_bytes)
            if len(raw) != chunk_bytes:
                if proc.poll() is not None:
                    err = b""
                    if proc.stderr is not None:
                        err = proc.stderr.read() or b""
                    msg = err.decode("utf-8", errors="ignore").strip()
                    raise RuntimeError(f"arecord exited: {msg or 'unknown error'}")
                time.sleep(0.01)
                continue
            audio = np.frombuffer(raw, dtype=np.int16)
            scores = model.predict(audio)
            if args.print_scores:
                score_text = ", ".join(f"{label}={score:.3f}" for label, score in scores.items())
                print(score_text, flush=True)
            for label, score in scores.items():
                if score >= args.threshold:
                    print(f"Wake word detected: {label} ({score:.2f})", flush=True)
                    if pixel_ring is not None:
                        pixel_ring.rainbow(seconds=args.led_seconds)
                    time.sleep(0.4)
    except KeyboardInterrupt:
        pass
    finally:
        proc.terminate()
        proc.wait(timeout=2)
        if pixel_ring is not None:
            pixel_ring.close()


if __name__ == "__main__":
    main()
