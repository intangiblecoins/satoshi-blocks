"""Small Bitcoin helpers shared by the tools in this repository. Python 3.9+ standard library only."""
import gzip
import hashlib
import io

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
P = 2**256 - 2**32 - 977                      # the secp256k1 field prime

# ── RIPEMD-160 (pure Python: many OpenSSL 3 builds no longer ship it) ────────────────────────────────────────────────
_R1 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 7, 4, 13, 1, 10, 6, 15, 3, 12, 0, 9, 5, 2, 14, 11, 8,
       3, 10, 14, 4, 9, 15, 8, 1, 2, 7, 0, 6, 13, 11, 5, 12, 1, 9, 11, 10, 0, 8, 12, 4, 13, 3, 7, 15, 14, 5, 6, 2,
       4, 0, 5, 9, 7, 12, 2, 10, 14, 1, 3, 8, 11, 6, 15, 13]
_R2 = [5, 14, 7, 0, 9, 2, 11, 4, 13, 6, 15, 8, 1, 10, 3, 12, 6, 11, 3, 7, 0, 13, 5, 10, 14, 15, 8, 12, 4, 9, 1, 2,
       15, 5, 1, 3, 7, 14, 6, 9, 11, 8, 12, 2, 10, 0, 4, 13, 8, 6, 4, 1, 3, 11, 15, 0, 5, 12, 2, 13, 9, 7, 10, 14,
       12, 15, 10, 4, 1, 5, 8, 7, 6, 2, 13, 14, 0, 3, 9, 11]
_S1 = [11, 14, 15, 12, 5, 8, 7, 9, 11, 13, 14, 15, 6, 7, 9, 8, 7, 6, 8, 13, 11, 9, 7, 15, 7, 12, 15, 9, 11, 7, 13, 12,
       11, 13, 6, 7, 14, 9, 13, 15, 14, 8, 13, 6, 5, 12, 7, 5, 11, 12, 14, 15, 14, 15, 9, 8, 9, 14, 5, 6, 8, 6, 5, 12,
       9, 15, 5, 11, 6, 8, 13, 12, 5, 12, 13, 14, 11, 8, 5, 6]
_S2 = [8, 9, 9, 11, 13, 15, 15, 5, 7, 7, 8, 11, 14, 14, 12, 6, 9, 13, 15, 7, 12, 8, 9, 11, 7, 7, 12, 7, 6, 15, 13, 11,
       9, 7, 15, 11, 8, 6, 6, 14, 12, 13, 5, 14, 13, 13, 7, 5, 15, 5, 8, 11, 14, 14, 6, 14, 6, 9, 12, 9, 12, 5, 15, 8,
       8, 5, 12, 9, 12, 5, 14, 6, 8, 13, 6, 5, 15, 13, 11, 11]
_K1 = [0x00000000, 0x5A827999, 0x6ED9EBA1, 0x8F1BBCDC, 0xA953FD4E]
_K2 = [0x50A28BE6, 0x5C4DD124, 0x6D703EF3, 0x7A6D76E9, 0x00000000]
_M = 0xFFFFFFFF


def _rol(x, n):
    return ((x << n) | (x >> (32 - n))) & _M


def _f(j, x, y, z):
    if j < 16:
        return x ^ y ^ z
    if j < 32:
        return (x & y) | (~x & _M & z)
    if j < 48:
        return (x | (~y & _M)) ^ z
    if j < 64:
        return (x & z) | (y & (~z & _M))
    return x ^ (y | (~z & _M))


def ripemd160(data: bytes) -> bytes:
    h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
    msg = data + b"\x80" + b"\x00" * ((55 - len(data)) % 64) + (8 * len(data)).to_bytes(8, "little")
    for off in range(0, len(msg), 64):
        x = [int.from_bytes(msg[off + 4 * i:off + 4 * i + 4], "little") for i in range(16)]
        al, bl, cl, dl, el = h
        ar, br, cr, dr, er = h
        for j in range(80):
            t = (_rol((al + _f(j, bl, cl, dl) + x[_R1[j]] + _K1[j // 16]) & _M, _S1[j]) + el) & _M
            al, el, dl, cl, bl = el, dl, _rol(cl, 10), bl, t
            t = (_rol((ar + _f(79 - j, br, cr, dr) + x[_R2[j]] + _K2[j // 16]) & _M, _S2[j]) + er) & _M
            ar, er, dr, cr, br = er, dr, _rol(cr, 10), br, t
        t = (h[1] + cl + dr) & _M
        h[1] = (h[2] + dl + er) & _M
        h[2] = (h[3] + el + ar) & _M
        h[3] = (h[4] + al + br) & _M
        h[4] = (h[0] + bl + cr) & _M
        h[0] = t
    return b"".join(v.to_bytes(4, "little") for v in h)


def hash160(b: bytes) -> bytes:
    return ripemd160(hashlib.sha256(b).digest())


def base58check(payload: bytes) -> str:
    raw = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\x00"))) + out


def p2pkh_address(pubkey: bytes) -> str:
    """The pay-to-public-key-hash address that names this key (version byte 0). For a pay-to-public-key output this is a
    display convention: the coins sit under the key itself, not at this address."""
    return base58check(b"\x00" + hash160(pubkey))


def address_from_hash160(h: bytes) -> str:
    return base58check(b"\x00" + h)


def on_curve(pubkey: bytes) -> bool:
    """True for a 65-byte uncompressed secp256k1 public key (04 || X || Y) whose point is on the curve."""
    if len(pubkey) != 65 or pubkey[0] != 4:
        return False
    x, y = int.from_bytes(pubkey[1:33], "big"), int.from_bytes(pubkey[33:], "big")
    return 0 < x < P and 0 < y < P and (y * y - x * x * x - 7) % P == 0


def pushes(script: bytes):
    """The data pushes at the start of a script, in order; stops at the first opcode that is not a plain push."""
    out, i = [], 0
    while i < len(script):
        op = script[i]
        i += 1
        if 1 <= op <= 75:
            n = op
        elif op == 76 and i < len(script):
            n = script[i]
            i += 1
        elif op == 77 and i + 1 < len(script):
            n = int.from_bytes(script[i:i + 2], "little")
            i += 2
        else:
            break
        if i + n > len(script):
            break
        out.append(script[i:i + n])
        i += n
    return out


def extranonce(coinbase_script: bytes):
    """The extra nonce of an early coinbase: its input script is push(bits) push(extra nonce), the second push one or two
    bytes read little-endian. None when the script does not have that shape."""
    p = pushes(coinbase_script)
    if len(p) < 2 or len(p[0]) != 4 or not 1 <= len(p[1]) <= 4:
        return None
    return int.from_bytes(p[1], "little")


def decode_output(script: bytes):
    """(type, public key hex or '', address or '') for a coinbase output script"""
    if len(script) == 67 and script[0] == 65 and script[-1] == 0xAC:
        return "p2pk", script[1:-1].hex(), p2pkh_address(script[1:-1])
    if len(script) == 35 and script[0] == 33 and script[-1] == 0xAC:
        return "p2pk", script[1:-1].hex(), p2pkh_address(script[1:-1])
    if len(script) == 25 and script[:3] == b"\x76\xa9\x14" and script[-2:] == b"\x88\xac":
        return "p2pkh", "", address_from_hash160(script[3:23])
    return "other", "", ""


def nonce_lane(nonce: int):
    """The Patoshi nonce lane (0, 2, 3, 4 or 5) of a header nonce, or None. The header stores the nonce little-endian;
    read in header byte order, each lane spans 2,500 of the 65,536 values of the first two bytes. Lane 1 is the gap the
    pattern never used."""
    n = int.from_bytes(int(nonce).to_bytes(4, "little"), "big") // LANE_SPAN
    return n if n in LANE_LAST else None


LANE_SPAN = 163_840_000                       # 2,500 * 65,536
# the last block at which each lane counts as in use (the lane-retirement table published by Conor Grogan)
LANE_LAST = {5: 18_015, 4: 21_308, 3: 25_735, 2: 54_316, 0: 54_316}
PATTERN_END = 54_316


def lane_status(height: int, nonce: int):
    """(lane, 'active' | 'retired' | 'outside')"""
    n = nonce_lane(nonce)
    if n is None:
        return None, "outside"
    return n, "active" if height <= LANE_LAST[n] else "retired"


def open_in(path):
    """a CSV file for reading, gzipped or not"""
    return gzip.open(path, "rt", newline="") if path.endswith(".gz") else open(path, newline="")


def open_out(path):
    """a CSV file for writing. A .gz is written without a timestamp or file name, so the same rows give the same bytes"""
    if not path.endswith(".gz"):
        return open(path, "w", newline="")
    return io.TextIOWrapper(gzip.GzipFile(filename="", mode="wb", fileobj=open(path, "wb"), mtime=0), newline="")


def content_sha256(path):
    """sha256 of a file's content, a .gz read uncompressed (compressed bytes can differ between zlib builds)"""
    h = hashlib.sha256()
    with (gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")) as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def coinbase_txid(script_hex: str, value_sat: int, pubkey_hex: str) -> str:
    """The id of an early coinbase transaction rebuilt from its parts: version 1, one input with the null previous
    output, the given input script and sequence ffffffff, one pay-to-public-key output, lock time 0."""
    script, key = bytes.fromhex(script_hex), bytes.fromhex(pubkey_hex)
    assert len(script) < 253 and len(key) in (33, 65)
    spk = bytes([len(key)]) + key + b"\xac"
    raw = ((1).to_bytes(4, "little") + b"\x01" + bytes(32) + b"\xff\xff\xff\xff" + bytes([len(script)]) + script
           + b"\xff\xff\xff\xff" + b"\x01" + int(value_sat).to_bytes(8, "little") + bytes([len(spk)]) + spk + bytes(4))
    return hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex()
