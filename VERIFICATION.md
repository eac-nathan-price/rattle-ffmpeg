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
| `qoi_index` | QOI weighted RGBA sum modulo 64 is a valid slot | No proof yet of the full encoder/decoder round trip |

The rest of the pipeline uses Rattle's Rust dialect. Whole-program
termination, absence of panics, bounded memory, file access policy and
format conformance remain outside these guarantees. Use trusted test files
in an isolated environment. A correct parser can still consume substantial
time or memory.

## Next proof milestones

1. Model the bitstream position, bit order and zero padding. Prove how
   reading n bits changes the cursor and overread status.
2. Lift the MP4 box bound to the full box iterator, including empty,
   extended-size and partial headers. Specify the handling of trailing data.
3. Model QOI run lengths and index updates. Prove one opcode step, then
   induct over the pixel sequence for RGB and RGBA.
4. Specify timestamp rounding and sentinel values before proving rescaling
   and packet-copy invariants.

Review every contract for missing preconditions and vacuous success cases.
Never disable verification or introduce axioms to make a build pass.
