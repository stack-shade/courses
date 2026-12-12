<!-- layout: title -->
# Data and Wire Formats
## JSON, HTTP, and API contracts

**Lesson 1 · 25 minutes**

- Read JSON values and structures
- Separate parsing from validation
- Understand HTTP representation headers

???
This lesson follows data from a program, into JSON, across HTTP, and back into a receiving program. Keeping those boundaries separate makes API problems easier to diagnose. You will finish by tracing a request and identifying which layer needs attention.

---

<!-- layout: statement -->
# One exchange, several boundaries

```mermaid
flowchart LR
    A["Program values"] -->|"serialize"| B["JSON text"]
    B -->|"HTTP carries representation"| C["Request or response"]
    C -->|"parse"| D["Program values"]
    D -->|"validate against contract"| E["Accept or reject"]


**HTTP carries a representation. JSON describes one possible body format. The API contract defines application-specific rules.**

???
A program starts with values in its own types, and a serializer converts them to JSON text. HTTP carries that representation, and the receiver parses it into program values. Validation then checks whether those values meet the endpoint’s contract; valid JSON alone does not guarantee that they do.
```

---

<!-- layout: statement -->
# Read JSON from the outside in

| Value | Example | What to notice |
|---|---|---|
| String | `"Mina"` | Double quotes |
| Number, boolean, null | `42`, `true`, `null` | JSON uses lowercase `true`, `false`, and `null` |
| Object | `{"name":"Mina"}` | String names map to values |
| Array | `["api","json"]` | Ordered sequence of values |


{"name":"Mina","active":true,"tags":["api","json"],"middleName":null}


**No comments, trailing commas, single-quoted strings, `undefined`, `NaN`, or `Infinity`.**

???
JSON has six kinds of value: objects, arrays, strings, numbers, booleans, and null. Objects hold name-value pairs, while arrays hold ordered values and can be nested inside objects. A JSON document can have any JSON value at its top level, although an API contract may require an object. Treat object names as unique, and use an array when order carries meaning.

---

<!-- layout: statement -->
# Parsing is not validation

- **Serialize:** program data → JSON text
- **Parse:** JSON text → program data
- **Validate:** parsed values → contract rules

`{"active":"yes"}` is valid JSON, but may violate a contract requiring a boolean.

`[]` is valid JSON, but may violate an endpoint requiring an object.

**A successful parse proves syntax—not field types, business rules, or permission.**

???
Serialization and parsing move between program values and a text representation. Validation is a separate step that checks the parsed result against requirements such as required fields and field types. The contract must decide matters like optional fields, extra fields, and whether null is allowed.

---

<!-- layout: statement -->
# Parse, validate, serialize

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


Run: `python3 profile.py`

???
This runnable example uses Python’s standard library to parse JSON, validate a simple profile contract, and serialize the data again. The exact-key check is a policy choice: another API might allow extra fields or make fields optional. The exact boolean type check matters in Python because booleans are a subtype of integers.
```

---

<!-- layout: statement -->
# Headers describe the representation

- **`Content-Type`** describes the media type of this message’s body, such as `application/json`.
- **`Accept`** communicates which response media types the client can handle.
- **`Content-Encoding`** describes a content coding, such as compression; it does not name the underlying format.
- JSON exchanged between systems uses UTF-8. Character encoding and content coding are different concerns.

**Request and response bodies have their own `Content-Type`.**

???
Content-Type describes the representation being sent in the current message, while Accept expresses which response media types the client can handle. Those headers have different roles even when both mention application/json. Content-Encoding describes a transformation such as compression, not the data format; do not confuse it with character encoding. RFC 8259 specifies UTF-8 for JSON exchanged between systems.

---

<!-- layout: statement -->
# Worked example: create a profile

The endpoint contract in this example requires a string `name` and boolean `active`.

http
POST /v1/profiles HTTP/1.1
Host: api.example.test
Content-Type: application/json
Accept: application/json

{"name":"Mina","active":true}


Assuming this API returns `201 Created` and JSON on success:

http
HTTP/1.1 201 Created
Content-Type: application/json

{"id":"p-104","name":"Mina","active":true}


???
The client serializes its program values into the JSON request body, and Content-Type identifies that body as JSON. Accept communicates the response media type the client can handle. For this example only, assume the endpoint returns 201 Created and a JSON response; those are stated contract assumptions, not universal defaults. The server’s response contract can include an id that was not in the request.

---

<!-- layout: statement -->
# Diagnose the layer, not just the symptom

1. **Malformed JSON:** `{name:"Mina"}` fails parsing; JSON property names need double quotes.
2. **Wrong type:** `{"active":"true"}` parses, but a boolean contract rejects the string.
3. **Wrong shape:** `[]` parses, but an object-only endpoint rejects the array.
4. **Wrong metadata:** a JSON body labeled `text/plain` has conflicting representation metadata.

**Check syntax → parsed shape and types → contract rules → HTTP metadata.**

???
These examples fail at different boundaries, so they need different fixes. A missing quote is a syntax problem, while a string in place of a boolean is a contract problem after parsing. A mismatched Content-Type is an HTTP metadata issue and is not fixed by changing a field’s type. Checking the stages in order helps avoid treating one kind of error as another.

---

<!-- layout: statement -->
# Trade-offs, mistakes, and practice

- JSON’s number type may not preserve very large or precise values consistently across clients; consider strings for exact-digit identifiers.
- Missing and `null` are distinct unless the contract says otherwise.
- Do not rely on object order, duplicate names, or guessed behavior for extra fields.
- Practice: Is `{"items":[1,2,]}` valid JSON? What rule would reject `{"tags":["api",7]}`?
- Practice: Decide whether `middleName` may be missing, `null`, both, or neither—and state the contract rule.

???
JSON is broadly supported, but its small type system leaves important details to the API contract. In particular, contracts should define how they treat absent fields, null values, extra fields, and numeric ranges. Try the practice prompts by identifying whether each issue is syntax, shape, type, or a contract decision.

---

<!-- layout: recap -->
# Keep the layers distinct

- **JSON** defines values and syntax.
- **Serialization and parsing** convert between program values and JSON text.
- **Validation** checks parsed values against an API contract.
- **HTTP headers** describe representations and preferences: `Content-Type`, `Accept`, and `Content-Encoding` each have a different role.

**Next step:** inspect a request body, identify its JSON structure, then explain its headers and contract checks.

???
The key idea is to debug each layer separately. JSON syntax does not define business rules, and HTTP is not itself JSON. When you inspect an API exchange, identify the representation, its metadata, the parsed values, and the contract requirements before deciding what failed.
