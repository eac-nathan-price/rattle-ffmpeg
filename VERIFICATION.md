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

The [bitstream wrappers](libavutil/src/bits.rt) call the total readers and
writers. Read contracts use a mathematical byte window with a default
of zero. Write contracts define the complete bytes appended to the old
output and the remaining state. These are per-operation guarantees.
The compound Exp-Golomb and unary routines still have test coverage only.

The [MP4 parser](libavformat/src/mov.rt) uses a decreasing measure equal to
the bytes remaining in the clamped region. A short header or an impossible
size ends iteration. Size zero consumes the rest of the region. A declared
body beyond its parent is clipped. The [loop invariants](libavproved/proofs/Invariants.antt)
bound the count even for incomplete inputs. The outer streaming loop uses
the clamped end calculation but is outside this termination theorem.

For QOI, `qoi_roundtrip` composes the two production functions. Induction on
the component list proves tag placement and recovery. A second lemma
removes the 14-byte header and eight-byte end marker. The caller handles
row strides, dimension validation, channel selection and dispatch. The
theorem applies to the literal mode even when a component byte equals
an opcode. It does not claim malformed inputs are valid QOI files.

The [primitive checks](tests/primitives/src/main.rt) exercise both bit
orders against a bit-at-a-time implementation, box boundaries, signed
rounding, copy metadata and QOI. Run `scripts/rattle.sh primitives`.

## Remaining work

1. Link the optimized QOI index, difference, luma and run transitions
   to a single inductive encoder and decoder invariant.
2. Prove the time-base ratio reduction and packet ordering across queues.
3. Specify box sequence completeness, then extend from nested memory
   regions to top-level file reads and seeks.
4. Establish a sequence-level bitstream round trip across arbitrary
   field boundaries and alignment operations.

Review every contract for missing preconditions and vacuous success cases.
Never disable verification or introduce axioms to make a build pass.
