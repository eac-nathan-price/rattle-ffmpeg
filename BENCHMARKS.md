# Measuring the command-line tools

On Linux, build both programs and run the harness from the project root.
Use an idle machine. Keep the reference FFmpeg on PATH.

```sh
scripts/rattle.sh build
python3 benchmarks/run.py --runs 5 > results.json
```

The harness generates a three-second 1280×720 H.264 clip at 30 fps with
libx264, CRF 23. It measures three separate workloads.

| Workload | Timed operation |
| --- | --- |
| startup | Print the version and exit |
| probe | Read stream metadata and write JSON to a discarded output |
| decode | Decode 90 video frames into the null muxer, with one decoder thread |

Each implementation gets an untimed warm-up for each case. Order alternates
between rounds. JSON includes individual wall times, median milliseconds,
maximum peak resident memory in KiB, decode throughput, executable sizes,
CPU, kernel and reference version. Timing includes process creation. RSS is
reported by Linux wait4 and may include process creation overhead. The
reference can still use SIMD. Results describe warm files and a specific
machine, not encoding quality or general codec performance.

Use the manually dispatched workflow to collect a fresh report on a hosted
runner. Compare timings on the same machine. Before expanding the table to
encoding, define a fixed quality target, report output sizes and measure
quality with an independent decoder.

## Extended workloads

Run `python3 benchmarks/run.py --extended --runs 5` to add VP8 and VP9
decoding, H.264 decoding with 640×360 scaling, and MP4 to Matroska stream
copy. VP8 and VP9 inputs come from the same H.264 clip, encoded using
libvpx in realtime mode with one thread. Creation and validation are
outside the timed loop. The decoder comparisons require matching decoded
MD5 output before collecting timings. Timing the scale and remux cases
measures the entire command, including decoding or file I/O as applicable.

## QOI frame memory

Save the previous Rattle ffmpeg executable before rebuilding. Compare it
with the current build on the same Linux machine.

```sh
python3 benchmarks/qoi.py /path/to/previous/ffmpeg --after build/ffmpeg --runs 6
```

The test encodes two 1920×1080 RGB24 frames, a test pattern and seeded
noise. It alternates builds after a warm-up and reports wall time, peak
process RSS per run, medians and encoded size. It requires identical
encoded bytes and uses the system FFmpeg to check pixel recovery outside
the timed loop. RSS includes the input frame, process overhead and output.
