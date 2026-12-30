"""Just enough D-Bus to hear from KWin: owns one name on the session bus and passes on the text its window script sends."""
import os, re, socket, struct, time, urllib.parse

NAME = "org.duskbox.Duskbox"
BUS = ((1, "o", "/org/freedesktop/DBus"), (6, "s", "org.freedesktop.DBus"), (2, "s", "org.freedesktop.DBus"))


def align(data, size):
    return data + b"\0" * (-len(data) % size)


def string(text):
    raw = text.encode()
    return struct.pack("<I", len(raw)) + raw + b"\0"


def message(kind, serial, fields, body=b""):
    """kind 1 is a call, 2 a reply. fields: (code, type, value), numbered as in the D-Bus specification"""
    head = b""
    for code, sig, value in fields:
        head = align(head, 8) + bytes([code, 1]) + sig.encode() + b"\0"
        if sig == "u":
            head = align(head, 4) + struct.pack("<I", value)
        elif sig == "g":
            head += bytes([len(value)]) + value.encode() + b"\0"
        else:
            head = align(head, 4) + string(value)
    return align(struct.pack("<cBBBIII", b"l", kind, 0, 1, len(body), serial, len(head)) + head, 8) + body


def exactly(f, size):
    data = f.read(size)
    if len(data) < size:
        raise ConnectionError("the session bus closed the connection")
    return data


def receive(f):
    """The next message: kind, flags, serial, fields by code, and its first argument if that is text"""
    head = exactly(f, 16)
    order = "<" if head[:1] == b"l" else ">"
    size, serial, length = struct.unpack(order + "III", head[4:])
    raw, body = exactly(f, length + -length % 8), exactly(f, size)
    fields, at = {}, 0
    while at < length:
        at += -at % 8
        code, sig = raw[at], raw[at + 2:at + 3]
        at += 4
        if sig == b"g":
            fields[code] = raw[at + 1:at + 1 + raw[at]].decode()
            at += raw[at] + 2
            continue
        at += -at % 4
        n = struct.unpack_from(order + "I", raw, at)[0]
        at += 4
        if sig in b"so":
            fields[code] = raw[at:at + n].decode()
            at += n + 1
        else:
            fields[code] = n
    text = None
    if fields.get(8, "").startswith("s"):
        n = struct.unpack_from(order + "I", body)[0]
        text = body[4:4 + n].decode()
    return head[1], head[2], serial, fields, text


def connect():
    address = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path=/run/user/{os.getuid()}/bus"
    m = re.search(r"unix:(path|abstract)=([^,;]+)", address)
    if not m:
        raise OSError(f"unknown bus address {address}")
    s = socket.socket(socket.AF_UNIX)
    try:
        s.settimeout(10)
        s.connect(("\0" if m[1] == "abstract" else "") + urllib.parse.unquote(m[2]))
        f = s.makefile("rb")
        s.sendall(b"\0AUTH EXTERNAL " + str(os.getuid()).encode().hex().encode() + b"\r\n")
        if not f.readline().startswith(b"OK"):
            raise ConnectionError("the session bus refused us")
        # 7: take the name over from an older copy, let a newer one take it, and don't queue
        s.sendall(b"BEGIN\r\n" + message(1, 1, [*BUS, (3, "s", "Hello")]) +
                  message(1, 2, [*BUS, (3, "s", "RequestName"), (8, "g", "su")], align(string(NAME), 4) + struct.pack("<I", 7)))
        s.settimeout(None)
        return s, f
    except BaseException:
        s.close()
        raise


def serve(s, f, heard):
    serial = 2
    while True:
        kind, flags, asked, fields, text = receive(f)
        if kind != 1:
            continue
        if not flags & 1 and 7 in fields:
            serial += 1
            s.sendall(message(2, serial, [(5, "u", asked), (6, "s", fields[7])]))
        if fields.get(3) == "Windows" and text is not None:
            heard(text)


def listen(heard, lost, log):
    """Forever: heard(text) for every message, lost() when the connection is gone"""
    told = False
    while True:
        try:
            s, f = connect()
            with s, f:
                told = False
                serve(s, f, heard)
        except (OSError, ValueError, IndexError, struct.error) as err:
            if not told:
                log(f"no window news from KWin: {err}")
            told = True
        lost()
        time.sleep(10)
