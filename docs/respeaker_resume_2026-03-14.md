ReSpeaker resume state for 2026-03-14

Current status:
- ReSpeaker 4-mic array enumerates as ALSA capture card 3: seeed4micvoicec.
- OpenWakeWord environment is installed at /home/homeshan/openwakeword-venv.
- /home/homeshan/models/homeshan.tflite is missing, so wakeword_listen.py falls back to built-in hey_mycroft.

Changes already made:
- Updated /home/homeshan/wakeword_listen.py default device to plughw:3,0.
- Deployed patched /home/homeshan/seeed-voicecard-hintak/seeed-voicecard to /usr/bin/seeed-voicecard.
- Deployed patched /home/homeshan/seeed-voicecard-hintak/seeed-voicecard.service to /usr/lib/systemd/system/seeed-voicecard.service.
- Ran systemctl daemon-reload and restarted seeed-voicecard.service.

Findings before reboot:
- systemctl cat seeed-voicecard.service shows patched unit is installed.
- /boot/firmware/config.txt contains dtoverlay=seeed-4mic-voicecard and dtparam=i2s=on.
- arecord -D hw:3,0 --dump-hw-params succeeds in param negotiation but read fails with Input/output error.
- dmesg shows repeated: bcm2835-i2s fe203000.i2s: I2S SYNC error!
- I2C detect shows only 0x3b present on bus 1, which matches the 4-mic path.

Next steps after reboot:
1. Confirm service came up:
   systemctl status seeed-voicecard.service --no-pager
2. Retest raw hardware capture:
   arecord -D hw:3,0 -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot.wav
3. Check kernel log for fresh sync errors:
   dmesg | tail -n 120 | grep -iE 'I2S SYNC error|ac108|seeed|asoc|bcm2835-i2s'
4. If capture works, retest wake word:
   source /home/homeshan/openwakeword-venv/bin/activate
   timeout 8s python /home/homeshan/wakeword_listen.py --threshold 0.5

Interpretation:
- Wake-word code now points to the correct ALSA device path.
- Remaining blocker is not OpenWakeWord startup but unstable I2S capture between bcm2835-i2s and the ReSpeaker AC108 path.

Post-reboot continuation on 2026-03-14:
- Confirmed after reboot: `seeed-voicecard.service` is active (exited) and reapplied mixer state.
- Retest still failed: `arecord -D hw:3,0 -f S32_LE -c 4 -r 16000 -d 3 ...` returns `read error: Input/output error`.
- Fresh kernel log still shows `bcm2835-i2s fe203000.i2s: I2S SYNC error!`.
- Host is `Raspberry Pi 4 Model B Rev 1.5`, kernel `6.12.62+rpt-rpi-v8`.
- Local Seeed README says official support is Pi 3/4 on Raspberry Pi OS, but the repo/runtime overlay logic is clearly older than this kernel line.
- `pipewire`/`wireplumber` were using `/dev/snd/controlC0`; they were stopped for diagnostics and then restored.
- Runtime removal of `snd_bcm2835` could not be completed cleanly, so the boot-time conflict path was addressed instead.

Change made after continuation:
- Edited `/boot/firmware/config.txt` to switch `dtparam=audio=on` -> `dtparam=audio=off`.

Next steps after the next reboot:
1. Reboot so the `dtparam=audio=off` change takes effect.
2. Confirm `aplay -l` no longer shows `bcm2835 Headphones`.
3. Retest capture:
   `arecord -D hw:3,0 -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_audio_off.wav`
4. Check fresh logs:
   `dmesg | tail -n 120 | grep -iE 'I2S SYNC error|ac108|seeed|asoc|bcm2835-i2s'`
5. If capture works, retest wake word:
   `source /home/homeshan/openwakeword-venv/bin/activate`
   `timeout 8s python /home/homeshan/wakeword_listen.py --threshold 0.5`

Pending action:
- User requested reboot after updating notes so the `dtparam=audio=off` boot change can be tested immediately on next startup.

Continuation after reboot verification on 2026-03-14:
- System booted at `2026-03-14 15:03:59`, so the reboot did occur.
- `/boot/firmware/config.txt` still contains `dtparam=audio=off` and `dtoverlay=seeed-4mic-voicecard`.
- `aplay -l` now shows only HDMI playback devices; `bcm2835 Headphones` is gone.
- ReSpeaker capture card index changed from `card 3` to `card 2`.
- `arecord -l` shows:
  `card 2: seeed4micvoicec [seeed-4mic-voicecard], device 0: bcm2835-i2s-ac10x-codec0 ac10x-codec0-0`
- Retest with old path `hw:3,0` fails immediately because card 3 no longer exists.
- Retest with current path `hw:2,0` still fails:
  `arecord: pcm_read:2272: read error: Input/output error`
- `dmesg` still shows many AC108 register read/write failures and fresh:
  `bcm2835-i2s fe203000.i2s: I2S SYNC error!`
- `amixer -c 2 scontrols` succeeds and exposes ADC/digital volume controls, so ALSA control access exists even though PCM capture fails.

Updated interpretation:
- Disabling onboard audio fixed the card renumbering/conflict side effect but did not resolve the core I2S sync failure.
- Wake-word testing is still blocked by the kernel/driver path, and `wakeword_listen.py` must be updated to use `hw:2,0` or `plughw:2,0` once capture is stable.

Suggested next steps:
1. Inspect the deployed driver/service script for anything still assuming the old card ordering or legacy Pi audio path.
2. Compare this patched tree against the upstream `seeed-voicecard` overlay/driver expectations for current Raspberry Pi kernels.
3. If the software path looks exhausted, verify hardware seating/power/cable orientation for the ReSpeaker board because the repeated AC108 register I/O failures are consistent with codec communication problems.

Driver audit continuation on 2026-03-14:
- The service script is not driving the PCM stream directly; it mainly restores mixer state and deploys `/etc/asound.conf`.
- `amixer -c 2 sget 'CH1 digital volume'` and `amixer -c 2 sget 'ADC1 PGA gain'` both succeed, so live AC108 register reads work at runtime.
- `arecord -L` exposes `ac108`, `default`, `sysdefault`, and raw `hw/plughw` devices for `seeed4micvoicec`, but capture fails with `Input/output error` through all tested paths.
- The 4-mic overlay sets:
  `seeed-voice-card,bitclock-master = <&codec_dai>;`
  `seeed-voice-card,frame-master = <&codec_dai>;`
  which makes the Pi `bcm2835-i2s` side operate as slave.
- Working hypothesis: forcing `bcm2835-i2s` into slave mode is the reason for the fresh `bcm2835-i2s ... I2S SYNC error!` on current kernels.

Changes made after audit:
- Patched `/home/homeshan/seeed-voicecard-hintak/seeed-4mic-voicecard-overlay.dts` to make `cpu_dai` the bitclock/frame master.
- Rebuilt overlays with `/home/homeshan/seeed-voicecard-hintak/builddtbo.sh`.
- Installed the rebuilt `seeed-4mic-voicecard.dtbo` to `/boot/firmware/overlays/seeed-4mic-voicecard.dtbo`.
- Updated `/home/homeshan/wakeword_listen.py` to use `plughw:CARD=seeed4micvoicec,DEV=0` instead of a numeric card index.

Next step:
1. Reboot to load the patched DT overlay.
2. After reboot, retest:
   `arecord -l`
   `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_master_swap.wav`
   `dmesg | tail -n 120 | grep -iE 'I2S SYNC error|ac108|seeed|asoc|bcm2835-i2s'`
3. If capture works, retest wake-word listener with the updated stable device string.

Verification after master/slave DT overlay patch on 2026-03-14:
- `seeed-voicecard.service` is active after boot.
- `aplay -l` still shows only HDMI playback devices; onboard `bcm2835 Headphones` remains disabled.
- `arecord -l` still shows the ReSpeaker as:
  `card 2: seeed4micvoicec [seeed-4mic-voicecard], device 0: bcm2835-i2s-ac10x-codec0 ac10x-codec0-0`
- Critical change: `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_master_swap.wav`
  completed successfully and produced a 32-bit, 4-channel, 16 kHz WAV file.
- Fresh `dmesg` after the successful capture no longer shows `bcm2835-i2s ... I2S SYNC error!`.
- A script-path capture test with
  `timeout 5s arecord -D 'plughw:CARD=seeed4micvoicec,DEV=0' -f S16_LE -c 1 -r 16000 -t raw -q > /tmp/respeaker_script_path.raw`
  also ran successfully and wrote audio data.
- `timeout 8s python /home/homeshan/wakeword_listen.py --threshold 0.5` stayed up until timeout with no `arecord` failure.
- `/home/homeshan/models/homeshan.tflite` is still missing, so the listener continues to fall back to the built-in `hey_mycroft` model.

Current interpretation:
- The DT overlay change that made the CPU DAI the bitclock/frame master appears to have fixed the core ReSpeaker capture failure on this kernel.
- The remaining gap is functional wake-word validation with either the built-in model spoken aloud or a restored custom model at `/home/homeshan/models/homeshan.tflite`.

Suggested next steps:
1. Run the listener interactively and speak `hey mycroft` near the mic array to verify end-to-end detection.
2. If the custom wake word is desired, place the trained model at `/home/homeshan/models/homeshan.tflite` and retest.
3. If long-term stability matters, capture a longer sample and optionally inspect channel data quality/noise floor.

Continuation after functional wake-word and LED work on 2026-03-14:
- Confirmed the ReSpeaker LED ring is controlled over SPI and requires `GPIO5` high as a power-enable line.
- Added standalone LED test script at `/home/homeshan/respeaker_led_test.py`:
  - drives `GPIO5`
  - runs a 3-second rotating rainbow animation
  - turns LEDs off cleanly on exit
- Updated `/home/homeshan/wakeword_listen.py` to trigger the same 3-second rainbow animation on wake-word detection.
- Tried switching to Picovoice Porcupine briefly:
  - installed `pvporcupine 4.0.2` in `/home/homeshan/openwakeword-venv`
  - then reverted listener back to `dscripka/openWakeWord` per user request
- Added `--print-scores` to `/home/homeshan/wakeword_listen.py` for live score debugging.

Critical audio findings after wake-word debugging:
- `openWakeWord` live scores stayed flat at `0.000` for all built-in models, including `hey_mycroft`.
- Direct microphone recordings from:
  - `hw:seeed4micvoicec`
  - `plughw:CARD=seeed4micvoicec,DEV=0`
  - `ac108`
  all produced valid WAV containers with sample data consisting entirely of zeros.
- ALSA PCM state during active recording shows the stream is genuinely running:
  - `/proc/asound/card2/pcm0c/sub0/status` shows `state: RUNNING`
  - `hw_ptr` advances during capture
  - long recordings still contain `nonzero 0`, `peak 0`
- Mixer investigation:
  - card exposes only `ADC[1-4] PGA gain` and `CH[1-4] digital volume`
  - service and persisted state were restoring all `ADCx PGA gain` values to `0`
  - live `amixer` writes to set `ADCx PGA gain` to `20` do stick now
  - even with live ADC gains at `20` and digital volume at `222`, PCM output remains all zeros

Low-level ASoC/DAPM findings:
- `/sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/*` shows:
  - `Capture` stream becomes active during recording
  - but `ADC EN`, `ADC1..4`, `MICxBIAS`, `Channel x EN`, `Channel x AAF`, and `DSM EN` remain `Off`
  - codec/card `bias_level` stays `Standby` even while ALSA capture is running
- Interpretation:
  - PCM stream startup is no longer failing at the I2S transport layer
  - the AC108 analog capture path never powers up, so the stream delivers zeros
  - likely a DAPM/stream-gating issue in the AC108 driver on this kernel

Driver/service patches made after this diagnosis:
- Patched local source `/home/homeshan/seeed-voicecard-hintak/seeed-voicecard`:
  - 4-mic restore path now sets all `ADCx PGA gain` controls to `20`
- Patched local source `/home/homeshan/seeed-voicecard-hintak/ac108_asound.state`:
  - persisted `ADC1..4 PGA gain` values changed from `0` to `20`
- Patched local source `/home/homeshan/seeed-voicecard-hintak/ac108.c`:
  - removed `"Capture"` stream gating from `SND_SOC_DAPM_AIF_IN(...)` widgets for `Channel 1..4 AAF`
  - removed `"Capture"` stream gating from `SND_SOC_DAPM_ADC(...)` widgets for `ADC1..4`
  - rationale: on this kernel the stream runs, but DAPM leaves those widgets `stream Capture inactive` and never powers the analog path
- Rebuilt patched AC108 module successfully:
  - `/home/homeshan/seeed-voicecard-hintak/snd-soc-ac108.ko`
- Installed patched AC108 module for next boot:
  - `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Ran `depmod -a`
- Installed patched helper/state files live:
  - `/usr/bin/seeed-voicecard`
  - `/etc/voicecard/ac108_asound.state`

Important runtime limitation before reboot:
- Could not hot-swap the already loaded `snd_soc_ac108` / `snd_soc_seeed_voicecard` stack cleanly.
- Even after stopping PipeWire/WirePlumber, `modprobe -r snd_soc_seeed_voicecard snd_soc_ac108` still reported the module in use.
- Therefore the patched AC108 DAPM change is installed on disk but not active until the next reboot.

Pending action:
- User requested reminder notes before reboot so the next session can continue from the patched AC108 driver test.

First steps after reboot:
1. Confirm booted into the same kernel and the ReSpeaker card still enumerates:
   - `uname -r`
   - `arecord -l`
2. Confirm the patched helper/state is active:
   - `grep -n "ADC1 PGA gain" /usr/bin/seeed-voicecard`
   - `amixer -c seeed4micvoicec contents`
3. Retest raw 4-channel capture:
   - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav`
4. Measure whether the WAV is still zero:
   - `python3 - <<'PY'`
   - `import wave, numpy as np`
   - `w=wave.open('/tmp/respeaker_post_reboot_patch.wav','rb')`
   - `d=np.frombuffer(w.readframes(w.getnframes()), dtype=np.int32)`
   - `print('nonzero', int(np.count_nonzero(d)), 'peak', int(np.max(np.abs(d))) if d.size else 0)`
   - `PY`
5. Check live DAPM state during active capture:
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/Capture`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC1`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/MIC1BIAS`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC EN`
6. If capture becomes non-zero:
   - retest listener:
     `source /home/homeshan/openwakeword-venv/bin/activate`

Continuation after rebooted AC108 DAPM test on 2026-03-14 20:25 EDT:
- Booted kernel is still `6.12.62+rpt-rpi-v8`.
- `seeed-voicecard.service` is active and now restores all `ADCx PGA gain` controls to `20`.
- `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav`
  still completes successfully but the payload remains silent:
  - `channels 4 width 4 rate 16000 frames 48000 bytes 128000`
  - `nonzero 0 peak 0`
- Live-state check during a 20-second active capture showed:
  - `/proc/asound/card2/pcm0c/sub0/status` reports `state: RUNNING` and advancing `hw_ptr`
  - `Capture` widget is `stream Capture active`
  - but `ADC1`, `MIC1BIAS`, `Channel 1 EN`, `ADC EN`, and `DSM EN` all remain `Off`
- New finding:
  - local `ac108.c` had no DAPM routes from the codec-side `Capture` endpoint back to `ADC1..4`
  - without those routes, DAPM has no complete active path from the running stream into the analog capture chain

Changes made after this finding:
- Patched `/home/homeshan/seeed-voicecard-hintak/ac108.c` to add:
  - `{ "Capture", NULL, "ADC1" }`
  - `{ "Capture", NULL, "ADC2" }`
  - `{ "Capture", NULL, "ADC3" }`
  - `{ "Capture", NULL, "ADC4" }`
- Rebuilt `snd-soc-ac108.ko` successfully in `/home/homeshan/seeed-voicecard-hintak`
- Installed updated module on disk at:
  `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Ran `sudo depmod -a`
- Verified installed module `srcversion` changed to:
  `448200AFC615DD425E68073`

Important runtime limitation:
- Tried to hot-reload the driver by stopping PipeWire/WirePlumber and running:
  `sudo modprobe -r snd_soc_seeed_voicecard snd_soc_ac108`
- unload still failed with:
  `modprobe: FATAL: Module snd_soc_seeed_voicecard is in use.`
- user audio services were restored afterward
- therefore the new `Capture -> ADC` DAPM route patch is installed on disk but not active until the next reboot

Next steps after the next reboot:
1. Confirm the updated module is loaded:
   - `modinfo snd_soc_ac108 | grep srcversion`
   - expect `448200AFC615DD425E68073`
2. Retest capture:
   - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_capture_routes.wav`
3. Recheck sample payload:
   - `python3 - <<'PY'`
   - `import wave, struct`
   - `w=wave.open('/tmp/respeaker_after_capture_routes.wav','rb')`
   - `d=struct.unpack('<{}i'.format(w.getnframes()*w.getnchannels()), w.readframes(w.getnframes()))`
   - `print('nonzero', sum(1 for v in d if v), 'peak', max((abs(v) for v in d), default=0))`
   - `PY`
4. During an active longer capture, recheck:
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/Capture`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC1`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/MIC1BIAS`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC EN`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/DSM EN`
5. If samples become non-zero, retest:
   - `source /home/homeshan/openwakeword-venv/bin/activate`
   - `python /home/homeshan/wakeword_listen.py --print-scores --threshold 0.5`

Continuation after resuming from this note on 2026-03-14:
- Confirmed current boot is still kernel `6.12.62+rpt-rpi-v8`.
- `arecord -l` still shows the ReSpeaker as `card 2: seeed4micvoicec`.
- `/usr/bin/seeed-voicecard` still contains the patched `ADC1 PGA gain` restore line.
- Fresh retest still fails functionally:
  `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav`
  produces a valid WAV with `nonzero 0 peak 0`.
- Live DAPM check during an active capture still shows:
  - `Capture: Off ... stream Capture active`
  - `ADC1: Off`
  - `MIC1BIAS: Off`
  - `ADC EN: Off`
  - `bias_level` remains `Standby`

Interpretation after this retest:
- The earlier `ac108_force_capture_path_on()` change in `hw_params()` is not sufficient on this kernel because the codec remains in `Standby` during capture.
- The analog path is still not powering even though the PCM stream starts and the AC108 transport path stays stable.

Additional patch made after this retest:
- Patched `/home/homeshan/seeed-voicecard-hintak/ac108.c` again to add:
  - `ac108_force_capture_runtime_on(...)`
  - call `snd_soc_dapm_force_bias_level(..., SND_SOC_BIAS_ON)` plus `snd_soc_dapm_sync(...)`
  - invoke that helper from capture `startup`, `prepare`, and `trigger START/RESUME/PAUSE_RELEASE`
- Rebuilt the module successfully with:
  `make -C /lib/modules/$(uname -r)/build M=/home/homeshan/seeed-voicecard-hintak modules`
- Installed the rebuilt module for next boot at:
  `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Verified the on-disk staged module changed to:
  `srcversion: 651C4DB0A1338679AA00BF2`

Runtime limitation after this second patch:
- Tried a live swap by stopping user `pipewire`/`wireplumber`, but
  `sudo modprobe -r snd_soc_seeed_voicecard snd_soc_ac108 snd_soc_bcm2835_i2s`
  still failed with `Module snd_soc_seeed_voicecard is in use`.
- User audio services were restored afterward.
- Therefore this second AC108 patch is staged on disk but not yet active until reboot.

Next step after the next reboot:
1. Reboot to load the newly staged AC108 module with forced DAPM bias-on in capture lifecycle hooks.
2. Retest raw capture:
   `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_bias_fix.wav`
3. Measure whether the WAV is still zero:
   `python3 -c "import wave, struct; w=wave.open('/tmp/respeaker_post_reboot_bias_fix.wav','rb'); d=w.readframes(w.getnframes()); w.close(); vals=struct.unpack('<%di' % (len(d)//4), d) if d else (); print('nonzero', sum(1 for v in vals if v), 'peak', max((abs(v) for v in vals), default=0))"`
4. Check live DAPM state during active capture again:
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/bias_level`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC1`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/MIC1BIAS`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC EN`
5. If capture becomes non-zero, retest:
   `source /home/homeshan/openwakeword-venv/bin/activate`
   `python /home/homeshan/wakeword_listen.py --threshold 0.5 --print-scores`

Continuation after resuming on 2026-03-14 evening:
- Verified current boot state still matches the prior checkpoint:
  - kernel is still `6.12.62+rpt-rpi-v8`
  - `arecord -l` still shows ReSpeaker on `card 2`
  - `aplay -l` still shows only HDMI playback devices
- Verified helper/state at runtime:
  - `/usr/bin/seeed-voicecard` still restores `ADC1..4 PGA gain` to `20`
  - `amixer -c seeed4micvoicec contents` shows `ADC1..4 PGA gain = 20`
  - `CH1..4 digital volume = 222`
- Retested capture:
  - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav`
  - WAV analysis still returns `nonzero 0`, `peak 0`
- Rechecked live DAPM during active capture:
  - `Capture` shows `stream Capture active`
  - `ADC1` still shows `Off` and `stream Capture inactive`
  - `MIC1BIAS`, `ADC EN`, `Channel 1 EN`, and `Channel 1 AAF` all remain `Off`
- Important finding:
  - the local `/home/homeshan/seeed-voicecard-hintak/ac108.c` was not actually in the patched state described earlier
  - it still had `SND_SOC_DAPM_ADC("ADCx", "Capture", ...)` and the `Channel x EN` supply was not part of the active route into `Channel x AAF`

Driver fix applied during this continuation:
- Patched `/home/homeshan/seeed-voicecard-hintak/ac108.c` again:
  - changed `Channel 1..4 AAF` widgets to `SND_SOC_NOPM`
  - changed `ADC1..4` widgets to `SND_SOC_DAPM_ADC(..., NULL, ...)`
  - added routes:
    - `{ "Channel x AAF", NULL, "Channel x EN" }` for channels 1..4
- Rebuilt module successfully:
  - `make -C /home/homeshan/seeed-voicecard-hintak`
- Installed rebuilt module for next boot:
  - overwrote `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
  - ran `sudo depmod -a`

Live reload attempt result:
- Temporarily stopped PipeWire/WirePlumber and cleared `/dev/snd` users
- `sudo modprobe -r snd_soc_seeed_voicecard snd_soc_ac108` still failed with:
  - `modprobe: FATAL: Module snd_soc_seeed_voicecard is in use.`
- Restored user audio services afterward
- Conclusion:
  - newly patched AC108 module is installed on disk but still not active in the running kernel
  - another reboot is required before retesting capture/DAPM

Next steps after the next reboot:
1. Verify the module on disk is the newly rebuilt one:
   - `modinfo snd_soc_ac108 | sed -n '1,20p'`
2. Retest capture:
   - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_second_patch.wav`
3. Recheck WAV contents:
   - `python3 - <<'PY'`
   - `import wave, numpy as np`
   - `w=wave.open('/tmp/respeaker_after_second_patch.wav','rb')`
   - `d=np.frombuffer(w.readframes(w.getnframes()), dtype=np.int32)`
   - `print('nonzero', int(np.count_nonzero(d)), 'peak', int(np.max(np.abs(d))) if d.size else 0)`
   - `PY`
4. Recheck live DAPM during an active capture:
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC1`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/Channel\ 1\ EN`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/Channel\ 1\ AAF`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/MIC1BIAS`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC\ EN`
5. If capture becomes non-zero, retest wake-word detection:
   - `source /home/homeshan/openwakeword-venv/bin/activate`
   - `timeout 8s python /home/homeshan/wakeword_listen.py --threshold 0.5`

Post-reboot verification after patched AC108 install on 2026-03-14:
- Kernel is still `6.12.62+rpt-rpi-v8`.
- `arecord -l` still shows:
  `card 2: seeed4micvoicec [seeed-4mic-voicecard], device 0: bcm2835-i2s-ac10x-codec0 ac10x-codec0-0`
- Installed helper patch is active:
  `grep -n "ADC1 PGA gain" /usr/bin/seeed-voicecard`
  shows the restore path sets `ADC1 PGA gain` to `20`.
- Live mixer state after reboot is also correct:
  - `ADC1..4 PGA gain = 20`
  - `CH1..4 digital volume = 222`
- Fresh raw capture still records only zeros:
  `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav`
  completes, but sample analysis reports:
  `frames 192000 channels 4 nonzero 0 peak 0`
- During an active 8-second capture, DAPM remains off for the analog path:
  - `Capture: Off ... stream Capture inactive`
  - `ADC1: Off`
  - `MIC1BIAS: Off`
  - `ADC EN: Off`
  - `Channel 1 AAF: Off`
- Card-level DAPM bias is still:
  `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/dapm/bias_level`
  -> `Standby`
- `modinfo snd_soc_ac108` confirms the loaded module is the patched file from:
  `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Local patched source is present as intended:
  - `SND_SOC_DAPM_AIF_IN("Channel 1 AAF", NULL, ...)`
  - `SND_SOC_DAPM_ADC("ADC1", NULL, ...)`
  so the `"Capture"` stream-name gating was removed in source and in the rebuilt module.
- Recent `dmesg` is clean apart from normal module-load messages; importantly, no fresh `bcm2835-i2s ... I2S SYNC error!` appeared.

Updated interpretation:
- The transport-layer failure is still fixed.
- The patched AC108 module is loading, and the gain/state restore patch is active.
- Despite that, the codec/card DAPM graph still never leaves standby for the analog capture widgets, so PCM capture continues to deliver zeros.
- This means the remaining blocker has narrowed further: it is now specifically an ASoC/DAPM routing or power-management issue, not card enumeration, clock mastership, or mixer persistence.

Suggested next steps:
1. Inspect the AC108 driver for missing or broken DAPM routes/supplies that should connect `MICxBIAS`/`ADC EN`/`DSM EN` to the active capture path on this kernel.
2. Compare the Seeed AC108 widget/route definitions against a known-working older kernel tree to identify any assumptions that no longer hold in `6.12.62+rpt-rpi-v8`.
3. Check whether the machine driver (`snd_soc_seeed_voicecard`) now requires explicit DAI links, stream widgets, or route names that differ from what this out-of-tree AC108 driver exports.
4. As a focused next probe, dump the full DAPM route graph under `/sys/kernel/debug/asoc/seeed-4mic-voicecard/` and inspect whether `Capture` is actually connected to the codec widgets the driver defines.

Deeper DAPM/driver audit continuation on 2026-03-14:
- The AC108 codec route table does define the internal analog chain:
  `ADC1 <- Channel 1 AAF <- MIC1BIAS <- ADC1 CLK <- DSM EN <- ADC EN`
  and equivalent routes for channels 2-4.
- Live debugfs confirms those internal widget links exist, but still shows no active path from the codec DAI stream widget into the ADC chain during recording.
- Important structural finding from source:
  - AC108 originally defined:
    `SND_SOC_DAPM_ADC("ADC1", NULL, ...)`
    `SND_SOC_DAPM_ADC("ADC2", NULL, ...)`
    `SND_SOC_DAPM_ADC("ADC3", NULL, ...)`
    `SND_SOC_DAPM_ADC("ADC4", NULL, ...)`
  - In contrast, the working `wm8960` driver in the same tree binds ADC widgets directly to `"Capture"`:
    `SND_SOC_DAPM_ADC("Left ADC", "Capture", ...)`
- Working hypothesis:
  - The AC108 ADC widgets were never associated with the `Capture` stream, so DAPM never marks the capture stream active through the ADC chain on this kernel.
  - This explains why debugfs showed:
    `Capture: stream Capture inactive`
    even while ALSA PCM capture was running.

Change made after this audit:
- Patched local source `/home/homeshan/seeed-voicecard-hintak/ac108.c` again:
  - changed
    `SND_SOC_DAPM_ADC("ADC1", NULL, ...)`
    through
    `SND_SOC_DAPM_ADC("ADC4", NULL, ...)`
  - to
    `SND_SOC_DAPM_ADC("ADC1", "Capture", ...)`
    through
    `SND_SOC_DAPM_ADC("ADC4", "Capture", ...)`
- Rebuilt module successfully:
  `/home/homeshan/seeed-voicecard-hintak/snd-soc-ac108.ko`
- Installed rebuilt module for next load:
  `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Ran:
  `sudo depmod -a`

Runtime limitation after second patch:
- User-session `pipewire`/`wireplumber` services were stopped and ALSA device users were cleared.
- Even with no userspace handles open, the live kernel still reports:
  - `modprobe: FATAL: Module snd_soc_seeed_voicecard is in use.`
  - `modprobe: FATAL: Module snd_soc_ac108 is in use.`
- `/sys/module/.../refcnt` shows:
  - `snd_soc_seeed_voicecard = 1`
  - `snd_soc_ac108 = 1`
- Therefore the newly rebuilt module is installed on disk but could not be hot-loaded into the running kernel.

Next required step:
1. Reboot so the newly installed AC108 module with `"Capture"`-bound ADC widgets actually loads.
2. Immediately after reboot, retest:
   - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_capture_bind.wav`
   - sample analysis:
     `python3 - <<'PY'`
     `import wave, struct`
     `w=wave.open('/tmp/respeaker_after_capture_bind.wav','rb')`
     `d=struct.unpack('<{}i'.format((len(b:=w.readframes(w.getnframes())))//4), b) if w.getnframes() else ()`
     `print('nonzero', sum(1 for x in d if x), 'peak', max((abs(x) for x in d), default=0))`
     `PY`
3. Check live DAPM during active capture:
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/Capture`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC1`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/MIC1BIAS`
   - `cat /sys/kernel/debug/asoc/seeed-4mic-voicecard/ac10x-codec.1-003b/dapm/ADC EN`
4. If `nonzero > 0`, retest `wakeword_listen.py`.
     `python /home/homeshan/wakeword_listen.py --threshold 0.5 --print-scores`
   - say `hey mycroft` and watch for score movement / LED rainbow trigger
7. If capture is still zero after reboot with the patched AC108 module:
   - remaining likely causes are hardware seating/power/board issue or a deeper AC108 driver incompatibility with kernel `6.12.62+rpt-rpi-v8`

Continuation later on 2026-03-14:
- Read back the saved state and resumed from the post-reboot AC108 test plan.
- Current ALSA capture device is now card 2:
  - `arecord -l` shows `card 2: seeed4micvoicec`
- `seeed-voicecard.service` is active and the patched helper is still installed:
  - `grep -n 'ADC1 PGA gain' /usr/bin/seeed-voicecard` still matches the patched script
- Raw capture behavior changed:
  - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav` now exits successfully
  - but sample inspection still shows silence: `nonzero 0`, `peak 0`
- Recent `dmesg` no longer showed fresh `I2S SYNC error!` lines during this run.
- Live DAPM state during active capture still showed the analog path off:
  - `Capture: stream Capture active`
  - `ADC1: Off`
  - `MIC1BIAS: Off`
  - `ADC EN: Off`
- Root-only regmap inspection during active capture showed the critical bits driven high:
  - `0x61 = 0x1f`
  - `0xa0 = 0x07`
  - `0xa7 = 0x07`
  - `0xae = 0x07`
  - `0xb5 = 0x07`
  - `0xba = 0x20`
  - `0xbb = 0x0f`
- Interpretation:
  - the stream is open and no longer failing at the I2S transport layer
  - but the AC108 analog capture path is still effectively powered down, consistent with an active-low polarity/gating issue on this kernel

Code changes made after that diagnosis:
- Patched `/home/homeshan/seeed-voicecard-hintak/ac108.c`
  - added `ac108_force_capture_path_on(ac10x)` to clear the active-low ADC/DSM/clock-gating bits
  - call it from `ac108_hw_params()`
  - updated `ac108_set_bias_level()` so `SND_SOC_BIAS_ON` forces the capture path on and `SND_SOC_BIAS_OFF` restores the powered-down state
- Rebuilt successfully:
  - `/home/homeshan/seeed-voicecard-hintak/snd-soc-ac108.ko`
- Installed rebuilt module for the next load:
  - `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Ran `depmod -a`

Current limitation:
- Could not live-reload the running driver stack.
- Even after stopping user `pipewire` / `wireplumber` and confirming no `/dev/snd/*` users remained, `sudo modprobe -r snd_soc_seeed_voicecard snd_soc_ac108` still returned `Module snd_soc_seeed_voicecard is in use`.
- Therefore the new AC108 patch is installed on disk but not yet active in the running kernel.

Next step for the next session:
1. Reboot so the newly installed `snd_soc_ac108.ko.xz` is actually loaded.
2. Immediately retest:
   - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_force_path.wav`
3. Re-check whether the WAV is non-zero:
   - `python3 - <<'PY'`
   - `import wave, struct`
   - `w = wave.open('/tmp/respeaker_after_force_path.wav', 'rb')`
   - `frames = w.readframes(w.getnframes())`
   - `data = struct.unpack('<{}i'.format(len(frames)//4), frames)`
   - `print('nonzero', sum(1 for x in data if x), 'peak', max((abs(x) for x in data), default=0))`
   - `PY`
4. If capture becomes non-zero, retest:
   - `source /home/homeshan/openwakeword-venv/bin/activate`
   - `python /home/homeshan/wakeword_listen.py --threshold 0.5 --print-scores`

Continuation later on 2026-03-14 after reading the saved note again:
- Confirmed the previously installed AC108 patch was active, but it did not fix silent capture.
- Current verified runtime state before the latest code change:
  - `uname -r` is still `6.12.62+rpt-rpi-v8`
  - `arecord -l` still shows `card 2: seeed4micvoicec`
  - `grep -n 'ADC1 PGA gain' /usr/bin/seeed-voicecard` still shows the patched helper restoring gain `20`
  - `amixer -c seeed4micvoicec contents` still shows:
    - `ADC1..4 PGA gain = 20`
    - `CH1..4 digital volume = 222`
  - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav` exits successfully
  - sample analysis still reports `nonzero 0`, `peak 0`
- Live DAPM during active capture still shows the analog path not powering up:
  - `Capture: stream Capture active`
  - `ADC1: Off`
  - `MIC1BIAS: Off`
  - `ADC EN: Off`
  - codec `bias_level` remains `Standby`
- Important code-path conclusion:
  - the earlier `ac108_force_capture_path_on()` patch was already active in `ac108_hw_params()`
  - however `ac108_configure_power()` only ran in `ac108_set_fmt()`, so the analog reference/power setup may not be refreshed when the codec stays in standby across stream startup on this kernel

Latest code change made after this diagnosis:
- Patched `/home/homeshan/seeed-voicecard-hintak/ac108.c`
  - updated `ac108_force_capture_path_on()` to call `ac108_configure_power(ac10x)` before clearing the active-low ADC/DSM/clock-gating bits
  - rationale: refresh analog LDO/VREF/VREFP on every capture startup instead of relying on an earlier `set_fmt()` call
- Rebuilt successfully:
  - `/home/homeshan/seeed-voicecard-hintak/snd-soc-ac108.ko`
- Installed successfully for the next boot:
  - `/lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz`
- Verified the installed module matches the rebuilt one:
  - `sha256 68c0cebd7be79a534d43e800c708e37a0ab56d5219c9cf0a32886f07f9b28a89`
- Ran `sudo depmod -a`

Current limitation:
- Could not hot-reload the running AC108/seeed driver stack in this session, so the new power-refresh patch is not active until reboot.
- The AC108 sysfs debug node exists at `/sys/bus/i2c/devices/1-003b/ac108_debug/ac108`, but it is root-owned and was not writable from the current shell context for live register forcing.

Next required step:
1. Reboot so the newly installed module loads.
2. Immediately retest capture:
   - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_after_power_refresh.wav`
3. Measure whether the sample stream is still zero:
   - `python3 - <<'PY'`
   - `import wave, struct`
   - `w = wave.open('/tmp/respeaker_after_power_refresh.wav', 'rb')`
   - `frames = w.readframes(w.getnframes())`
   - `data = struct.unpack('<{}i'.format(len(frames)//4), frames)`
   - `print('nonzero', sum(1 for x in data if x), 'peak', max((abs(x) for x in data), default=0))`
   - `PY`
4. If `nonzero > 0`, retest:
   - `source /home/homeshan/openwakeword-venv/bin/activate`
   - `python /home/homeshan/wakeword_listen.py --threshold 0.5 --print-scores`
5. If capture is still all-zero after this reboot:
   - next debugging target should be direct root-level AC108 register inspection/writes during active capture, or a fallback to an older known-working kernel branch for the ReSpeaker driver stack

Continuation later on 2026-03-14 after testing the rebooted power-refresh patch:
- Confirmed the newly installed AC108 module is active on the running kernel:
  - `uname -r` is still `6.12.62+rpt-rpi-v8`
  - `modinfo /lib/modules/6.12.62+rpt-rpi-v8/updates/dkms/snd-soc-ac108.ko.xz` shows `srcversion: 448200AFC615DD425E68073`
- ReSpeaker card state is still stable:
  - `arecord -l` still shows `card 2: seeed4micvoicec`
  - `/usr/bin/seeed-voicecard` still contains the patched `ADC1 PGA gain` restore line
- Retest result:
  - `arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_post_reboot_patch.wav` succeeds
  - WAV analysis still reports `nonzero 0`, `peak 0`
- Kernel transport symptoms remain fixed:
  - no new `bcm2835-i2s ... I2S SYNC error!` appeared during this round
  - `I2S_CTRL` / PLL state during active capture looks live:
    - `0x10 = 0x4b`
    - `0x20 = 0x89`
    - `0x21 = 0x93`
    - `0x22 = 0x93`
    - `0x30 = 0x35`
  - `/proc/asound/card2/pcm0c/sub0/status` shows `state: RUNNING` and advancing `hw_ptr`

Important register findings during active capture:
- Root-level regmap inspection works with:
  - `sudo cat /sys/kernel/debug/regmap/1-003b/registers`
- During active capture the key AC108 power/analog registers read:
  - `0x06 = 0x01`
  - `0x07 = 0x99`
  - `0x09 = 0x09`
  - `0x61 = 0x00`
  - `0xa0 = 0x00`
  - `0xa7 = 0x00`
  - `0xae = 0x00`
  - `0xb5 = 0x00`
  - `0xba = 0x00`
  - `0xbb = 0x00`
- Interpretation:
  - the patched `ac108_force_capture_path_on()` is now genuinely reaching the hardware
  - analog LDO/VREF/VREFP, ADC digital enable, DSM path, and ADC clock-gating registers are all already in the "enabled" state while capture is running
  - this means the failure is no longer explained by the earlier "standby left the analog path unpowered" theory

Important DAPM/debug conclusion:
- DAPM debugfs still reports widgets like `ADC1 CLK`, `DSM EN`, `MIC1BIAS`, and `ADC1` as `Off`, and card `dapm/bias_level` still shows `Standby`
- However those widget states no longer match the live hardware register values above
- Interpretation:
  - on this kernel, the DAPM debug view is not trustworthy as the primary explanation for the silent stream
  - the codec registers can be programmed into an enabled state while the ASoC card bias/debug state still appears idle

Hypothesis tested and ruled out:
- Tried live root-level register overrides via `/sys/bus/i2c/devices/1-003b/ac108_debug/ac108`
- Forced temporary values during capture, including:
  - `ANA_ADC[1-4]_CTRL1 = 0x01`
  - `HPF_EN = 0x00`
- Result:
  - recorded PCM remained all zeros
  - therefore the simple "MICBIAS polarity only" hypothesis is not sufficient

Narrowed current interpretation:
- The remaining problem is deeper than the original transport, overlay, or basic analog-power gating issues.
- Current evidence says:
  - bcm2835 I2S transport is working
  - AC108 PLL/I2S/module clocks are running
  - key AC108 power/enable registers are set
  - yet the codec still delivers zero-valued sample data
- Most likely next targets are:
  - AC108 digital routing/calibration behavior on this kernel
  - a silent incompatibility in the legacy `snd_soc_codec` driver model against current ASoC expectations
  - or a hardware-level analog/input issue that does not show up through simple register enable checks

Recommended next steps for the next session:
1. Read a wider AC108 register window during active capture and compare it against the vendor driver defaults, especially:
   - `0x70-0x79` digital volume/mixer source
   - `0x90-0x93` PGA control
   - `0x96-0x9f` mic offset calibration status
   - `0xa2/0xa9/0xb0/0xb7` ADC disable-related bits
2. Inspect the machine-driver callback path around `seeed_voice_card_register_set_clock()` to confirm current-kernel ASoC still invokes the delayed clock-start logic exactly as this legacy driver expects.
3. If software debugging keeps stalling, test on an older Raspberry Pi kernel branch known to be closer to the original Seeed driver target, because transport is fixed but the remaining zero-sample behavior now looks driver-model-specific.
