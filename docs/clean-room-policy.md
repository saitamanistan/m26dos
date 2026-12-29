# Clean-Room Implementation Policy

`m26dos` follows a **clean-room approach with `specs/` as the boundary**, while consulting external repositories (FreeDOS98 / FreeDOS / DOSBox-X, etc.) as behavioral references.

## Permitted

- Investigating external implementations and documentation to record the following as specifications in `specs/`:
  - API / system call inputs, outputs, registers, flags, and error codes
  - Memory layout, disk structures, and data formats
  - PC-98 / `PC98-clean-bios`-specific behaviors and constraints
  - Edge cases, compatibility notes, and evidence (source references such as filenames or function names)
- Implementing `src/` and `tests/` from scratch based solely on the specifications and acceptance criteria in `specs/`.

## Prohibited

- Copying and pasting external source code into `src/` (even with modifications or removed comments).
- Translating external functions or logic nearly 1-to-1 into another language or assembly syntax.
- Pasting external code snippets directly into `specs/` (specifications must describe only inputs/outputs, state transitions, and high-level algorithms).

## Workflow Separation

1. **Investigation & Specification**: Study external implementations and emulator behavior, and document specifications and acceptance criteria in `specs/`.
2. **Test Authoring**: Write tests in `tests/` based on `specs/`.
3. **Clean-Room Implementation**: Implement `src/` based solely on `specs/` and `tests/`.

## License

- The license for `m26dos` itself will be decided separately and specified in a `LICENSE` file (TBD).
