# Video recording and encoding

Use the `fast` encoder speed preset for every video encode or re-encode,
including previews, intermediate clips and final exports at any resolution.
With FFmpeg and `libx264`, pass `-preset fast` as an output option.

## Capture and archive paths

Use `K:\Archive\` for bulk storage. Before rendering, configure working, temporary and output paths using [the project layout](project-history.md#archive-layout) and `K:\Archive\ARCHIVE_SPEC.md`. Write all generated media directly to their type folders on K:, including recordings, previews, intermediates and finals. Reserve live folders for ongoing jobs only. Use the same job path across categories for temporary renders, frames and audio.

| Output | Example job folder |
| --- | --- |
| Matroska preview or final | `K:\Archive\Video\MKV\Downforce\tmp\<job>\` |
| MP4 clip | `K:\Archive\Video\MP4\Downforce\tmp\<job>\` |
| PNG sequence | `K:\Archive\Images\PNG\Downforce\tmp\<job>\` |
| Intermediate WAV | `K:\Archive\Audio\WAV\Downforce\tmp\<job>\` |

For archive intake, convert PPM frames to WebP at quality **95** under `Images\WEBP` with the same job path. Preserve basenames. Prevent overwrites and verify archived files before removing sources. Avoid staging large files on another drive. If K: is unavailable, pause affected writes and report the blocker. Continue independent work without redirecting output.

## Neural race footage

Include cockpit views alongside exterior shots in every cinematic neural
race and highlight. Keep the instruments and mirrors in view. Show the
driver, model ID, generation and live neural telemetry throughout the film,
including after camera changes.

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

## Native replay

From the source repository, use the recording script to preview a job without writing any files. Specify one restored generation with `-GenerationDirectory` or use its original inventory path as shown here.

```powershell
$gen = 'Downforce\output\Adelaide 1989\Neural grid\Native five-lap training\Series\Gen382'
.\scripts\Record-DownforceReplay.ps1 -ArchivedGeneration $gen -Job 'Adelaide G382 review' -Mode Preview -Plan
```

Omit `-Plan` to run the job. Choose a fresh job name each time. Modes are `Verify`, `Proof`, `Preview` and `Film`. For the last two, provide `-FFmpeg` and `-FFprobe` if they are outside PATH. The script selects the published recorder if it supports `--archive-job`, otherwise it checks the isolated `build\archive-tools` recorder. Pass `-ReplayExecutable` to select a compatible build explicitly.

The recorder places JSON reports, PNG images, raw S32 audio, MKV video, text and logs in separate folders with the same `Downforce\tmp\<job>` suffix. It configures the working and temporary directory under `Data\TMP`. Video frames stream directly to FFmpeg. The native `--out` option remains available for isolated verification without media.
