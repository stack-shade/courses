---
title: "Data and Wire Formats"
slug: "01-data-and-wire-formats"
number: 1
module: "data-and-wire-formats"
summary: "Learn how JSON represents data, how applications serialize and validate it, and how HTTP headers describe the representation sent over the wire."
objectives:
  - "Identify JSON values, objects, and arrays, and read their structure."
  - "Distinguish parsing, serialization, and application-level validation."
  - "Explain how Content-Type, Accept, and Content-Encoding describe HTTP representations."
  - "Recognize common encoding and format errors in API exchanges."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "JSON Data Interchange Format, RFC 8259"
    url: "https://www.rfc-editor.org/rfc/rfc8259"
  - title: "HTTP Semantics, RFC 9110"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "MDN HTTP Overview"
    url: "https://developer.mozilla.org/en-US/docs/Web/HTTP/Overview"
---


## Why this matters

Imagine a profile form sends a user’s name to an API. The screen shows “Mina,” but the server reports that the request body is invalid. The problem might be as small as sending `active: True` instead of JSON’s lowercase `true`. Or the body could be valid JSON but have the wrong shape: the API expects an object, while the client sent an array. A third possibility is that the body is fine, but the request does not identify it as JSON.

These are different problems, and fixing them requires knowing where data is represented and how it is described in transit. JSON defines a syntax for data. HTTP carries representations and uses headers to describe them. An API contract adds rules about which valid JSON structures the application accepts.

This lesson connects those layers. You will learn to read JSON, understand the conversion between program values and JSON text, and inspect HTTP headers without assuming that valid syntax guarantees valid application data.

## Mental model

Think of an API exchange as a series of boundaries:

1. Your program holds data in its own types.
2. A serializer converts that data into a text representation such as JSON.
3. HTTP carries the representation in a request or response.
4. The receiving program parses the text and checks whether the result meets its contract.

The return path works in the opposite direction. HTTP is not itself JSON, and JSON does not define what an API endpoint means. HTTP describes the exchange; JSON describes one possible representation of its body; the contract describes the application-specific rules.

```mermaid
flowchart LR
    A["Program values"] -->|"serialize"| B["JSON text"]
    B -->|"HTTP carries representation"| C["Request or response"]
    C -->|"parse"| D["Program values"]
    D -->|"validate against contract"| E["Accept or reject"]
```

For example, JSON can say that `"active"` has the value `true`. It cannot tell us whether that field is required, whether `false` is allowed, or what the API should do with it. Those rules belong to the API contract.

## JSON values, objects, and arrays

JSON has six kinds of value: object, array, string, number, `true`, `false`, and `null`. The last three are primitive values; object and array values can contain other JSON values. A JSON document can have any JSON value at its top level, though many API contracts expect a top-level object.

An object is a collection of name-value pairs. Names are strings in double quotes, followed by a colon and a value. An array is an ordered sequence of values inside square brackets. Commas separate entries; a trailing comma is not valid JSON.

| JSON example | Meaning | Common program equivalent |
| --- | --- | --- |
| `"Mina"` | String | String |
| `42` | Number | Numeric value |
| `true` | Boolean | Boolean |
| `null` | No JSON value | Often a null-like value |
| `{"name":"Mina"}` | Object with a string key | Map, dictionary, or object |
| `["api","json"]` | Ordered array | List or array |

Here is a small object with an array nested inside it:

```json
{
  "name": "Mina",
  "active": true,
  "tags": ["api", "json"],
  "middleName": null
}
```

JSON syntax is deliberately narrower than JavaScript or many programming languages. Strings use double quotes, not single quotes. Boolean values are lowercase. JSON has no comments, `undefined`, `NaN`, or `Infinity`. A JavaScript object literal can therefore look close to JSON while still being invalid JSON.

An object’s member names should be unique. When names are duplicated, implementations can handle them differently, so an API should not depend on which value “wins.” Object member order is not a reliable way to express meaning either. Arrays, by contrast, are ordered. If order matters, use an array.

Strings may contain Unicode text. A character can appear directly or be represented with an escape such as `\u00e9`; these are two ways to express text in JSON, not different field types. Escaping is also used for quotation marks and control characters.

```mermaid
flowchart TD
    O["Object"] --> P1["name: string"]
    O --> P2["active: boolean"]
    O --> P3["tags: array"]
    P3 --> A1["string"]
    P3 --> A2["string"]
    O --> P4["middleName: null"]
```

This animation traces the same structure from the outside inward:

```json
{
  "type": "stackshade.animation",
  "frames": [
    {"title": "Start at the root", "body": "The full JSON value is an object."},
    {"title": "Read each member", "body": "Names map to values: name, active, tags, and middleName."},
    {"title": "Follow the array", "body": "The tags value is an ordered array containing two strings."}
  ]
}
```

## Serialization and validation

Serialization is the process of turning program data into a representation such as JSON text. Parsing turns JSON text back into program data. These operations are not the same as validation. Parsing answers, “Is this text valid JSON?” Validation answers, “Does this parsed value meet the rules I need?”

For example, `{"active":"yes"}` is valid JSON: it is an object with a string value. If an API contract requires `active` to be a boolean, the object is not valid for that contract. Likewise, `[]` is valid JSON, but it may be the wrong top-level type for an endpoint that requires an object.

The following runnable Python example uses only the standard library. It parses JSON, checks a simple contract, and serializes the result again:

```python
import json

wire = '{"name":"Mina","active":true,"tags":["api","json"]}'
data = json.loads(wire)

def valid_profile(value):
    return (
        isinstance(value, dict)
        and set(value) == {"name", "active", "tags"}
        and type(value["name"]) is str
        and type(value["active"]) is bool
        and type(value["tags"]) is list
        and all(type(tag) is str for tag in value["tags"])
    )

print(valid_profile(data))
print(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
```

Run it with `python3 profile.py` after saving the code as `profile.py`. Expected output:

```text
True
{"name":"Mina","active":true,"tags":["api","json"]}
```

The validator uses exact key equality, so it rejects both missing fields and extra fields. That is a policy choice, not a universal requirement. A different contract might allow additional fields or make some fields optional. The validator also uses `type(value) is bool` because in Python, booleans are a subtype of integers; an integer-only check can accidentally accept `True` as a number.

Serializers have options that affect the output text, such as whitespace or escaping. Whitespace outside strings is usually not meaningful to JSON parsing, so compact and pretty-printed forms can represent the same value. Do not assume that serialization preserves every detail of the original text, such as spacing or object member order. If exact text matters for a separate purpose, treat it as text rather than as a parsed JSON object.

A successful parse is only a syntax result. It does not prove that a number is in a useful range, that a string is a valid email address, or that a user is permitted to perform an action. Those checks require explicit application rules.

## Headers, content types, and encoding

HTTP messages carry metadata in headers as well as a body. The body contains a representation; headers help the recipient interpret it. For JSON, the usual media type is `application/json`. A request’s `Content-Type` says what the sender has placed in its body. `Accept` expresses which response media types the client can handle. They describe different directions: the representation being sent versus the representation preferred in the response.

`Content-Encoding` is different again. It describes a content coding applied to the representation, such as compression. It does not name the underlying data format. A compressed JSON representation is still JSON after the content coding is decoded. Do not confuse this with character encoding, which concerns how text is represented as bytes.

RFC 8259 specifies UTF-8 for JSON exchanged between systems. The JSON media type does not define a `charset` parameter, so clients should not rely on adding one to select a different encoding. Unicode characters may be written directly in JSON text or represented with JSON escapes. Either way, the receiver must interpret the text consistently.

Header names are case-insensitive in HTTP, but that does not make header values interchangeable. `Content-Type: application/json` and `Accept: application/json` have different roles. HTTP implementations may also handle protocol details differently across versions; do not assume every HTTP message appears on the wire as a simple block of readable text.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: Request body with Content-Type
    Note over C,S: Accept describes the response types the client can handle
    S-->>C: Response body with its own Content-Type
```

This animation highlights the direction of the two headers:

```json
{
  "type": "stackshade.animation",
  "frames": [
    {"title": "Client sends data", "body": "Content-Type describes the request representation."},
    {"title": "Client states a preference", "body": "Accept describes response media types the client can handle."},
    {"title": "Server responds", "body": "The response has its own Content-Type describing its body."}
  ]
}
```

## Worked example

Suppose a client creates a profile, and the API contract requires an object with a string `name` and a boolean `active`. Assume this endpoint’s contract says that a successful creation returns `201 Created` and a JSON response body. These are assumptions for this example, not defaults for every API.

First, the client builds a program value:

```text
name   = "Mina"
active = true
```

Next, it serializes the value as JSON. The JSON text is:

```json
{"name":"Mina","active":true}
```

The request can be represented like this in an HTTP/1.1-style example:

```http
POST /v1/profiles HTTP/1.1
Host: api.example.test
Content-Type: application/json
Accept: application/json

{"name":"Mina","active":true}
```

This is an illustrative exchange, not a complete prescription for constructing every HTTP message. A real HTTP client handles protocol framing and other transport details. The key points are that the body is JSON text, `Content-Type` identifies the request representation, and `Accept` tells the server which response representation the client can handle.

The server proceeds in stages:

1. It reads the request body according to the HTTP message framing.
2. It interprets the body using the declared media type and JSON rules.
3. It parses the JSON text into values: an object with a string and a boolean.
4. It validates the object against the endpoint contract.
5. If the operation succeeds, it constructs a response.

A possible response, given our stated assumptions, is:

```http
HTTP/1.1 201 Created
Content-Type: application/json

{"id":"p-104","name":"Mina","active":true}
```

The response body has an `id` not present in the request. That is not a contradiction: the server can add data when constructing its response, if the contract allows it. The client must parse the response and validate it against the response contract, which may differ from the request contract.

The full path is:

```mermaid
flowchart LR
    A["Client value"] --> B["Serialize to JSON"]
    B --> C["HTTP request with headers"]
    C --> D["Parse request body"]
    D --> E["Validate request contract"]
    E --> F["Create response representation"]
    F --> G["HTTP response with Content-Type"]
    G --> H["Client parses and validates"]
```

If the body were `{"name":"Mina","active":"true"}`, parsing would still succeed, but contract validation would fail because `"true"` is a string. If the body were `{name:"Mina"}`, JSON parsing would fail because the property name lacks double quotes. If the body were valid JSON but the request said `Content-Type: text/plain`, the metadata would conflict with the intended representation. These failures occur at different stages, so identifying the stage helps locate the fix.

## Trade-offs and failure modes

JSON is easy to inspect and supported by a wide range of languages, but its small type system means contracts must provide important details. JSON has one general number type; it does not distinguish integers from decimals in the way some programming languages do. Very large or precise numbers can also be handled differently by clients. For identifiers that must preserve exact digits across varied clients, a string can be a safer contract choice than a number.

Optional fields and `null` also require deliberate rules. A missing field is not the same thing as a field whose value is `null`. A contract might treat them differently, or forbid one of them. Do not infer a default when a field is absent unless the contract defines one.

Parsing libraries can differ in the limits they impose and in their handling of unusual inputs. Duplicate object names and numbers outside an implementation’s useful range are examples to consider. For external input, use a parser appropriate to the task and apply explicit validation after parsing. For text produced by a serializer, use settings that avoid emitting values outside the JSON format supported by your contract.

A useful debugging sequence is to check the body’s syntax, then its parsed shape and types, then its business rules, and finally its HTTP metadata. This prevents a content-type fix from being mistaken for a solution to an invalid field, or a schema change from hiding a malformed body.

## Common mistakes

- **Using language literals as JSON.** Python’s `True` and `None`, or JavaScript’s `undefined`, are not JSON values. Use `true`, `null`, and the JSON types.
- **Treating valid JSON as valid API input.** A parsed object can still have the wrong fields or types.
- **Confusing `Content-Type` and `Accept`.** One describes the representation being sent; the other communicates acceptable response media types.
- **Treating `null` as a missing field.** They are distinct inputs unless the contract says otherwise.
- **Assuming encoding and compression are the same.** Character encoding represents text as bytes; content coding transforms a representation, for example by compression.
- **Relying on object order or duplicate names.** Use arrays when ordering carries meaning, and ensure object names are unique.
- **Guessing what an API does with extra fields.** Whether they are accepted, ignored, or rejected is a contract decision.

## In an interview

A clear answer to “What happens when an API sends JSON?” separates the layers: the sender serializes program data into JSON text; HTTP carries that representation and uses headers such as `Content-Type` to describe it; the receiver parses the text and validates the resulting values against the API contract. Mentioning that parsing is not validation shows that you understand where syntax checks end and application rules begin.

If asked how `Content-Type` differs from `Accept`, describe the direction of each. `Content-Type` describes the current message body. `Accept` expresses the sender’s preference for response media types. Avoid saying that either header guarantees the server will accept or return a particular format; the actual exchange depends on the API and its behavior.

## Practice

1. Is `{"items":[1,2,]}` valid JSON? Explain the syntax issue.
2. Is `{"active":"false"}` valid JSON? What extra information would you need to decide whether it is valid input for an endpoint?
3. An HTTP request body is JSON, but its `Content-Type` says `text/plain`. Which layer should you inspect, and why?
4. Decide whether a profile contract should allow missing `middleName`, explicit `null`, both, or neither. Write the rule in one sentence.
5. In the worked example, change `tags` to `["api", 7]`. Parsing still succeeds. What validation rule would reject it?

For an extra check, change the Python example’s `active` value to the string `"true"` and run it. Then change it to the boolean `true`. Compare the validator results and serialized output.

## Recap

JSON defines values and syntax; it does not define an API’s business rules. Serialization turns program data into JSON text, while parsing turns JSON text back into program values. Validation checks those values against a contract. HTTP headers describe the representation and message preferences: `Content-Type` identifies the body’s media type, `Accept` concerns acceptable response types, and `Content-Encoding` concerns a content coding. Debug each layer separately, and make assumptions about fields, types, and responses explicit.

## Further reading

- [RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259) — JSON syntax, encoding, and interoperability considerations.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) — HTTP representation metadata and semantics, including content negotiation.
- [Python `json` module documentation](https://docs.python.org/3/library/json.html) — Parsing and serialization functions used in the runnable example.
- [IANA Media Types registry: `application/json`](https://www.iana.org/assignments/media-types/application/json) — Registration information for the JSON media type.
