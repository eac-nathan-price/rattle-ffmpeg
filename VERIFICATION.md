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
| `cross_time` | Exact signed 128-bit cross-product of a timestamp and two unsigned 32-bit factors | Wider time bases use a separate tested path |
| `qoi_delta` | Chooses the biased DIFF, LUMA or RGB tag and exact LUMA payload | Caller handles alpha changes, runs and cache hits |
| `qoi_index` | QOI weighted RGBA sum modulo 64 is a valid slot | Optimal index selection is outside this contract |
| `read_bits`, `read_bit`, `past_end` | Zero-padded MSB/LSB windows, exact extraction, saturating cursor advance, overread iff cursor exceeds the mathematical bit length | Fields up to 32 bits. The one-bit shortcut is MSB-first |
| `write_bits`, `append_field`, `flush_field` | Masking, concatenation, emitted byte order, residual accumulator and bit count | Up to 7 pending bits in a right-aligned byte, 0–32 new bits |
| `box_ranges` | Nested MP4 header iteration is total and returns at most one entry per eight input bytes | File I/O and interpretation of individual payloads use the Rust dialect |
| `qoi_file`, `qoi_read_file`, `qoi_roundtrip` | The literal payload, file framing, opcode positions and exact component recovery for 3 and 4 channels | Caller supplies matching dimensions and channel count. The general compressed path is tested separately |
| `qoi_run`, `qoi_repeats` | Counts 1 through 62 correspond to tags 192 through 253 and the mappings are inverse | Does not establish the full compressed state machine |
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

In compressed mode, [`compressed-file`](libavproved/proofs/Lib.antt)
proves that reading the framed encoder output recovers every input pixel
with each component reduced modulo 256. This is identity on byte values.
The model starts with opaque black and 64 transparent black cache entries.
RGB input uses alpha 255 throughout. The induction carries a pending run of
0–61 pixels. At 62 the encoder flushes immediately. The decoder consumes
the tag and skips exactly the payload bytes, so even a payload byte equal
to an opcode is unambiguous. The proof covers INDEX collisions, RGB, RGBA,
DIFF, LUMA, RUN, wraparound and arbitrary suffixes.

This is a theorem about the byte-level model. The production delta helper
shares its biased arithmetic with the model. Cache updates, dispatch,
frame layout, row strides, dimensions and Rust-dialect decoder control
flow are outside the functional proof. [Interoperability tests](tests/interop.py)
compare compressed bytes to a signed-delta encoder and check decoded
pixels in both directions with FFmpeg. These tests include returning to
black after a leading run. The decoder records that black in slot 53.
For byte compatibility with FFmpeg, the encoder waits until a non-RUN
token has written that slot before choosing INDEX there. The model carries
this distinction in the `primed` flag.

### Bit streams

The [wrappers](libavutil/src/bits.rt) call the total readers and writers.
The sequence theorems `fields-roundtrip` and `msb-roundtrip` work on
arbitrary lists of field widths, values and alignment operations. They
recover each value modulo its radix and return zero for padding. The
MSB layout resolves alignment before reversing field significance.
`aligned` checks that padding lands on a byte boundary. Connecting the
unbounded integer representation to each emitted byte remains a separate
proof obligation. The primitive tests exercise both orders at all legal
offsets and widths and over 4,096 mixed operations.

### MP4

The [parser](libavformat/src/mov.rt) uses `box_ranges` for nested regions.
Its [loop measure](libavproved/proofs/Invariants.antt) is the remaining
byte count. The streaming loop calls `box_next` before reading a body and
seeks to the returned position. A zero size means the rest of the file.
Oversized bodies are clipped. An incomplete extended header may produce
an I/O error before the helper runs.

On a trace of effective sizes, `visit-bound` bounds the number of visits
even for invalid sizes. `complete` proves that a fitting sequence visits
exactly the cumulative starts in order. The trace assumes sizes already
decoded from headers. The source reads and seeks are tested separately.

### Time bases and muxing

[`rescale_with`](libavutil/src/rational.rt) reduces the conversion ratio
before scaling. `reduction` proves equality of cross-products after
division by the mathematical GCD. The implementation uses long division
when the reduced factors exceed signed 64-bit range. Timestamp comparison
uses `cross_time` for ordinary time bases and 192-bit products for larger
factors. The Euclidean loop and wide fallbacks have regression tests.

For [muxer draining](fftools/src/output.rt), `no-later` and `head-order`
bound the selected time by every available head in common integer ticks.
`next-order` preserves the lower bound if all replacement heads respect it.
Global order requires sorted queues and waiting for every active stream.
The proof does not establish these assumptions for arbitrary input or
model missing timestamps, queue mutation or format-specific retiming.
[Conformance tests](tests/conformance.py) compare remuxed packet order,
PTS, DTS, duration and size against FFmpeg for delayed audio and B-frames.

## Remaining work

1. Prove that the optimized codec loops implement the compressed model.
2. Relate bit accumulator flushing and byte windows to the sequence model.
3. Connect MP4 header decoding and successful file reads to the size trace.
4. Link the queue model to concrete retiming, missing timestamps and EOF,
   and verify the wide arithmetic fallbacks.

Review every contract for missing preconditions and vacuous success cases.
Never disable verification or introduce axioms to make a build pass.
