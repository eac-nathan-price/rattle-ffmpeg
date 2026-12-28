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
| `encode_plane`, `pixel_bytes` | Exact raster, file framing, pixel count and RGB24 or RGBA conversion | Requires valid dimensions and storage for every active row |
| `source_plan`, `source_bytes` | Exact reads, partial reads, peek and cursor behavior for a byte slice | Assumes the backing bytes are stable |
| `head_before`, `fallback_head` | Signed cross-products and stable minimum selection | Positive time-base denominators for the ordering theorem |
| `audio_correction` | Acceptance interval and corrected sample clock, with rejection before doubling can overflow | Caller determines sample rate and eligibility |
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
3. [`compressed_roundtrip`](libavproved/src/lib.rt) composes the vector
   encoder and reader with the unconditional postcondition
   `result ≡ raw.now`. The production plane encoder and vector encoder
   share `encode_step`. Its continuation contract quantifies over every
   possible remaining list of pixels.

The [frame adapter](libavcodec/src/image.rt) passes the original plane to
`encode_plane`. This writes the header, compressed bytes and marker into
one buffer. It avoids a full RGBA staging vector and a second copy of the
encoded body. `valid_plane` checks the dimensions, channels, minimum stride
and actual extent through the last active byte. Padding after the final
row is optional. The adapter also checks plane metadata and restricts
strides to 32 bits. `plane-bound` puts every channel inside the backing
slice. The file decodes to the specified raster of exactly width times
height pixels, with opaque alpha synthesized for RGB24.

The decoder still materializes tuples. `pixel_bytes` proves the byte
layout and length of the selected prefix. External header validation,
choice of literal shortcut and assembly of the final frame object remain
outside the proof. [Tests](tests/interop.py) check compressed bytes and
cross-decode files with FFmpeg.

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
register.

`final-field` proves the stronger preservation property bit by bit.
Starting at any legal register state, every bit of the next field can
be read at its stream position in the buffer returned by `finish` after
an arbitrary legal suffix. `keeps-register` handles later writes that
share a byte with the earlier field. The model uses the production
packing and emission specifications in both bit orders. The wrapper
tests also exercise the actual window reader over 4,096 mixed operations.

### Input and MP4

The [parser](libavformat/src/mov.rt) uses `box_ranges` for nested regions.
For each top-level box it peeks up to 16 bytes. `box_header` decodes the
big-endian size, resolves zero or extended lengths and returns the header
width and the next position. The body read is bounded by this position.
An incomplete extended header produces an I/O error in the caller.

Given the successful peeks in order, `replay` relates cursor advancement
to `visit`. The `visit-bound` theorem limits the number of visited boxes.
`complete` gives the exact cumulative starts when all extents fit.

The [source](libavutil/src/io.rt) uses a common plan for bulk reads,
short reads and peeks. `source_bytes` returns a slice of a single backing
array. `trace` models sequences of reads, seeks and backing-store errors
on that same array. `read-partition` shows that the bytes consumed plus
the remaining suffix reconstruct the original suffix. `retry` and
`seek-trace` prove cursor behavior on peeks, errors and repositioning.
After a seek past EOF, a partial read returns no bytes and a positive
exact read fails. Neither changes the offset.

The file path commits its cursor only after a successful fill. The
mapping of file windows to immutable bytes, OS calls, individual byte
fast paths and track interpretation are still assumptions or tested code.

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

When a common clock cannot be represented, `signed_product` reconstructs
the signed cross-product from three 64-bit magnitudes. `head_before`
compares these exactly. `fallback_head` implements the stable scan.
`clock-transitive`, `winner-bound` and `fallback-minimum` prove the
result is no later than any supplied candidate for positive denominators.

The queue model uses a lower bound from the last dispatch. `enqueue-order`
requires the new timestamp to respect the tail, or the last dispatch
for an empty queue. `dequeue-order` advances the bound to the removed
head. `untouched-order` propagates the bound to every other sorted queue
whose head is no earlier. These theorems concern FIFO operations and
their preconditions. The Rust-dialect queue mutations and upstream
monotonicity are not independently certified.

For eligible audio packets, `audio_correction` resolves the two
half-tick boundaries with directed rounding. It rejects unsafe doubling.
`correct_drift` accepts the expected sample position within one interval
width on either side, clamps it into the interval and leaves an in-range
position unchanged. Sample counting, eligibility and updating the next
expected position are caller responsibilities. [Tests](tests/conformance.py)
compare packet order, PTS, DTS, duration and size with FFmpeg.

## Remaining work

1. Stream QOI decoding into packed rows and verify external header validation.
2. Connect the bit-by-bit final-buffer theorem to the full cursor-based reader.
3. Relate file-window refills and the single-byte fast path to the backing array.
4. Connect concrete FIFO mutations and audio sample counts to the ordering
   and correction preconditions.

Review every contract for missing preconditions and vacuous success cases.
Never disable verification or introduce axioms to make a build pass.
