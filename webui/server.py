#!/usr/bin/env python3
"""Cloud Phone web UI: noVNC viewer + Android control API.

Serves the noVNC assets, proxies the VNC websocket to the emulator
container, and exposes a small API that drives Android through adb.
"""
import asyncio
import base64
import hashlib
import mimetypes
import os
import struct
import urllib.parse

WEBROOT = "/usr/share/novnc"
VNC_HOST = os.environ.get("VNC_HOST", "cloud-phone")
VNC_PORT = int(os.environ.get("VNC_PORT", "6080"))
ADB_SOCKET = os.environ.get("ADB_SERVER_SOCKET", "tcp:cloud-phone:5038")

KEYCODES = {
    "back": "4",
    "home": "3",
    "recents": "187",
    "power": "26",
    "volup": "24",
    "voldown": "25",
    "menu": "82",
    "enter": "66",
}

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def http_response(writer, status, body=b"", content_type="text/plain", extra=""):
    reason = {200: "OK", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}.get(status, "OK")
    headers = [
        f"HTTP/1.1 {status} {reason}",
        f"Content-Type: {content_type}",
        f"Content-Length: {len(body)}",
        "Connection: close",
        "Cache-Control: no-store",
    ]
    if extra:
        headers.append(extra)
    writer.write(("\r\n".join(headers) + "\r\n\r\n").encode() + body)


async def serve_static(writer, path):
    if path == "/":
        path = "/index.html"
    rel = os.path.normpath(urllib.parse.unquote(path)).lstrip("/")
    full = os.path.realpath(os.path.join(WEBROOT, rel))
    if not full.startswith(os.path.realpath(WEBROOT) + os.sep) and full != os.path.realpath(WEBROOT):
        http_response(writer, 404, b"not found")
        return
    if not os.path.isfile(full):
        http_response(writer, 404, b"not found")
        return
    ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
    with open(full, "rb") as f:
        body = f.read()
    http_response(writer, 200, body, ctype)


async def run_adb(args):
    env = dict(os.environ)
    env["ADB_SERVER_SOCKET"] = ADB_SOCKET
    proc = await asyncio.create_subprocess_exec(
        "adb", *args,
        env=env,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    return await proc.wait()


async def serve_api(writer, path, qs):
    ok = False
    if path == "/api/key":
        code = KEYCODES.get((qs.get("k") or [""])[0])
        if code:
            ok = (await run_adb(["shell", "input", "keyevent", code])) == 0
    elif path == "/api/text":
        text = (qs.get("t") or [""])[0]
        if text:
            # `input text` treats %s as a space and spaces as argument separators
            payload = text.replace("%", "%25").replace(" ", "%s")
            ok = (await run_adb(["shell", "input", "text", payload])) == 0
    body = b'{"ok": true}' if ok else b'{"ok": false}'
    http_response(writer, 200 if ok else 400, body, "application/json")


def ws_encode(data):
    header = bytearray([0x82])  # FIN + binary
    n = len(data)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header += struct.pack(">H", n)
    else:
        header.append(127)
        header += struct.pack(">Q", n)
    return bytes(header) + data


async def ws_read_message(reader):
    chunks = []
    while True:
        hdr = await reader.readexactly(2)
        fin = hdr[0] & 0x80
        opcode = hdr[0] & 0x0F
        masked = hdr[1] & 0x80
        length = hdr[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", await reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", await reader.readexactly(8))[0]
        mask = await reader.readexactly(4) if masked else b""
        payload = await reader.readexactly(length)
        if masked:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        if opcode == 0x8:  # close
            return None
        if opcode in (0x9, 0xA):  # ping/pong
            continue
        chunks.append(payload)
        if fin:
            return b"".join(chunks)


async def ws_proxy(reader, writer, headers):
    key = headers.get("sec-websocket-key", "")
    accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    writer.write(
        (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        ).encode()
    )
    await writer.drain()
    peer = writer.get_extra_info("peername")
    print(f"ws connect from {peer}", flush=True)
    try:
        vnc_reader, vnc_writer = await asyncio.open_connection(VNC_HOST, VNC_PORT)
    except Exception as exc:
        print(f"ws proxy: cannot reach {VNC_HOST}:{VNC_PORT}: {exc}", flush=True)
        writer.close()
        return

    async def client_to_vnc():
        while True:
            data = await ws_read_message(reader)
            if data is None:
                print(f"client closed ws for {peer}", flush=True)
                break
            vnc_writer.write(data)
            await vnc_writer.drain()
        vnc_writer.close()

    async def vnc_to_client():
        try:
            while True:
                data = await vnc_reader.read(65536)
                if not data:
                    print(f"vnc server closed for {peer}", flush=True)
                    break
                writer.write(ws_encode(data))
                await writer.drain()
        finally:
            writer.close()

    await asyncio.gather(client_to_vnc(), vnc_to_client(), return_exceptions=True)
    print(f"ws closed for {peer}", flush=True)


async def handle(reader, writer):
    try:
        request_line = await reader.readline()
        if not request_line:
            return
        parts = request_line.decode(errors="replace").split()
        if len(parts) < 2:
            return
        method, target = parts[0], parts[1]
        headers = {}
        while True:
            line = await reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
            k, _, v = line.decode(errors="replace").partition(":")
            headers[k.strip().lower()] = v.strip()

        parsed = urllib.parse.urlparse(target)
        qs = urllib.parse.parse_qs(parsed.query)

        if headers.get("upgrade", "").lower() == "websocket":
            await ws_proxy(reader, writer, headers)
        elif parsed.path.startswith("/api/"):
            await serve_api(writer, parsed.path, qs)
        else:
            await serve_static(writer, parsed.path)
        await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass


async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", 8000)
    print("Cloud Phone web UI listening on :8000", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
