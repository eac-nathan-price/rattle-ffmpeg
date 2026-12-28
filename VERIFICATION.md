# What the build checks

Run `scripts/rattle.sh build` to check both tools and their dependencies. The
smaller `scripts/rattle.sh prove` target checks only the contract library
and its dependencies. A green library check alone cannot certify a binary.

A verified Rattle executable has no undefined behavior under the
[pinned threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md).
This depends on assumptions about the front end, AnTT, platform, build
inputs and environment. The community compiler distribution is another
trust decision. Checking a downloaded digest establishes identity, not
the correctness of the compiler or its distribution process. Upstream
describes Rattle as an unaudited, unmaintained research preview.

## Functional contracts

Read the [functions](libavproved/src/lib.rt) alongside the
[specifications](libavproved/specs/Lib.antt) and [proofs](libavproved/proofs/Lib.antt).
The total functions must terminate without panic, subject to the runtime's
resource assumptions.

| Function | Claim checked in a successful build | Limit |
| --- | --- | --- |
| `escape`, `unescape` | Escaping follows the model, removes forbidden sequences and is undone by unescaping | Does not validate an H.264 stream |
| `code_of_signed`, `signed_of_code` | H.264 signed mapping on the representable domain | Excludes minimum i32 and maximum u32 respectively |
| `adler32` | Result matches the modular checksum recurrence | No claim about a surrounding compressed stream |
| `word16` | High byte times 256 plus low byte, below 65536 | Caller supplies the two bytes |
| `box_end` | Minimum of the parent limit and the mathematical sum of start and size. Positive sizes advance a cursor inside the parent | No claim that all MP4 parsing terminates |
| `box_next` | A valid 64-bit cursor advances at least eight bytes or stops, with normal, extended and final sizes bounded by EOF | The caller reads the header |
| `cross_time` | Exact signed 128-bit cross-product of a timestamp and two unsigned 32-bit factors | Wide comparisons use checked magnitude products |
| `compressed_file`, `read_compressed`, `compressed_roundtrip` | Composition of the actual file writer and reader returns exactly the original RGBA tuples | Caller supplies the pixel count, dimensions and format |
| `box_header` | A successful peek yields the cursor prescribed by the header bytes, clamped to EOF | Assumes bytes are from the current file offset |
| `wide_div`, `wide_scale`, `retime_stamp` | Exact quotient and remainder up to saturation, signed rounding, missing timestamp and identity rules | Modes 0 through 2. The 126-bit bounds on the wide factors follow from the two signed 64-bit time bases |
| `common_factor`, `queue_tick`, `queue_min`, `queue_index` | Exact nonzero clock factors, waiting and EOF sentinels, first minimum in stream order | Assumes an accurate snapshot of queue heads |
| `qoi_delta` | Chooses the biased DIFF, LUMA or RGB tag and exact LUMA payload | Caller handles alpha changes, runs and cache hits |
| `qoi_index` | QOI weighted RGBA sum modulo 64 is a valid slot | Optimal index selection is outside this contract |
| `read_bits`, `read_bit`, `past_end` | Zero-padded MSB/LSB windows, exact extraction, saturating cursor advance, overread iff cursor exceeds the mathematical bit length | Fields up to 32 bits. The one-bit shortcut is MSB-first |
| `write_bits`, `append_field`, `flush_field` | Masking, concatenation, emitted byte order, residual accumulator and bit count | Up to 7 pending bits in a right-aligned byte, 0–32 new bits |
| `box_ranges` | Nested MP4 header iteration is total and returns at most one entry per eight input bytes | File I/O and interpretation of individual payloads use the Rust dialect |
| `qoi_file`, `qoi_read_file`, `qoi_roundtrip` | The literal payload, file framing, opcode positions and exact component recovery for 3 and 4 channels | Caller supplies matching dimensions and channel count. See the compressed path below |
| `qoi_run`, `qoi_repeats` | Counts 1 through 62 correspond to tags 192 through 253 and the mappings are inverse | Used inside the checked compressed loops |
| `scale_time`, `rounded_scale`, `scaled` | Signed 64-bit multiply/divide, floor, ceiling, nearest with ties away from zero, saturation and zero denominator behavior | Caller selects the mode and constructs the time-base ratio |
| `shift_stamp`, `copy_fields` | Exact payload and duration, saturating timestamp offsets, preserved missing PTS, missing DTS replaced by the estimate before shifting | Prior to subtitle conversion, queuing, muxing and format-specific bitstream changes |

The rest of the pipeline uses Rattle's Rust dialect. Whole-program
termination, absence of panics, bounded memory, file access policy and
format conformance remain outside these guarantees. Use trusted test files
in an isolated environment. A correct parser can still consume substantial
time or memory.

## How to inspect the claims

### Compressed QOI

The [codec](libavcodec/src/image.rt) has two paths. In literal mode,
`qoi_roundtrip` composes production functions and proves tag placement
and exact recovery of the supplied components.

The compressed path has three layers.

1. [`compressed-file`](libavproved/proofs/Lib.antt) proves the mathematical
   round trip. A pending run of 0–61 pixels flushes at 62. INDEX, RGB,
   RGBA, DIFF and LUMA consume their exact payload lengths. An initial
   RUN updates the decoder cache. The encoder enables slot 53 only after
   a non-RUN token writes that slot, matching FFmpeg.
2. The [loop invariants](libavproved/proofs/Invariants.antt) relate the
   production loops to those functions. For the encoder, emitted bytes
   plus the encoding of the remaining pixels equal the original encoding.
   For the decoder, pixels emitted so far plus decoding the remaining bytes
   equal the full decoding. A run covering the requested limit can finish
   its opcode. The reader proves both prefix correctness and that every
   returned pixel comes from the decoding.
3. [`compressed_roundtrip`](libavproved/src/lib.rt) calls the same
   `compressed_file` and `read_compressed` functions used by the codec.
   Its unconditional postcondition is `result ≡ raw.now`. The proof uses
   the byte bounds on each component, the 14-byte header and eight-byte
   marker. The composition supplies the original vector length explicitly.

The [frame adapter](libavcodec/src/image.rt) still checks dimensions,
chooses the literal shortcut, walks strided rows and converts between
RGB24 or RGBA and a temporary four-byte-per-pixel vector. Those operations,
header consistency and rejection of malformed files are outside the
round-trip theorem. The compressed reader now excludes the final eight
bytes from the opcode stream. A truncated file that relied on those bytes
for pixels can fail earlier. [Interoperability tests](tests/interop.py) compare
compressed bytes to an independent signed-delta encoder and decode files
in both directions with FFmpeg.

### Bit streams

The [wrappers](libavutil/src/bits.rt) call total readers and writers.
`fields-roundtrip` and `msb-roundtrip` cover arbitrary lists of field
widths, values and alignment operations. The MSB layout resolves padding
before reversing field significance. `aligned` proves byte alignment.

For a valid accumulator, the `reconstruct` postcondition on `write_bits`
recovers the packed word using the concrete byte window over just the
newly emitted bytes and the returned register. `recover-digit` extracts
the corresponding masked field in either order. `field-readback` proves
the same result through the reader window after zero padding. By induction,
`snapshot-sequence` recovers every field in a legal sequence when observing
each prefix with zero padding and continuing with the live unpadded
register. Reading every field from one final buffer is a stronger property.
The wrapper tests exercise this at every legal offset and width and over
4,096 mixed operations.

### MP4

The [parser](libavformat/src/mov.rt) uses `box_ranges` for nested regions.
For each top-level box it peeks up to 16 bytes. `box_header` decodes the
big-endian size, resolves zero or extended lengths and returns the header
width and the next position. The body read is bounded by this position.
An incomplete extended header produces an I/O error in the caller.

Given the successful peeks in order, `replay` relates cursor advancement
to `visit`. The `visit-bound` theorem limits the number of visited boxes.
`complete` gives the exact cumulative starts when all extents fit.
These claims assume the [source](libavutil/src/io.rt) supplies the bytes
requested at each offset and honors seeks. They do not verify the OS,
track interpretation or payload allocation policy.

### Time bases and muxing

[`rescale_with`](libavutil/src/rational.rt) calls `retime_stamp` with both
time bases. It keeps missing timestamps and identical clocks unchanged.
Direct cross-products avoid narrowing a reduced ratio. The common path
uses 64-bit factors. The wide path brings down one dividend bit at a time
while maintaining the quotient and remainder equation for the processed
prefix. It saturates once the prefix reaches the signed magnitude limit.
The proof covers floor, ceiling and nearest with ties away from zero.

After writing the header, the [muxer](fftools/src/output.rt) computes
a common integer clock when possible. A nonzero factor is exact.
Active empty streams block dispatch unless draining all packets. Empty
finished streams sort last. A present packet with missing DTS keeps the
existing numeric sentinel ordering after the PTS fallback and cannot
collide with either queue sentinel. `queue_index` selects the first
minimum. `next-order` preserves the lower bound if each replacement head
respects it. This requires sorted input queues.

If the common clock or a factor does not fit, the muxer falls back to
pairwise comparison. `wide_product` proves exact reconstruction of the
192-bit magnitude used there. Sign handling and the fallback scan,
queue mutation and audio continuity adjustments remain outside that
proof. [Tests](tests/conformance.py) compare packet order, PTS, DTS,
duration and size with FFmpeg for delayed audio and reordered frames.

## Remaining work

1. Verify frame layout conversion and dimension consistency, and reduce
   temporary QOI memory use without losing the loop contracts.
2. Prove that later writes preserve earlier fields in the final byte buffer.
3. Model source reads, seeks and errors against a single backing byte array.
4. Verify the fallback queue scan, audio drift correction and preservation
   of queue ordering across enqueue and dequeue.

Review every contract for missing preconditions and vacuous success cases.
Never disable verification or introduce axioms to make a build pass.
