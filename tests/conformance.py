"""Small generated conformance vectors. No downloaded media or encoder fixtures."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave
import zlib

from interop import run


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(filter_id, channels):
    # PNG specification, section 9. Feed each scanline through the selected
    # predictor independently, including a nonzero last column and alpha.
    w, h = 17, 13
    stride = w * channels
    raw = bytes((37*i + i*i//5) % 256 for i in range(h * stride))
    scan = bytearray()
    for y in range(h):
        scan.append(filter_id)
        for x in range(stride):
            i = y * stride + x
            a = raw[i-channels] if x >= channels else 0
            b = raw[i-stride] if y else 0
            c = raw[i-stride-channels] if y and x >= channels else 0
            p = a + b - c
            paeth = min((a, b, c), key=lambda sample: abs(p - sample))
            predictor = (0, a, b, (a+b)//2, paeth)[filter_id]
            scan.append((raw[i] - predictor) % 256)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2 if channels == 3 else 6, 0, 0, 0)
    compressed = zlib.compress(scan)
    # Split inside the zlib header so a reader must join the IDAT stream.
    encoded = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed[:1])
               + chunk(b"IDAT", compressed[1:]) + chunk(b"IEND", b""))
    return encoded, raw


def movie(root, tmp):
    # Delayed audio, reordered video frames, distinct clocks and EOF times.
    run("ffmpeg", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=30000/1001:duration=1.2",
        "-itsoffset", "0.2", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=0.7",
        "-c:v", "libx264", "-bf", "2", "-c:a", "aac", "source.mp4", cwd=tmp)
    data = Path(tmp, "source.mp4").read_bytes()
    at = 0
    while data[at+4:at+8] != b"moov":
        size = int.from_bytes(data[at:at+4], "big")
        if size < 8:
            raise ValueError("expected ordinary top-level boxes")
        at += size
    # Keep the mdat offsets intact. Visit an extended free box followed by
    # a final moov extending to EOF.
    # Force a refill beyond the 64 KiB window and a later seek back to mdat.
    padding = bytes(65539)
    free = struct.pack(">I4sQ", 1, b"free", 16 + len(padding)) + padding
    Path(tmp, "extended.mp4").write_bytes(data[:at] + free + bytes(4) + data[at+4:])
    fields = "packet=stream_index,pts,dts,duration,size"
    def packets(path):
        return run(root / "ffprobe", "-show_entries", fields, "-of", "csv", path, cwd=tmp)
    baseline = packets("source.mp4")
    if not baseline or packets("extended.mp4") != baseline:
        raise ValueError("extended and EOF boxes changed the packet table")
    memory = subprocess.run(
        [root / "ffprobe", "-v", "error", "-show_entries", fields, "-of", "csv", "pipe:0"],
        input=Path(tmp, "extended.mp4").read_bytes(), cwd=tmp,
        stdout=subprocess.PIPE, check=True, timeout=30)
    if memory.stdout != baseline:
        raise ValueError("memory-backed packet table differs from the file")
    results = []
    for tool, name in (("ffmpeg", "ref.mp4"), (root / "ffmpeg", "ours.mp4")):
        run(tool, "-i", "source.mp4", "-map", "0", "-c", "copy", name, cwd=tmp)
        results.append(run("ffprobe", "-show_entries", fields, "-of", "csv", name, cwd=tmp))
    if not results[0] or results[0] != results[1]:
        raise ValueError("interleaved packet order or timing differs from FFmpeg")


def main(root):
    with tempfile.TemporaryDirectory() as tmp:
        movie(root, tmp)
        tools = ("ffmpeg", root / "ffmpeg")
        for ch, fmt in [(3, "rgb24"), (4, "rgba")]:
            for f in range(5):
                data, expected = png(f, ch)
                Path(tmp, "test.png").write_bytes(data)
                for tool in tools:
                    got = run(tool, "-i", "test.png", "-pix_fmt", fmt, "-f", "rawvideo", "-", cwd=tmp)
                    if got != expected:
                        raise ValueError(("PNG filter", f, fmt, tool))
        for channels in (1, 2):
            for frames in (1, 4095, 4096, 4097, 9217):
                samples = [-32768, 32767, 0, 1, -1, 0, 0]
                raw = b"".join(struct.pack("<h", samples[i % len(samples)]) for i in range(frames * channels))
                with wave.open(str(Path(tmp, "test.wav")), "wb") as writer:
                    writer.setparams((channels, 2, 48000, 0, "NONE", ""))
                    writer.writeframes(raw)
                for encoder in tools:
                    run(encoder, "-y", "-i", "test.wav", "-c:a", "flac", "out.flac", cwd=tmp)
                    for decoder in tools:
                        got = run(decoder, "-i", "out.flac", "-f", "s16le", "-", cwd=tmp)
                        if raw != got:
                            raise ValueError(("FLAC", channels, frames, encoder, decoder, len(got)))
    print("MP4 traversal and interleaving, 20 PNG filter and 40 FLAC interoperability checks passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
