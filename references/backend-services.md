# Production Services

Build services as executable systems: correctness includes startup, configuration, external
dependencies, telemetry, retries, deployment, and shutdown as well as handler logic.

## Start from observable behavior

Turn each requirement into an end-to-end test at the public boundary before choosing internal
modules. Start the application on an ephemeral port, use isolated database state, exercise it through
the real client protocol, and assert durable effects. Return the bound address or listener from the
startup helper instead of sleeping until the server is probably ready.

Keep the binary thin. Put application construction and routes in a library so integration tests can
start the same application without spawning the production executable. Inject clocks, mail clients,
and other nondeterministic edges where tests need control; do not abstract every dependency by
default.

## Application state and contention

Check what the framework clones per request and what is merely borrowed. If components share a lifetime, one application handle may be enough. Give background jobs only the dependencies they need to retain. Inspect a pool's or client's existing concurrency contract before adding a global lock. A request that waits for network I/O while holding a global guard can queue all other requests. Preserve any required multi-step transaction. See [Shared state](shared-state.md).

## Validate at the domain boundary

Deserialize transport data into an input type, then convert it into validated domain types with
`TryFrom` or a fallible constructor. Once constructed, a domain value should uphold its invariant.
Keep transport status codes and database row types outside the domain model.

Use property tests for stable invariants and examples for business cases. Preserve the rejected input
in diagnostics only when it contains no secret or sensitive personal data.

## Configuration and secrets

Deserialize configuration into typed structures and validate it once at startup. Compose defaults,
environment-specific files, and environment variables with a documented precedence order. Resolve
relative paths deliberately and fail startup with contextual errors for missing required values.

Keep secrets out of source, command-line arguments, logs, and `Debug` output. Use redacting wrappers
and obtain production secrets from the deployment environment or a secret manager.

## Observability at asynchronous boundaries

Use structured events and spans with stable field names. Attach request or operation identifiers at
the boundary so nested async work inherits correlation context. Record what operation failed and the
relevant safe identifiers; retain the source chain for diagnostics. Avoid logging the same error at
each layer and avoid secrets, credentials, tokens, and full sensitive payloads.

Track outcomes and latency for external calls. Logs describe individual events; metrics reveal rates
and distributions; traces connect work across service boundaries. Add each only when it answers an
operational question.

## External effects, retries, and idempotency

Set explicit timeouts on network calls and bound concurrency. Retry only failures classified as
transient, use bounded attempts with backoff and jitter, and respect cancellation and total request
deadlines. A retry can repeat a side effect, so design idempotency before enabling it.

For operations that combine database changes with an external effect, identify the consistency
boundary. Use a transaction for database invariants and an outbox or equivalent durable handoff when
an external action must eventually follow a commit. Do not hold a database transaction open across a
slow network request unless the trade-off is explicit and measured.

## Error mapping and security

Separate internal causes from client responses. Map domain validation to a stable client error;
authentication and authorization failures to the intended policy; unexpected infrastructure errors
to a generic response while recording contextual diagnostics. Do not expose database, filesystem, or
provider details to clients.

Test authentication, authorization, replay/idempotency, malformed input, dependency timeouts, and
partial failure. Treat these as ordinary behavior rather than exceptional test categories.

Conceptual grounding: *Zero to Production in Rust*, especially its work on integration testing,
type-driven validation, telemetry, configuration, error handling, and idempotency. The guidance above
generalizes those lessons across web frameworks and database libraries.
