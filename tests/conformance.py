"""Small generated conformance vectors. No downloaded media or encoder fixtures."""
from pathlib import Path
import struct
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


def main(root):
    with tempfile.TemporaryDirectory() as tmp:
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
    print("20 PNG filter and 40 FLAC interoperability checks passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
