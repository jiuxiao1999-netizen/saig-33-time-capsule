"""NFC Forum short records. Only the non-secret landing URL goes on the tag."""


def encode_ndef(url: str, capsule_id: str, unlock_date: str) -> bytes:
    for prefix, code in (("https://", 4), ("http://", 3), ("", 0)):
        if url.startswith(prefix):
            uri = bytes([code]) + url[len(prefix):].encode()
            break
    text = b"\x02zh" + f"{capsule_id} 启封 {unlock_date}".encode()
    # NTAG213: leave room for the NDEF TLV, length and terminator.
    if 8 + len(uri) + len(text) + 3 > 144:
        raise ValueError("NFC 地址过长，请缩短 PUBLIC_BASE_URL")
    return bytes([0x91, 1, len(uri), 0x55]) + uri + bytes([0x51, 1, len(text), 0x54]) + text
