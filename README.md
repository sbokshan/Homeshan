# ReSpeaker Bootstrap

This repo packages the local ReSpeaker 4-Mic Raspberry Pi work so it can be reapplied after reinstalling Raspberry Pi OS or testing an older kernel.

What is included:
- `patches/hintak-respeaker-rpi4.patch`
  Applies the current local changes on top of HinTak's `seeed-voicecard` tree at commit `1a07cfa0e17d27b29a9af0c40a3bfb0d364d8c48`.
- `scripts/install_respeaker_4mic.sh`
  Clones the upstream driver repo, applies the patch, builds the overlay and modules, installs them, and updates `config.txt`.
- `scripts/wakeword_listen.py`
- `scripts/respeaker_led_test.py`
- `scripts/run_wakeword.sh`
- `docs/respeaker_resume_2026-03-14.md`
  Saved debugging notes and current state.

Recommended target OS:
- Raspberry Pi OS Lite Legacy (Bullseye), kernel `6.1.x`

Quick start on a fresh Pi:

```bash
git clone <your-remote-url>
cd respeaker-bootstrap
sudo ./scripts/install_respeaker_4mic.sh
sudo reboot
```

After reboot:

```bash
uname -r
arecord -l
arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_test.wav
python3 - <<'PY'
import wave, struct
w = wave.open('/tmp/respeaker_test.wav', 'rb')
frames = w.readframes(w.getnframes())
data = struct.unpack('<{}i'.format(len(frames)//4), frames)
print('nonzero', sum(1 for x in data if x), 'peak', max((abs(x) for x in data), default=0))
PY
```

If you want wake-word testing afterward:
- create or restore `/home/homeshan/models/homeshan.tflite`, or let the listener fall back to built-in `hey_mycroft`
- recreate the OpenWakeWord venv
- run `scripts/run_wakeword.sh`

Important note:
- This patchset fixes the transport-side failure on the current machine, but the most recent `6.12` kernel still produced all-zero audio samples.
- The next practical test target is Bullseye Legacy on `6.1.x`, not more patching on `6.12`.
