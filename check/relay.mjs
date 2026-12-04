/**
 * Stand between a sample and aimock, to make up for two differences.
 *
 * - The AWS SDK for JavaScript calls Bedrock's streaming APIs over HTTP/2,
 *   and aimock serves HTTP/1.1, so the relay takes both.
 * - aimock 1.49.0 opens a text block of ConverseStream with an empty `start`,
 *   which botocore rejects, so the relay drops those frames. When aimock
 *   leaves `start` out or fills it, this is no longer needed.
 *
 * Usage: node check/relay.mjs PORT AIMOCK_PORT
 */

import { Buffer } from "node:buffer";
import http from "node:http";
import http2 from "node:http2";
import net from "node:net";

const [port, upstream] = process.argv.slice(2).map(Number);
const HTTP2_PREFACE = "PRI * HTTP/2.0";
const SKIPPED_HEADERS = new Set([
  "connection",
  "content-length",
  "keep-alive",
  "transfer-encoding",
]);

/** Give the `:event-type` header of an event stream message. */
function eventType(headers) {
  let i = 0;
  while (i < headers.length) {
    const nameLength = headers.readUInt8(i);
    const name = headers.toString("utf8", i + 1, i + 1 + nameLength);
    i += 1 + nameLength;
    if (headers.readUInt8(i) !== 7) return undefined;
    const valueLength = headers.readUInt16BE(i + 1);
    const value = headers.toString("utf8", i + 3, i + 3 + valueLength);
    i += 3 + valueLength;
    if (name === ":event-type") return value;
  }
  return undefined;
}

/** Drop the messages that open a block with an empty `start`. */
function dropEmptyStarts(body) {
  const kept = [];
  let i = 0;
  while (i + 12 <= body.length) {
    const total = body.readUInt32BE(i);
    const headersLength = body.readUInt32BE(i + 4);
    const message = body.subarray(i, i + total);
    const headers = message.subarray(12, 12 + headersLength);
    const payload = message.subarray(12 + headersLength, total - 4);
    const empty =
      eventType(headers) === "contentBlockStart" &&
      JSON.stringify(JSON.parse(payload.toString() || "{}").start) === "{}";
    if (!empty) kept.push(message);
    i += total;
  }
  return Buffer.concat([...kept, body.subarray(i)]);
}

async function relay(request, response) {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const headers = Object.fromEntries(
    Object.entries(request.headers).filter(([name]) => !name.startsWith(":")),
  );
  const forwarded = http.request(
    {
      host: "127.0.0.1",
      port: upstream,
      method: request.method,
      path: request.url,
      headers,
    },
    async (answer) => {
      const parts = [];
      for await (const part of answer) parts.push(part);
      let body = Buffer.concat(parts);
      if ((answer.headers["content-type"] ?? "").includes("eventstream")) {
        body = dropEmptyStarts(body);
      }
      const kept = Object.entries(answer.headers).filter(
        ([name]) => !SKIPPED_HEADERS.has(name),
      );
      response.writeHead(answer.statusCode, {
        ...Object.fromEntries(kept),
        "content-length": body.length,
      });
      response.end(body);
    },
  );
  forwarded.end(Buffer.concat(chunks));
}

/** Listen for one protocol on a port of the system's choice. */
function listen(server) {
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => resolve(server.address().port));
  });
}

// One port takes both protocols: a connection goes to the server for the one
// it opens with. The HTTP/2 server reads the socket below its stream, so it
// is given a connection of its own instead of this one.
const http1Port = await listen(http.createServer(relay));
const http2Port = await listen(http2.createServer(relay));

net
  .createServer((socket) => {
    socket.once("data", (head) => {
      const inner = net.connect(
        head.toString("latin1").startsWith(HTTP2_PREFACE)
          ? http2Port
          : http1Port,
        "127.0.0.1",
      );
      inner.write(head);
      socket.pipe(inner).pipe(socket);
      socket.on("error", () => inner.destroy());
      inner.on("error", () => socket.destroy());
    });
  })
  .listen(port, "127.0.0.1");
