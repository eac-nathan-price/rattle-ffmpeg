# rattle-ffmpeg

Independent implementations of the `ffmpeg` and `ffprobe` command-line tools in [Rattle](https://github.com/anthropics/rattle). They run without FFmpeg libraries or subprocesses. This research project explores how much of a multimedia pipeline can be checked by machine.

**Experimental.** Rattle is an unaudited research preview. A successful verified build establishes memory safety under [specific assumptions](VERIFICATION.md). Codec conformance and resource limits are separate concerns. Keep the tools separate from your system FFmpeg.

[Compatibility](COMPATIBILITY.md) · [Proof coverage](VERIFICATION.md) · [Benchmarks](BENCHMARKS.md) · [Contributing](CONTRIBUTING.md)

## Try it

Use a successful push run under **Actions → Verify and compare**. Download and unzip the Linux artifact, then extract the tarball in an empty directory. Run `sha256sum -c SHA256SUMS` there. To reproduce the checks locally, follow [Building](#building).

With a local recording named `talk.mkv`, try the following commands.

```sh
build/ffmpeg -i talk.mkv -vf scale=1280:-2,fps=30 -c:v h264 -crf 23 -c:a aac talk.mp4
build/ffmpeg -ss 90 -t 10 -i talk.mp4 -c copy part.mkv
build/ffmpeg -i talk.mp4 -filter_complex "[0:v]split[a][b];[b]hflip[c];[a][c]hstack" out.gif
build/ffprobe -show_streams -of json talk.mp4
```

## QOI round trips

The default compressed writer and reader now have a machine-checked
round trip for the pixel vector. The proof covers all six QOI opcodes,
including runs and cache collisions. RGB24 uses opaque alpha internally.
Use `-compression_level 0` to request a separately verified literal file
with one opcode per pixel. The compressed encoder reads strided rows
directly. Its checked layout contract covers channel conversion, row
bounds and pixel count. Parsing external headers and performing file I/O
remain separate concerns.

```sh
build/ffmpeg -i input.png -pix_fmt rgba -compression_level 0 output.qoi
build/ffmpeg -i output.qoi restored.png
```

See the [proof boundaries](VERIFICATION.md) for what is checked in the
bitstream, MP4, timestamp and stream-copy paths.

## What it can do

|            | Reads                                                                                                                                  | Writes                                                 |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Video      | H.264 (Baseline, Main and High, with 8 bits), VP8, VP9 (with 8 bits), MJPEG, GIF, PNG, QOI, BMP, PNM, raw                              | H.264, VP8, MJPEG, GIF, PNG, QOI, BMP, PNM, raw        |
| Sound      | AAC-LC, MP3, MP2, MP1, Vorbis, Opus, FLAC, ADPCM, PCM, A-law, µ-law                                                                    | AAC-LC, MP3, MP2, Opus, FLAC, ADPCM, PCM, A-law, µ-law |
| Subtitles  | SubRip, WebVTT, ASS, MP4 text                                                                                                          | The same                                               |
| Chapters   | Matroska, MP4, MOV, FFmpeg's metadata files                                                                                            | The same                                               |
| Containers | MP4, MOV, Matroska, WebM, MPEG-TS, AVI, Ogg, FLAC, MP3, ADTS, WAV, AIFF, AU, GIF, IVF, Y4M, SRT, VTT, ASS, image files, `concat` lists | The same, but for `concat`                             |

Streams that it can't decode, such as AV1, can still be copied between containers. `build/ffmpeg -codecs`, `-formats` and `-filters` list everything.

It lacks 10-bit video, interlaced H.264, HEVC, AV1, a VP9 encoder, HE-AAC, a Vorbis encoder, subtitles that are pictures, devices, the network and hardware. It uses one thread.

## Folders

They are named as in FFmpeg. Each library is a crate.

| Folder          | What it has                                                            |
| --------------- | ---------------------------------------------------------------------- |
| `libavutil`     | Errors, fractions, frames, bits, checksums, expressions                |
| `libavcodec`    | Codecs                                                                 |
| `libavformat`   | Containers                                                             |
| `libavfilter`   | Filters, and the graphs that connect them                              |
| `libswscale`    | Scaling and pixel formats                                              |
| `libswresample` | Sample rates and channels                                              |
| `libavproved`   | Small functions that the others use, with proofs that they are correct |
| `fftools`       | The two programs                                                       |

## Building

Use Linux x86-64 with AVX2, GCC, curl, Git, Python 3 and GNU tools. Allow at least 16 GiB of memory for a cold build, preferably more. Tests also require stock FFmpeg and ffprobe on PATH.

The installer checks the Bazel binary, community toolchain archive and compiler against pinned SHA-256 values. It prints an export command. These paths assume you used the directory below.

```sh
scripts/install-tools.sh "$HOME/tools"
export BAZEL="$HOME/tools/bazel"
export RATTLE_HOME="$HOME/tools/rattle-0.2.0-linux-x86_64"
export BAZEL_FLAGS=--jobs=2
scripts/rattle.sh build
build/ffmpeg -version
build/ffprobe -version
```

The [community distribution](https://github.com/rattle-tools/rattle-toolchain/releases/tag/v0.2.0) packages upstream `3237c1496bb7566637d2bacf51c67d8c984d4e56`. To bootstrap independently, follow [upstream's instructions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source) and set `RATTLE_HOME` to that checkout. Use Bazel 9.3.1.

## What is proved

Both programs build with proof checking enabled. [VERIFICATION.md](VERIFICATION.md) separates program-wide guarantees from the stronger contracts for selected functions. Run `scripts/rattle.sh prove` for the smaller contract library check.

## Testing

```sh
python3 -m unittest discover -s tests
scripts/rattle.sh primitives
scripts/rattle.sh test --strict
scripts/rattle.sh test 'h264*' 'srt*'
```

The [comparison suite](tests/compare.py) generates fixtures and compares both tools against FFmpeg 6.1.1. See [compatibility](COMPATIBILITY.md) for tolerances and differences. CI verifies both binaries, runs the tests and retains reports. Successful pushes also package binaries, tool versions, checksums and notices.

## License

Original code is licensed under [Apache-2.0](LICENSE). See [third-party credits and notices](THIRD_PARTY.md). This project is independent of FFmpeg and Anthropic.
