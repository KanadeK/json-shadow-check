# Design and acceptance contract

Target: maintainers reviewing JSON configurations and exports before DOM parsing
discards members. MVP: install, check explicit JSON inputs, locate every duplicate,
and return actionable CI status without exposing member values.

The grammar walker keeps only object-local decoded-name/location maps and the
bounded findings. Standard-library `json.decoder.scanstring` implements string
escape decoding; a strict numeric grammar avoids constructing numeric objects.
The input and line-start index are retained for positions, so memory is O(input
size + names + findings). Lookup is expected O(1) per member; processing is
approximately O(input size + total pointer lengths). This is not streaming.

Acceptance: duplicates are scoped per object; every later occurrence references
the first; escaped names compare correctly; valid scalar/array/object roots pass;
syntax and limit errors cannot pass; no member values appear in either mode.
Positions are independently checked against source string slices. Generated
documents from Python's JSON encoder exercise nesting and Unicode.

The source code and synthetic fixtures were written for this project. No third-
party source or media is bundled. Runtime uses Python's standard library only.
Build tooling uses setuptools (MIT); development tools use Ruff (MIT), coverage
(Apache-2.0) and build (MIT). Those tools are not runtime dependencies. The CI
action references were resolved from the official actions repositories and are
pinned to commit SHAs. CI has read-only repository permissions.
