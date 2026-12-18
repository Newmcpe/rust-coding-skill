# Text & I/O

Rust's string types are precise about encoding and ownership, and its I/O traits are generic on
purpose. Both reward picking the right type at the boundary; both punish the C habit of "it's just
bytes" or "it's just a string".

## Choosing a string type

| Type | Use for |
| --- | --- |
| `&str` | borrowed UTF-8 — the default **parameter** type |
| `String` | owned, growable UTF-8 — the default **return/field** type |
| `Box<str>` | owned UTF-8 that never grows — one word smaller than `String` |
| `Cow<'_, str>` | borrows unless a transformation is needed |
| `&[u8]` / `Vec<u8>` | bytes that are not guaranteed UTF-8 (wire formats, file contents) |
| `&Path` / `PathBuf` | filesystem paths — **not** `String`; paths need not be UTF-8 |
| `&OsStr` / `OsString` | OS-provided text (argv, env) before validation |
| `&CStr` / `CString` | NUL-terminated strings crossing FFI |

Parse bytes into `str` at the edge and stay in `str` inside: `str::from_utf8` (fallible, borrows) or
`String::from_utf8_lossy` (replaces invalid sequences with U+FFFD, returns `Cow`). Never
`from_utf8_unchecked` on input you didn't produce — invalid UTF-8 in a `str` is instant UB.

## Bytes, scalar values, and what users call a character

`s.len()` is **bytes**. `s.chars()` yields `char` — Unicode scalar values, not user-perceived
characters. "é" may be one scalar or two; a flag emoji is two; a family emoji is seven. If you are
counting or truncating for a human, you want grapheme clusters
(`unicode_segmentation::UnicodeSegmentation::graphemes`).

```rust
let s = "é🇺🇦";
s.len();                 // 10 bytes
s.chars().count();       // 3 scalar values
s.graphemes(true).count(); // 2 as a reader sees it
```

Indexing (`s[0]`) does not compile, and range slicing works on byte offsets and **panics** if a
bound lands inside a multi-byte sequence. On untrusted input that is a remote-triggerable panic.

```rust
// Idiomatic — non-panicking, boundary-aware
if let Some(head) = s.get(..n) { use_head(head); }
let cut = s.char_indices().nth(n).map_or(s.len(), |(i, _)| i);
let head = &s[..cut];

// Avoid — panics when byte n splits a character
let head = &s[..n];
```

Use `char_indices()` when you need positions, `bytes()` when the data really is ASCII/binary, and
`s.is_char_boundary(i)` before any computed slice.

## Case, comparison, and normalization

`to_lowercase`/`to_uppercase` are full Unicode: they allocate, can change length, and are
locale-dependent in ways that surprise (Turkish dotless ı, German ß → SS). `to_ascii_lowercase` and
`eq_ignore_ascii_case` are the right tools for protocol tokens — HTTP headers, hex, identifiers.

```rust
// Idiomatic — protocol comparison, no allocation
if header.eq_ignore_ascii_case("content-length") { /* ... */ }

// Avoid — allocates, and mangles non-ASCII in ways you didn't intend
if header.to_lowercase() == "content-length" { /* ... */ }
```

For user-entered text that will be compared or used as a key, normalize first
(`unicode_normalization`, NFC) — otherwise two visually identical strings differ by bytes. Never
make a security decision (path check, allow-list, username uniqueness) on unnormalized or
display-folded text.

## Splitting and parsing

- `split_whitespace()` handles runs and Unicode spaces; `split(' ')` yields empty fields between
  consecutive spaces. `lines()` handles both `\n` and `\r\n` — hand-splitting on `\n` leaves stray
  `\r` on Windows input.
- `strip_prefix`/`strip_suffix` return `Option<&str>` and replace the
  `starts_with` + manual-slice dance (which is where off-by-one panics live).
- `split_once`/`rsplit_once` for `key=value` and `host:port`; `splitn(2, …)` when you want the
  remainder intact.
- `trim`, `trim_start_matches`, `trim_matches` — note `trim_end_matches("ab")` strips *repeats*, not
  one occurrence.
- `str::parse::<T>()` via `FromStr` is the conversion; implement `FromStr` for your own types so
  `"127.0.0.1:8080".parse::<Addr>()?` works, and pair it with `Display` so the round trip holds.

```rust
// Idiomatic
let (host, port) = spec.split_once(':').ok_or(Error::MalformedAddr)?;
let port: u16 = port.parse()?;

// Avoid
let parts: Vec<&str> = spec.split(':').collect();
let port: u16 = parts[1].parse().unwrap();   // panics on missing ':' and on junk
```

## Building strings

`format!` produces an owned string. For many rows, try writing directly into a reused `String` or buffered sink. The destination can still grow, and a field's formatter may allocate. Reserve from a bounded estimate in bytes. Use `join` when the pieces already exist.

```rust
use std::fmt::Write as _;

let mut out = String::with_capacity(1024);
for row in rows {
    writeln!(out, "{} {}", row.id, row.name)?;
}
```

`push_str` keeps the argument usable; `+` moves its left operand and only accepts `&str` on the
right, which makes chains both verbose and ownership-confusing.

## Paths, not strings

`Path::join` handles separators and absolute components; string concatenation does not. `display()`
is for messages only — it is lossy and must never round-trip back into a path. Use `to_str()`
(returns `Option`) when you genuinely need UTF-8, and keep `PathBuf` otherwise.

```rust
// Idiomatic
let cfg = base.join("config").join("app.toml");
println!("reading {}", cfg.display());

// Avoid
let cfg = PathBuf::from(format!("{}/config/app.toml", base.display()));
```

Take `impl AsRef<Path>` in public functions so callers can pass `&str`, `String`, `&Path`, or
`PathBuf`; convert once at the top of the body.

## Reading input

Buffer small reads from unbuffered sources when appropriate. For input already buffered, reuse the existing reader. This visitor accepts UTF-8 lines and mirrors `BufRead::lines` terminator handling while lending one reusable buffer to the consumer. It preserves trailing spaces, a final bare CR and the final line without a delimiter.

```rust
use std::io::{self, BufRead};

pub fn visit_lines(
    mut source: impl BufRead,
    mut process: impl FnMut(&str) -> io::Result<()>,
) -> io::Result<()> {
    let mut line = String::new();
    loop {
        line.clear();
        if source.read_line(&mut line)? == 0 {
            return Ok(());
        }
        let text = match line.strip_suffix('\n') {
            Some(body) => body.strip_suffix('\r').unwrap_or(body),
            None => line.as_str(),
        };
        process(text)?;
    }
}
```

This example assumes bounded line sizes. `read_line` can grow until it encounters a newline or EOF. For a strict byte limit, read bounded chunks with `fill_buf` and `consume`, check the cumulative length before appending, and define recovery for an oversized line. Use byte-oriented APIs when UTF-8 is optional. See [Memory allocation](memory-allocation.md) for idle capacity.

Use `fs::read` or `fs::read_to_string` when the entire file fits the budget. Otherwise stream. For binary framing, `read_exact` fills the requested slice on success. On failure, treat its contents as unspecified. Check cancellation semantics separately for async implementations.

## Writing output

```rust
let stdout = io::stdout();
let mut out = BufWriter::new(stdout.lock());
for row in rows { writeln!(out, "{row}")?; }
out.flush()?;   // do not rely on Drop: it discards the error
```

Repeated `println!` calls can add locking and formatting cost. Buffer a burst when the protocol permits it. Use `eprintln!` for diagnostics. A dropped `BufWriter` ignores errors while attempting to write remaining bytes. Call `flush` explicitly to handle errors and distinguish flushing from durable storage.

## Be generic over `Read`/`Write` for testability

Concrete `File`/`Stdout` parameters force integration tests to touch the filesystem. Bound on the
traits and test with `Cursor` and `Vec<u8>` in memory.

```rust
// Idiomatic
pub fn run<R: BufRead, W: Write>(input: R, mut output: W) -> io::Result<()> { /* ... */ }

#[test]
fn transforms_input() {
    let mut out = Vec::new();
    run(Cursor::new("a\nb\n"), &mut out).unwrap();
    assert_eq!(String::from_utf8(out).unwrap(), "A\nB\n");
}
```

`io::copy(&mut reader, &mut writer)` uses the platform fast path; `Read::take(n)` bounds how much
you'll accept from an untrusted source — use it before `read_to_end` so a hostile peer can't drive
you out of memory (see `security-tooling.md`).

## I/O errors

Match `io::ErrorKind` for the cases you treat as normal and propagate the rest: `NotFound` for an
optional config, `UnexpectedEof` for a clean end of stream, `WouldBlock` for non-blocking sockets.
`Interrupted` (`EINTR`) should be retried, not reported — that is what `read_exact` and the
`io::Read` default methods already do internally. Build your own with `io::Error::other(err)` rather
than inventing a kind.

## Binary data

Before forming a range, check the width, units, endpoint and actual buffer size. See `references/numeric-boundaries.md` for a borrowed record decoder and boundary cases.

Read fixed-width fields with the endian-explicit conversions rather than casting a struct pointer:
`u32::from_le_bytes(buf[0..4].try_into()?)` fails loudly on a short buffer, where a pointer cast is
UB on both alignment and length. `byteorder`, `zerocopy`, or `bytes` cover the heavy cases; see
`unsafe-ffi.md` before reaching for `transmute`.
