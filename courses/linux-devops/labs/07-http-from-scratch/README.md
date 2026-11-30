---
title: "HTTP from scratch"
slug: "07-http-from-scratch"
number: 7
afterLesson: "12-dns-http-and-tls"
summary: "Speak HTTP/1.1 by hand over a raw TCP socket, then read a small server that parses requests itself, and watch keep-alive, status codes, Content-Length and bad requests at the byte level."
estimatedMinutes: 30
status: "review"
---

## Goal

HTTP/1.1 is text over TCP. Once you have typed a request by hand, every web server, proxy and load balancer becomes easier to debug. In this lab you will:

- send a request with nothing but bash and a TCP connection;
- see the exact bytes of a request and a response, including every `\r\n`;
- send several requests over one connection (keep-alive) and see when the server closes it;
- trigger 200, 301, 400, 404 and 405 responses and read the headers that come with them;
- break the protocol three ways: a missing `Host` or `\r`, a wrong `Content-Length`, and a client that waits for a close that never comes.

The server is about 200 lines of Python on a plain socket. It binds only to `127.0.0.1` and stops by itself.

This lab goes with [DNS, HTTP and TLS](../../lessons/12-dns-http-and-tls/index.md).

## Setup

Python 3.10 or newer and bash. `curl` is optional (step 6).

```bash
cd courses/linux-devops/labs/07-http-from-scratch
python3 http_server.py --help
```

| File | What it does |
|---|---|
| `http_server.py` | HTTP/1.1 server on `127.0.0.1:18081`. Routes: `GET /`, `GET /slow` (1 s), `GET /old` (301), `POST /echo`. Logs every request with its connection number (`conn#`) and request number on that connection (`req#`). Exits after `--seconds` (default 120) |
| `raw_client.py` | Sends the exact text you give it (write `\r\n` for CRLF) over one connection, and prints each response with `\r\n` made visible |
| `demo.py` | Starts the server on a free port, runs four exchanges and prints the server log. About 1 second |

Start the server in terminal 1 and leave it running for steps 2 to 6:

```bash
python3 http_server.py
```

```text
[server] listening on http://127.0.0.1:18081/
```

## Steps

1. **Run the whole lab once.** In terminal 2 (this uses its own server on a free port, so it does not matter that terminal 1 is running):

   ```bash
   python3 demo.py
   ```

   ```text
   [server] listening on http://127.0.0.1:44743/

   ==================== one GET
   connected from 127.0.0.1:38110 to 127.0.0.1:44743
   ...
   ==================== server log
   [server] conn#1 req#1: GET / HTTP/1.1 -> 200
   [server] conn#1: client closed after 1 request(s)
   [server] conn#2 req#1: GET / HTTP/1.1 -> 200
   [server] conn#2 req#2: GET /nope HTTP/1.1 -> 404
   [server] conn#2 req#3: DELETE / HTTP/1.1 -> 405  (closing)
   [server] conn#3 req#1: POST /echo HTTP/1.1 -> 200
   [server] conn#3: client closed after 1 request(s)
   [server] conn#4: 400 (HTTP/1.1 request without a Host header)
   ```

   Steps 2 to 5 take these exchanges one at a time.

2. **Speak HTTP from bash.** Bash can open a TCP connection through the special path `/dev/tcp/HOST/PORT`. File descriptor 3 becomes the socket.

   ```bash
   exec 3<>/dev/tcp/127.0.0.1/18081
   printf 'GET / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' >&3
   cat <&3
   exec 3<&-
   ```

   ```text
   HTTP/1.1 200 OK
   Content-Type: text/plain; charset=utf-8
   Content-Length: 24
   Connection: close

   hello from a raw socket
   ```

   That is all a browser does at the HTTP layer: open a TCP connection, write a request line, headers and a blank line, then read. `exec 3<&-` closes the descriptor. `/dev/tcp` is a bash feature, not a real file, so it does not work in `sh` or `zsh`.

3. **See every byte.**

   ```bash
   python3 raw_client.py 'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n'
   ```

   ```text
   connected from 127.0.0.1:42358 to 127.0.0.1:18081

   --> request 1 (35 bytes)
       GET / HTTP/1.1\r\n
       Host: localhost\r\n
       \r\n
   <-- response 1 (128 bytes, 0 ms)
       HTTP/1.1 200 OK\r\n
       Content-Type: text/plain; charset=utf-8\r\n
       Content-Length: 24\r\n
       Connection: keep-alive\r\n
       \r\n
       hello from a raw socket

   client closed the connection
   ```

   | Part | Example | Rule |
   |---|---|---|
   | request line | `GET / HTTP/1.1` | method, target, version, separated by single spaces |
   | header | `Host: localhost` | name, colon, value. `Host` is required in HTTP/1.1 |
   | blank line | `\r\n` | ends the headers |
   | status line | `HTTP/1.1 200 OK` | version, status code, reason phrase |
   | `Content-Length` | `24` | the body is exactly this many bytes |
   | body | `hello from a raw socket` | 23 characters plus a newline = 24 bytes |

   Every line ends in CRLF (`\r\n`). `Content-Length` is how the client knows where the body ends without the server closing the connection.

4. **Reuse one connection.** Send five requests on one connection. The fourth asks the server to close.

   ```bash
   python3 raw_client.py 'GET / HTTP/1.1\r\nHost: x\r\n\r\n' \
     'GET /nope HTTP/1.1\r\nHost: x\r\n\r\n' \
     'DELETE / HTTP/1.1\r\nHost: x\r\n\r\n' \
     'GET /old HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n' \
     'GET / HTTP/1.1\r\nHost: x\r\n\r\n'
   ```

   Terminal 1 shows that all requests arrived on one connection:

   ```text
   [server] conn#2 req#1: GET / HTTP/1.1 -> 200
   [server] conn#2 req#2: GET /nope HTTP/1.1 -> 404
   [server] conn#2 req#3: DELETE / HTTP/1.1 -> 405
   [server] conn#2 req#4: GET /old HTTP/1.1 -> 301  (closing)
   ```

   And terminal 2 shows the interesting headers (shortened):

   ```text
   <-- response 3 (162 bytes, 0 ms)
       HTTP/1.1 405 Method Not Allowed\r\n
       ...
       Allow: GET, HEAD\r\n
   <-- response 4 (138 bytes, 0 ms)
       HTTP/1.1 301 Moved Permanently\r\n
       ...
       Connection: close\r\n
       Location: /\r\n
   --> request 5 (27 bytes)
   <-- server closed the connection
   ```

   In HTTP/1.1, connections are persistent by default. Reusing one saves a TCP handshake (and a TLS handshake on HTTPS) for every request. `Connection: close` ends it after the current response, so request 5 never got an answer. A 405 must say which methods *are* allowed (`Allow`). A 301 must say where to go (`Location`).

5. **Send a body, and ask for headers only.**

   ```bash
   python3 raw_client.py 'POST /echo HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n\r\nhello'
   python3 raw_client.py 'HEAD / HTTP/1.1\r\nHost: x\r\n\r\n'
   ```

   ```text
   <-- response 1 (120 bytes, 0 ms)
       HTTP/1.1 200 OK\r\n
       ...
       Content-Length: 16\r\n
       ...
       you sent: hello
   <-- response 1 (104 bytes, 0 ms)
       HTTP/1.1 200 OK\r\n
       Content-Type: text/plain; charset=utf-8\r\n
       Content-Length: 24\r\n
       Connection: keep-alive\r\n
       \r\n
   ```

   The server reads exactly `Content-Length` bytes of body. `HEAD` returns the same headers as `GET`, including the length the body *would* have, but no body.

6. **Compare with a real client (optional).**

   ```bash
   curl -sv http://127.0.0.1:18081/ 2>&1 | head -16
   ```

   ```text
   *   Trying 127.0.0.1...
   * Connected to 127.0.0.1 (127.0.0.1) port 18081 (#0)
   > GET / HTTP/1.1
   > Host: 127.0.0.1:18081
   > User-Agent: curl/7.61.1
   > Accept: */*
   >
   < HTTP/1.1 200 OK
   < Content-Type: text/plain; charset=utf-8
   < Content-Length: 24
   < Connection: keep-alive
   <
   ...
   * Connection #0 to host 127.0.0.1 left intact
   hello from a raw socket
   ```

   (Simplified. The exact lines depend on your curl version.) `>` lines are what curl sent and `<` lines are what came back: the same text you wrote by hand. "Left intact" means curl would reuse the connection for another request to the same host.

## Break it

1. **Leave out `Host`, or the `\r`.**

   ```bash
   python3 raw_client.py 'GET / HTTP/1.1\r\n\r\n'
   python3 raw_client.py 'GET / HTTP/1.1\nHost: x\n\n'
   ```

   ```text
   <-- response 1 (160 bytes, 0 ms)
       HTTP/1.1 400 Bad Request\r\n
       ...
       bad request: HTTP/1.1 request without a Host header
   <-- response 1 (164 bytes, 0 ms)
       HTTP/1.1 400 Bad Request\r\n
       ...
       bad request: request line too long or not ended by CRLF
   ```

   `Host` tells a server which of the many sites on one IP address you want. That is how virtual hosting and most reverse proxies route requests, so HTTP/1.1 requires it. This server is strict about line endings. The standard allows servers to accept a bare `\n`, and many do, but proxies that disagree about such details are the root of request smuggling bugs.

2. **Lie about `Content-Length`.**

   ```bash
   python3 raw_client.py --timeout 2 'POST /echo HTTP/1.1\r\nHost: x\r\nContent-Length: 10\r\n\r\nhello'
   ```

   ```text
   <-- no complete response within 2 s
   ```

   and in terminal 1:

   ```text
   [server] conn#6: client closed before sending the whole body (got 5 of 10 body bytes)
   ```

   The server waits for 5 more bytes that never come, and the client waits for a response. Nothing is wrong at the TCP level, so neither side sees an error until a timeout fires. A too-*short* length is worse: the leftover bytes would be read as the start of the next request on the same connection.

3. **Wait for a close that never comes.** Repeat step 2 without `Connection: close`:

   ```bash
   exec 3<>/dev/tcp/127.0.0.1/18081
   printf 'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n' >&3
   time cat <&3
   exec 3<&-
   ```

   ```text
   HTTP/1.1 200 OK
   ...
   hello from a raw socket

   real	0m5.005s
   ```

   The response arrives at once, but `cat` reads until end of file, which only comes when the server closes the idle connection 5 seconds later. A client that "reads everything until close" hangs on a keep-alive connection. HTTP clients use `Content-Length` (or chunked encoding) to know when a response is complete. (On macOS, `time` output looks slightly different.)

## Questions

1. Why does HTTP/1.1 need `Content-Length` (or chunked encoding) when HTTP/1.0 servers could simply close the connection after each response?
2. In step 4, why did request 5 get no response?
3. Send `GET /slow` and then `GET /` on one connection with `raw_client.py`. How long does the second request take, and why?
4. A load balancer returns 400 for requests from one old client library, but the backend accepts the same requests when called directly. What would you compare first?
5. What does a `405` tell a client that a `404` does not?

## Solution notes

1. With keep-alive the connection stays open after a response, so "read until close" no longer marks the end of the body. The client needs to know the length up front (`Content-Length`) or to read the body in self-describing chunks (`Transfer-Encoding: chunked`) when the server does not know the length in advance.
2. Request 4 carried `Connection: close`. The server sent response 4 with `Connection: close` and then closed the TCP connection. Request 5 was written to a socket the server had already closed, and the client read end of file. Real clients detect this and retry on a new connection, but only for requests that are safe to repeat.
3. About 1 second for `/slow`, then the second response arrives straight after it. In HTTP/1.1, responses on one connection come back in order, so a slow response blocks every response behind it. This is **head-of-line blocking**. Browsers work around it by opening several connections per host. HTTP/2 fixes it at the HTTP layer by multiplexing many streams over one connection.
4. The raw bytes. Capture a request from the old library and compare line endings, the `Host` header, header folding or whitespace before a colon, duplicate `Content-Length` headers, and the HTTP version. Proxies are often stricter than application servers, which is good, because disagreements between them enable request smuggling.
5. A 405 says the resource exists but this method is not supported on it. It must include an `Allow` header listing the methods that are. A 404 says there is no resource at that path at all.

Further reading:

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110): methods, status codes, `Host`, `Allow` and `Location`.
- [RFC 9112: HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112): message syntax, CRLF, `Content-Length`, chunked encoding and persistent connections.
- [Bash Reference Manual: Redirections](https://www.gnu.org/software/bash/manual/html_node/Redirections.html): `/dev/tcp/host/port`.
- [MDN: HTTP](https://developer.mozilla.org/en-US/docs/Web/HTTP): readable reference pages for every header and status code.
