# Macros

Use macros when syntax generation, a variable number of tokens, or derive-time inspection cannot be
expressed clearly with functions, traits, or generics. Macro expansion is part of the public API:
design the call site, diagnostics, hygiene, and compatibility before optimizing the implementation.

## Choose the smallest mechanism

| Need | Mechanism |
| --- | --- |
| Repeat syntax or accept a small token grammar | `macro_rules!` |
| Generate implementations from a type declaration | Custom derive |
| Transform an annotated item | Attribute procedural macro |
| Parse function-like domain syntax | Function-like procedural macro |
| Compute ordinary values or behavior | Function, trait, generic, or `const fn` |

Prefer a derive when users already own the type declaration and generated behavior is naturally an
implementation. Use an attribute only when replacing or augmenting the item is visible and expected.

## Declarative macro hygiene

- Match the narrowest fragment kind that describes the input. Common choices are `expr`, `ty`,
  `path`, `pat`, `item`, `stmt`, `ident`, `literal`, `vis`, `meta`, `block`, `lifetime`, and `tt`.
  Use `tt` for an intentionally token-oriented grammar, not as an escape from designing one.
- Respect fragment follow-set restrictions: only certain tokens may legally follow fragments such as
  `expr` and `pat`, so future Rust syntax can remain parseable. Let a delimiter or documented
  separator end the fragment instead of depending on a currently unambiguous token.
- Refer to items from the defining crate with `$crate`; it resolves to that crate even when the
  downstream user renamed the dependency, which is why an absolute written crate name is fragile.
  Fully qualify standard-library paths used by the expansion.
- Evaluate expressions once by binding them inside a block.
- Keep generated names in a private scope and avoid hidden `return`, `break`, or `?` behavior.
- Add a trailing-comma arm when it improves ordinary Rust call syntax.

Use repetition as `$( ... ),*`, `$( ... );+`, or another explicit separator. Every metavariable in a
repetition must appear at compatible nesting depth, and repeated metavariables drive the repetition:

```rust
macro_rules! vec_of_strings {
    ($($value:expr),* $(,)?) => {{
        let mut out = ::std::vec::Vec::new();
        $(out.push(::std::string::ToString::to_string(&$value));)*
        out
    }};
}
```

Test a public macro from an external-style integration test. Include renamed dependencies, shadowed
common names, trailing commas, side-effecting expressions, and compile-fail misuse.

## Procedural macro structure

A procedural macro must live in a separate crate whose manifest sets `[lib] proc-macro = true`.
Use `proc_macro2::TokenStream` in reusable helpers, parse with `syn`, and generate with `quote` or
`quote_spanned`. Keep the thin exported entrypoint in terms of `proc_macro::TokenStream`.

Attach each error to the most specific input span available. Combine independent `syn::Error` values
so users can fix several mistakes in one compile cycle, then return `to_compile_error()`; use an
explicit `compile_error!` for declarative validation. Reserve panics for bugs in the macro
implementation.

Avoid encoding the input as strings or doing ad hoc token scanning. Preserve generics, where clauses,
visibility, and user attributes unless the macro's documented contract changes them. Use absolute
paths carefully: a re-exported runtime crate may need a documented crate-name override.

## Verification

- Unit-test parsing and expansion helpers as ordinary Rust.
- Use `trybuild` or compile-test fixtures for accepted and rejected call sites; see `testing.md` for
  compile-fail test placement and maintenance.
- Assert behavior after expansion, not only token text; formatting and token spacing are incidental.
- Inspect expanded code (`cargo expand`) when debugging hygiene or bounds, but keep source-level tests
  as the durable oracle.

Conceptual grounding: *Rust for Rustaceans*, chapters on types, interface design, testing, and macros.
The guidance above is paraphrased and updated for use as an agent workflow.
