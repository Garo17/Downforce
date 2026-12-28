# Video recording and encoding

Use the `fast` encoder speed preset for every video encode or re-encode,
including previews, intermediate clips and final exports at any resolution.
With FFmpeg and `libx264`, pass `-preset fast` as an output option. When using
`imageio_ffmpeg.write_frames` with `libx264`, include
`output_params=["-preset", "fast"]` alongside any other output parameters.

## Recording format at 1440p and above

Use these settings for every recording with a frame height of 1440 pixels or more.

| Setting | Value |
| --- | --- |
| Container | Matroska (`.mkv`) |
| Track time bases | `1/1000` for both video and audio |
| 1440p frame size | 2560 × 1440, progressive, square pixels (1:1) |
| Frame rate | Constant 60 fps (`60/1`) |
| Video codec | H.264 (`libx264`), High 4:4:4 Predictive, level 5.1 |
| Encoder quality | CRF 15 |
| Encoder speed preset | `fast` |
| Maximum keyframe interval | 60 frames (`keyint=60`) |
| Pixel format and range | 8-bit `yuvj444p`, full range (`pc`) |
| Color | BT.709 primaries, transfer characteristics, and matrix coefficients |
| Audio codec | FLAC, stereo, 48,000 Hz, no profile |
| Audio samples | 24-bit, `s32` sample format, 4096 samples per block |

Keep higher resolutions at their native size. Increase the H.264 level only
when the frame size or 60 fps throughput requires it. For example, 3840 × 2160
at 60 fps uses level 5.2. [H.264 Annex A level limits](https://hlevkin.com/hlevkin/Standards/H.264-201602-LatestStandards.pdf#page=319)

At 1440 pixels tall, fit other aspect ratios onto the 2560 × 1440 frame with
black bars as needed. Silent footage carries a silent stereo FLAC track.

Some existing scripts set their own speed preset or use the encoder default.
Check their encoder settings and set the speed preset to `fast` before running
an encode.

The marshal preview (`python tools/preview_marshals.py --movie`) uses this
recording format. The SIGMA renderer selects it when the requested frame height
reaches 1440 pixels.
Pass a prepared audio mix with `--audio` if the SIGMA film has sound.

```powershell
python tools/film_sigma.py --movie --width 2560 --out "output/SIGMA.mkv"
```

Convert an existing 1440p or higher video to the same format. The converter
uses `imageio-ffmpeg`, keeps the source file, and refuses to overwrite a file.
An existing 30 fps source repeats frames to reach 60 fps. Render new footage
at 60 fps to capture the extra motion samples.

```powershell
python tools/recording.py "old.mp4" "new.mkv"
```
