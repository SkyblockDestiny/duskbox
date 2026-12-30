#!/usr/bin/env python3
"""Packs this folder into a signed Chrome extension:  build.py OUTPUT_FOLDER
Makes duskbox.crx and update.xml (served by server.py) and policy.json (tells Chrome to install it)."""
import hashlib, io, json, struct, subprocess, sys, time, zipfile
from pathlib import Path

FILES = ("manifest.json", "background.js", "navigate.js")


def field(number, data):
    """One length-delimited protobuf field"""
    def varint(n):
        out = b""
        while n > 127:
            out, n = out + bytes([n & 127 | 128]), n >> 7
        return out + bytes([n])
    return varint(number << 3 | 2) + varint(len(data)) + data


def build(out, url="http://127.0.0.1:8484/controller"):
    out.mkdir(parents=True, exist_ok=True)
    key = out / "key.pem"  # stays on this PC; the extension's id comes from it
    if not key.exists():
        subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, capture_output=True)
        key.chmod(0o600)
    public = subprocess.run(["openssl", "rsa", "-in", key, "-pubout", "-outform", "DER"], check=True, capture_output=True).stdout
    raw_id = hashlib.sha256(public).digest()[:16]
    ext_id = "".join(chr(ord("a") + int(c, 16)) for c in raw_id.hex())

    t = time.gmtime()
    version = f"1.{t.tm_year}.{t.tm_mon * 100 + t.tm_mday}.{t.tm_hour * 100 + t.tm_min}"  # newer build = higher version
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            data = (Path(__file__).parent / name).read_text()
            if name == "manifest.json":
                data = json.dumps({**json.loads(data), "version": version})
            z.writestr(name, data)
    archive = buf.getvalue()

    # CRX3 container: https://source.chromium.org -> components/crx_file/crx3.proto
    signed = field(1, raw_id)
    message = b"CRX3 SignedData\0" + struct.pack("<I", len(signed)) + signed + archive
    signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key], input=message, check=True, capture_output=True).stdout
    header = field(2, field(1, public) + field(2, signature)) + field(10000, signed)
    (out / "duskbox.crx").write_bytes(b"Cr24" + struct.pack("<II", 3, len(header)) + header + archive)
    (out / "update.xml").write_text(
        "<?xml version='1.0' encoding='UTF-8'?>\n<gupdate xmlns='http://www.google.com/update2/response' protocol='2.0'>"
        f"<app appid='{ext_id}'><updatecheck codebase='{url}/duskbox.crx' version='{version}'/></app></gupdate>\n")
    (out / "policy.json").write_text(json.dumps({"ExtensionSettings": {ext_id: {
        "installation_mode": "force_installed", "update_url": f"{url}/update.xml", "override_update_url": True}}}, indent=2))
    return ext_id


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
