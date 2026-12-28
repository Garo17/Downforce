"""The 1440p+ recording preset and a converter for existing footage."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe


SIZE = (2560, 1440)
FPS = 60
SILENCE = ("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo")
FLAC = (
    "-c:a", "flac", "-ar", "48000", "-ac", "2", "-channel_layout", "stereo",
    "-sample_fmt", "s32", "-bits_per_raw_sample", "24", "-frame_size", "4096",
)
MATROSKA = ("-f", "matroska")


def uses_preset(size):
    return size[1] >= SIZE[1]


def _level(size):
    width, height = ((side + 15) // 16 for side in size)
    blocks = width * height
    # H.264 Annex A limits frame size, throughput and either picture dimension.
    for level, max_frame, max_rate in (
        ("5.1", 36864, 983040),
        ("5.2", 36864, 2073600),
        ("6.0", 139264, 4177920),
        ("6.1", 139264, 8355840),
        ("6.2", 139264, 16711680),
    ):
        if (
            blocks <= max_frame and blocks * FPS <= max_rate
            and max(width, height) ** 2 <= 8 * max_frame
        ):
            return level
    raise ValueError(f"{size[0]}x{size[1]} at {FPS} fps exceeds H.264 level 6.2")


def video_options(size, *filters):
    filters = list(filters)
    if size[1] == SIZE[1] and size != SIZE:
        # Fit a different aspect ratio onto the 1440p canvas without stretching.
        filters += [
            "scale=2560:1440:force_original_aspect_ratio=decrease:force_divisible_by=2"
            ":out_color_matrix=bt709:out_range=pc,format=yuvj444p",
            "pad=2560:1440:(ow-iw)/2:(oh-ih)/2",
        ]
        size = SIZE
    else:
        filters.append("scale=out_color_matrix=bt709:out_range=pc,format=yuvj444p")
    filters += [
        "setsar=1", f"fps={FPS}",
        "setparams=field_mode=prog:range=full:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
    ]
    return (
        "-vf", ",".join(filters), "-fps_mode:v", "cfr",
        "-c:v", "libx264", "-threads:v", "8", "-profile:v", "high444",
        "-level:v", _level(size), "-preset", "medium", "-crf", "15", "-g", str(FPS),
        "-pix_fmt", "yuvj444p", "-color_range", "pc", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-colorspace", "bt709",
    )


def encoder(*, overwrite=False):
    return [
        get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
        "-y" if overwrite else "-n", "-filter_threads", "2",
    ]


def raw_command(size, output, frames, *, flip=False, audio=None):
    audio_input = ("-i", str(audio)) if audio else SILENCE
    filters = ("vflip",) if flip else ()
    return [
        *encoder(overwrite=True),
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{size[0]}x{size[1]}",
        "-framerate", str(FPS), "-i", "pipe:0", *audio_input,
        "-map", "0:v:0", "-map", "1:a:0", *video_options(size, *filters),
        "-af", f"aresample=48000,apad,atrim=end_sample={frames * (48000 // FPS)}",
        *FLAC, *MATROSKA, str(output),
    ]


def _media_info(source):
    # imageio-ffmpeg bundles FFmpeg without ffprobe. Inspect the first
    # video and optional audio streams without decoding frames.
    result = subprocess.run(
        [get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(source),
         "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-t", "0", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    streams = result.stderr.split("Stream mapping:", 1)[0]
    size = re.search(r"Stream #0:[^\n]*Video:[^\n]*?\b(\d{2,})x(\d{2,})\b", streams)
    if size is None:
        raise ValueError(f"Could not determine the video dimensions of {source}")
    audio = bool(re.search(r"Stream #0:[^\n]*Audio:", streams))
    duration = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", streams)
    frames = None
    if duration:
        hours, minutes, seconds = map(float, duration.groups())
        frames = round((3600 * hours + 60 * minutes + seconds) * FPS)
    return tuple(map(int, size.groups())), audio, frames


def convert(source, output):
    size, has_audio, frames = _media_info(source)
    if not uses_preset(size):
        raise ValueError(f"{source} is below 1440p")
    if output.suffix.lower() != ".mkv":
        raise ValueError("The output must have an .mkv extension")
    command = [*encoder(), "-nostdin", "-i", str(source)]
    if not has_audio:
        command += SILENCE
    command += ["-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0"]
    if not has_audio:
        if frames is None:
            command.append("-shortest")
        else:
            command += ["-af", f"atrim=end_sample={frames * (48000 // FPS)}"]
    filters = video_options(size, "bwdif=mode=send_field:deint=interlaced")
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        temporary = Path(directory) / output.name
        subprocess.run([*command, *filters, *FLAC, *MATROSKA, str(temporary)], check=True)
        # Publish the completed file without clobbering an existing conversion.
        if os.name == "nt":
            temporary.rename(output)
        else:
            output.hardlink_to(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    output = args.output or args.source.with_suffix(".mkv")
    if output.exists():
        parser.error(f"Output already exists: {output}")
    try:
        convert(args.source, output)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
