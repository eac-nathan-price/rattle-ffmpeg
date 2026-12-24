# rattle-ffmpeg

`ffmpeg` and `ffprobe`, written from scratch in [Rattle](https://github.com/anthropics/rattle). It takes FFmpeg's command lines, and uses no library but Rattle's own. No code comes from FFmpeg.

```sh
build/ffmpeg -i talk.mkv -vf scale=1280:-2,fps=30 -c:v h264 -crf 23 -c:a aac talk.mp4
build/ffmpeg -ss 90 -t 10 -i talk.mp4 -c copy part.mkv
build/ffmpeg -i in.mp4 -filter_complex "[0:v]split[a][b];[b]hflip[c];[a][c]hstack" out.gif
build/ffprobe -show_streams -of json talk.mp4
```

## What it can do

|            | Reads                                                                                                                                  | Writes                                                 |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Video      | H.264 (Baseline, Main and High, with 8 bits), VP8, VP9 (with 8 bits), MJPEG, GIF, PNG, QOI, BMP, PNM, raw                              | H.264, VP8, MJPEG, GIF, PNG, QOI, BMP, PNM, raw        |
| Sound      | AAC-LC, MP3, MP2, MP1, Vorbis, Opus, FLAC, ADPCM, PCM, A-law, µ-law                                                                    | AAC-LC, MP3, MP2, Opus, FLAC, ADPCM, PCM, A-law, µ-law |
| Subtitles  | SubRip, WebVTT, ASS, MP4 text                                                                                                          | The same                                               |
| Chapters   | Matroska, MP4, MOV, FFmpeg's metadata files                                                                                            | The same                                               |
| Containers | MP4, MOV, Matroska, WebM, MPEG-TS, AVI, Ogg, FLAC, MP3, ADTS, WAV, AIFF, AU, GIF, IVF, Y4M, SRT, VTT, ASS, image files, `concat` lists | The same, but for `concat`                             |

Streams that it can't decode, such as AV1, can still be copied between containers. `build/ffmpeg -codecs`, `-formats` and `-filters` list everything.

It lacks 10-bit video, interlaced H.264, HEVC, AV1, a VP9 encoder, HE-AAC, a Vorbis encoder, subtitles that are pictures, devices, the network and hardware. It uses one thread. With one thread too, FFmpeg decodes H.264 and VP9 two to three times as fast, and encodes H.264 five times as fast, as it has code for each processor.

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

You need Bazel, whose version is in `.bazelversion`, and a checkout of Rattle with its compiler in `rattle/build/rattle`. Rattle's README says how to build that, which takes several hours.

```sh
export RATTLE_HOME=~/rattle
scripts/rattle.sh build    # proves both programs, and writes build/ffmpeg and build/ffprobe
scripts/rattle.sh prove    # proves only libavproved, for when you change it
scripts/rattle.sh test     # builds, and compares with the FFmpeg on your PATH
```

On 4 cores the first build takes about 8 minutes for Rattle's own library, and 4 for this.

From the root of this repository, `pnpm nx run rattle-ffmpeg:rattle-build` does the same, and so do `rattle-prove` and `rattle-test`. CI has no Rattle, so it runs none of them.

## What is proved

`build` fails unless Rattle proves the following. It assumes that what [Rattle's threat model](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md) lists as trusted is right.

- **Both programs are memory safe.** They have no undefined behavior for any input, so not even a file that was made to do harm gets them to read or write outside their own memory. No crate is left out, and no axiom is added. They can still stop: when a number or an index goes out of range because of a bug, or when memory runs out.
- **`libavproved` is correct.** Its functions do what their contracts say, always end and never panic. They escape H.264 units, take the escapes out again, compute Adler-32, and turn signed numbers into H.264's codes and back.

That the codecs, containers and filters give the right results is tested, and not proved.

This was last checked with Rattle at commit `3237c1496`, whose compiler had the SHA-256 `f33002fb…47e0`, and all 512 tests passed on the programs that it built.

## Testing

`tests/compare.py` runs the same commands with this and with the `ffmpeg` and `ffprobe` on your `PATH`, on files that the latter make. It was written against version 6.1.1. Decoders, filters, copies and lossless codecs must give the same bytes and times. Lossy encoders are compared by how close they come to the input. Names choose cases, and may end in `*`:

```sh
scripts/rattle.sh test 'h264*' 'srt*'
```

Known differences from FFmpeg:

- `testsrc2`, `mandelbrot`, `gradients` and `life` draw their own pictures.
- Scaled pictures differ a little, as they do between FFmpeg's own versions for different processors.
- Errors exit with 1, not with FFmpeg's several codes.
- `-ss` before a TS file can start at another packet.
- Opus voices are brought up to 48 kHz as in libopus, whose decoder the tests ask for. FFmpeg's own decoder does it in another way. Lost packets are silent.

## Credits

The tables that the standards define were checked against openh264 and libvpx (BSD), oxideav-aac, chelys-mp3 and oxideav-mp3 (MIT), filmcraft-aac and filmcraft-mpa (MIT or Apache 2.0), and puremp3 (MIT or CC0). The VP8 encoder's transform rounds as libvpx does. Opus was written by reading libopus, and VP9 by reading libvpx, and both have their tables. Their licenses (BSD) are `libavcodec/COPYING.opus` and `libavcodec/COPYING.vpx`. None of them is needed to build or run this.
