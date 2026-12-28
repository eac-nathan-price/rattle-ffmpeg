# CLI compatibility

The [format table](README.md#what-it-can-do) lists the supported subset.
The programs do not implement the FFmpeg library ABI. Scripts should use
explicit paths to the experimental tools and check exit codes.
FFmpeg 6.1.1 on Ubuntu 24.04 is the comparison baseline. Newer versions
may produce different metadata, frames or defaults.

| Test group | What is compared |
| --- | --- |
| SAME and video decoder cases | Per-frame checksums, selected headers, timestamps and sizes |
| FILE | Exact file bytes |
| BACK | Decode the output with both implementations. For lossless cases also compare to the input |
| NEAR | Per-case PSNR thresholds and length checks |
| PROBE | Output text for selected streams, packets, frames, chapters and output formats. Trailing CSV commas are normalized |
| COPY | Reference ffprobe reads both outputs and compares packet hashes, order, timestamps, sizes and chapters |
| QOI interoperability | Source RGB and RGBA bytes across six writer/reader combinations, exact literal files, compressed opcode bytes and JSON metadata |
| MP4 | Extended and final box traversal plus packet ordering and timing with B-frames and delayed audio |
| PNG | Independent generation of all five row filters for RGB and RGBA with a split IDAT stream |
| FLAC | Exact mono and stereo PCM recovery at 1, 4095, 4096, 4097 and 9217 samples with both writers and readers |
| Primitives | 1,056 width, offset and value combinations and 4,096 consecutive operations in each bit order, seeks and short reads, wide timestamps, fallback selection, audio correction, padded image planes, compressed QOI composition and all 16,384 LUMA payloads |
| Output handling | Filename aliases, literal percent signs and explicit WebM selection |

Use `scripts/rattle.sh test --strict` for the full check. With named cases
such as `scripts/rattle.sh test 'probe-*'`, primitive checks, output handling and
interoperability still run. The differential runner rejects zero successful
cases. Strict mode also rejects any skipped reference case. Start a fresh
work directory with `--work DIR` when changing the reference build.

## Limiting packet inspection

```sh
build/ffprobe -v error -read_intervals '%+#5' -select_streams v:0 \
  -show_entries packet=stream_index,pts -of json clip.mp4
```

The limit counts selected packets across streams, before decoding. Time-based
and multi-interval requests are rejected. The count does not bound the bytes
needed to open a container, buffer stdin or find a selected packet.

## Known differences


- `testsrc2`, `mandelbrot`, `gradients` and `life` draw their own pictures.
- Scaled pictures differ a little, as they do between FFmpeg's own versions for different processors.
- Errors exit with 1, not with FFmpeg's several codes.
- `-ss` before a TS file can start at another packet.
- Opus voices are brought up to 48 kHz as in libopus, whose decoder the tests ask for. FFmpeg's own decoder does it in another way. Lost packets are silent.
