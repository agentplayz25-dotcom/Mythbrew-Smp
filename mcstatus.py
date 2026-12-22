"""Bedrock server status via the RakNet 'unconnected ping' (UDP). This is the public, unauthenticated
status protocol every Bedrock server answers; it exposes MOTD, version and player COUNT, but NOT player names.
No credentials are needed or stored."""
import os, socket, struct, time

MAGIC = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
_cache = {"t": 0, "key": None, "val": None}


def ping(host, port=19132, timeout=2.5):
    pkt = b"\x01" + struct.pack(">q", int(time.time() * 1000)) + MAGIC + struct.pack(">q", 2)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(timeout)
    t0 = time.time()
    try:
        s.sendto(pkt, (host, port))
        data, _ = s.recvfrom(4096)
    finally:
        s.close()
    if not data or data[0] != 0x1C:
        raise ValueError("unexpected reply")
    n = struct.unpack(">H", data[33:35])[0]
    f = data[35:35 + n].decode("utf8", "replace").split(";")
    g = lambda i, d="": f[i] if len(f) > i else d
    return {"online": True, "motd": g(1), "protocol": g(2), "version": g(3),
            "players": int(g(4, 0) or 0), "max_players": int(g(5, 0) or 0), "level": g(7),
            "gamemode": g(8), "latency_ms": round((time.time() - t0) * 1000)}


def status(host, port, ttl=20):
    """Cached so page views never hammer the game server."""
    key = (host, port)
    if _cache["key"] == key and time.time() - _cache["t"] < ttl:
        return _cache["val"]
    if not host:
        val = {"online": None, "error": "not_configured"}
    else:
        try:
            val = ping(host, port)
        except Exception:
            val = {"online": False}
    _cache.update(t=time.time(), key=key, val=val)
    return val
