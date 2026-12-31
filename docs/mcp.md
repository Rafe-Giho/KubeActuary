# MCP over stdio

Run `bin/kube-actuary mcp` in a restricted local process. Point the client
to an absolute path or put the verified `bin` on `PATH` and use the
[example configuration](../examples/mcp-client-config.json). No API key,
model, kubeconfig or outbound connection is required.

| Tool | Inputs and result |
| --- | --- |
| `draft_operation_capsule` | `intent` and one `command`, optional `namespace` and `context`. Returns an in-memory draft by `mcp-agent`. |
| `inspect_operation_capsule` | `capsule` object. Returns target, risk and current advisory decision. |
| `attach_operation_evidence` | `capsule` and `summary`. Returns a copy with an observation. Cannot supply approval or technical evidence. |
| `verify_operation_capsule` | `capsule`. Evaluates the supplied snapshot. |
| `gate_operation_capsule` | `capsule` and optional `expectedDigest` and `expectedReceipt` from a trusted host. Returns the same decision format as the CLI. |

Tool inputs contain data. No tool opens user-selected files, invokes
kubectl, calls another model or executes a proposal. The client can supply
arbitrary capsule objects, so an agent-generated gate result needs independent
verification. Never turn a response into a shell command.

## Protocol examples

Use one UTF-8 JSON-RPC message per line. With
[2026-07-28 discovery](https://modelcontextprotocol.io/specification/2026-07-28/server/discover),
include the protocol version and client capabilities on each request.

```json
{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}
```

Change the method to `tools/list` to read the five input schemas. For
`tools/call` add `name` and `arguments` inside `params`. Responses include
`resultType` and server metadata. Static discovery and tool listings carry
`cacheScope=public` and a five-minute TTL. Tool calls have no cache hint.
The [request metadata rules](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)
distinguish missing required fields from an unsupported protocol version.
For older clients the server also supports
the [2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
with `initialize` and `notifications/initialized`.

The server limits input lines and structured tool data to 2 MiB each and
admits 120 tool calls per rolling minute per process. There is no remote
endpoint, action executor or persistent store. Treat client transcripts as
potentially sensitive and apply host-side resource limits.
