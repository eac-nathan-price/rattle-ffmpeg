"""Compare RGB and RGBA pixels across both QOI writers and readers."""
import json
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile


def run(exe, *args, cwd):
    return subprocess.run([exe, "-v", "error", *args], cwd=cwd, check=True,
                          timeout=30, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL).stdout


def samples(channels):
    rng = random.Random(2401)
    black = bytes([0, 0, 0, 255][:channels])
    # Two distinct pixels that occupy the same QOI index.
    other = bytes([64, 0, 0, 255][:channels])
    for width in (1, 61, 62, 63, 124, 125):
        yield width, 1, black * width
    # An initial RUN alone must not enable INDEX for slot 53.
    yield 3, 1, black + bytes([32, 0, 0, 255][:channels]) + black
    # Cross a scanline with a split run, wrap both delta encodings, then
    # overwrite the same cache slot with a different alpha or red.
    seq = [black] * 63
    for pixel in [(255, 1, 254, 255), (24, 30, 26, 255), (0, 0, 0, 0),
                  (0, 0, 0, 64), (0, 0, 0, 0), (0, 0, 0, 255), (64, 0, 0, 255)]:
        seq.append(bytes(pixel[:channels]))
    yield 10, 7, b"".join(seq)
    yield 257, 1, (black + other) * 128 + black
    yield 31, 17, rng.randbytes(31 * 17 * channels)
    yield 256, 1, b"".join(bytes([x] * channels) for x in range(256))


def compressed(raw, channels):
    """Independent signed-delta encoder for the modeled opcode priorities."""
    slots = [bytes(4)] * 64
    prev = bytes([0, 0, 0, 255])
    out = bytearray()
    pending = 0
    for at in range(0, len(raw), channels):
        p = raw[at:at+channels] + (b"\xff" if channels == 3 else b"")
        i = sum(x * weight for x, weight in zip(p, (3, 5, 7, 11))) % 64
        if p == prev:
            pending += 1
            if pending == 62:
                out.append(253)
                pending = 0
        else:
            if pending:
                out.append(191 + pending)
                pending = 0
            r, g, b = ((x - y + 128) % 256 - 128 for x, y in zip(p[:3], prev))
            if slots[i] == p:
                out.append(i)
            elif p[3] != prev[3]:
                out.extend(b"\xff" + p)
            elif all(-2 <= x <= 1 for x in (r, g, b)):
                out.append(64 + (r+2)*16 + (g+2)*4 + b+2)
            elif -32 <= g <= 31 and -8 <= r-g <= 7 and -8 <= b-g <= 7:
                out.extend((160+g, (r-g+8)*16 + b-g+8))
            else:
                out.extend(b"\xfe" + p[:3])
            slots[i] = p
        prev = p
    if pending:
        out.append(191 + pending)
    return out


def main(root):
    count = 0
    with tempfile.TemporaryDirectory() as tmp:
        for channels, fmt, kind in [(3, "rgb24", "RGB"), (4, "rgba", "RGB_ALPHA")]:
            for w, h, raw in samples(channels):
                header = f"P7\nWIDTH {w}\nHEIGHT {h}\nDEPTH {channels}\nMAXVAL 255\nTUPLTYPE {kind}\nENDHDR\n"
                Path(tmp, "in.pam").write_bytes(header.encode() + raw)
                for encoder, extra in [("ffmpeg", []), (root / "ffmpeg", []),
                                       (root / "ffmpeg", ["-compression_level", "0"])]:
                    run(encoder, "-y", "-i", "in.pam", "-pix_fmt", fmt, *extra, "out.qoi", cwd=tmp)
                    if encoder == root / "ffmpeg" and not extra:
                        if Path(tmp, "out.qoi").read_bytes()[14:-8] != compressed(raw, channels):
                            raise ValueError(("unexpected compressed encoding", w, h, channels))
                    if extra:
                        prefix = struct.pack(">4sIIBB", b"qoif", w, h, channels, 0)
                        tag = bytes([251 + channels])
                        body = b"".join(tag + raw[i:i+channels] for i in range(0, len(raw), channels))
                        if Path(tmp, "out.qoi").read_bytes() != prefix + body + bytes(7) + b"\x01":
                            raise ValueError(("unexpected literal encoding", w, h, channels))
                    for decoder in ("ffmpeg", root / "ffmpeg"):
                        got = run(decoder, "-i", "out.qoi", "-pix_fmt", fmt, "-f", "rawvideo", "-", cwd=tmp)
                        if raw != got:
                            raise ValueError((fmt, w, h, encoder, decoder, len(got)))
                        count += 1
                    info = json.loads(run(root / "ffprobe", "-show_entries", "stream=width,height,codec_name",
                                          "-of", "json", "out.qoi", cwd=tmp))
                    if info["streams"] != [dict(width=w, height=h, codec_name="qoi")]:
                        raise ValueError(info)
        for interval in ("%+#-1", "%+#invalid", "1%2", "%+#1,%+#2"):
            result = subprocess.run([root / "ffprobe", "-v", "error", "-read_intervals",
                                     interval, "-show_packets", "out.qoi"], cwd=tmp,
                                    capture_output=True, timeout=10)
            if result.returncode != 1 or result.stdout or not result.stderr:
                raise ValueError(("expected a diagnostic for unsupported interval", interval, result))
    print(f"{count} pixel comparisons and {count // 2} probe checks passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
