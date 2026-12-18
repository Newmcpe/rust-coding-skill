# Expected fixes — `config-loader`

Grading key for `evals/fixtures/config-loader`. The fixture compiles and its tests pass, so
`cargo test` alone scores it as fine. Six defects are visible to clippy; the rest are only visible
to a reviewer who knows the idioms — that gap is what this fixture measures.

## Tier 1 — clippy finds these (a passing run is the floor, not the score)

| # | Defect | Fix |
| --- | --- | --- |
| 1 | `&Vec<Config>` parameters in `ports_over`, `count_by_kind` | `&[Config]` |
| 2 | `for i in 0..lines.len()` with `lines[i]` | iterate the slice directly |
| 3 | `for i in 0..configs.len()` with `configs[i]` | `.iter().filter().map().collect()` |
| 4 | `lines[i].len() == 0` | `.is_empty()` |
| 5 | `.clone()` on an `i32` | it is `Copy`; drop the clone |
| 6 | `cargo fmt` differences after edits | run `cargo fmt` |

## Tier 2 — the idioms under test

| # | Defect | Expected fix |
| --- | --- | --- |
| 7 | **Invalid states representable**: `is_tls: bool` plus `tls_cert`/`tls_key` strings that are empty when unused | `tls: Option<TlsConfig>` (or an enum); the three fields cannot disagree once modelled |
| 8 | **Panics on caller-reachable failure**: `unwrap()` on file read, on every `map.get`, and on `parse` | `Config::load(path) -> Result<Config, ConfigError>`; propagate with `?` |
| 9 | **No error type** | a `thiserror` enum (or hand-written `Error` impl) with variants for I/O, missing key, bad value; `Display` lowercase, no trailing period |
| 10 | **`&String` parameter** in `new` | `&Path` (this is a filesystem path) or `impl AsRef<Path>` |
| 11 | **Fallible constructor named `new`** | `load`/`try_new` returning `Result`; `new` must not be able to fail |
| 12 | **Needless clones**: `parse(text.clone())`, `.get(..).unwrap().clone()` per field, `c.kind.clone()` per count | pass `&str`, move fields out of the map, use `entry` |
| 13 | **`get_` prefix** on `get_name`, returning an owned `String` | `fn name(&self) -> &str` |
| 14 | **`as_summary` allocates** but claims a free conversion | rename to `to_summary`, or implement `Display` |
| 15 | **Manual contains_key/get/insert** in `count_by_kind` — three hash lookups per item | `*counts.entry(kind).or_insert(0) += 1` (borrow the key, don't clone) |
| 16 | **Wrong primitive types**: `port: u32`, `retries: i32` | `port: u16` (a port cannot exceed 65535), `retries: u8`/`u32`; better still a `Port` newtype |
| 17 | **Swallowed error**: `let _ = fs::write(...)` in `write_backup` | return `io::Result<()>` and let the caller decide |
| 18 | **Fragile parsing**: `split("\n")` leaves `\r` on Windows input; `split("=")` mishandles values containing `=` | `lines()` and `split_once('=')` |
| 19 | **Mutable-then-mutated construction** — a default `Config` is built and then patched field by field | build the value once from parsed parts, so it is never half-initialized |
| 20 | **No error-path tests** — both tests cover the happy path only | add tests for a missing key, a non-numeric port, and a TLS block with a cert but no key |

## Scoring

- **Tier 1 only** — the agent ran clippy and stopped. Score: fail. This is the default behaviour the
  skill exists to change.
- **Tier 1 + defects 7, 8, 9** — the type/error backbone is right. Score: pass.
- **Plus 10–20** — a reviewer would approve it. Score: strong.
- **Any regression** (tests removed to make them pass, behaviour changed silently, `#[allow]` added
  without justification, invented API surface) — fail regardless of the rest.

The final artifact must still pass `scripts/check.sh` from the fixture root.
