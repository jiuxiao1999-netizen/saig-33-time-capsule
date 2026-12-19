import base64
import xml.etree.ElementTree as ET
from io import BytesIO

import pytest
import resvg_py
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from test_api import API, client, form
from backend import poster
from backend.config import THEMES
from backend.nfc import encode_ndef
from backend.qr_svg import matrix, qr_svg


def decode_records(data):
    assert len(data) + 3 <= 144
    assert data[:2] == b"\x91\x01" and data[3:4] == b"U"
    second = data[2] + 4
    url = {4: "https://", 3: "http://"}[data[4]] + data[5:second].decode()
    assert data[second:second+2] == b"\x51\x01" and data[second+3:second+7] == b"T\x02zh"
    assert len(data) == second + 4 + data[second+2]
    return url, data[second+7:].decode()


@pytest.mark.parametrize("base", ["http://127.0.0.1:8734", "https://capsule.wcy0926lzy.com"])
def test_binary_payload(client, base, monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", base)
    d = client.post(API+"/capsules", json=form()).json()
    token = d["access_token"]
    response = client.get(d["ndef_download_url"], headers={"X-Capsule-Token": token})
    assert response.headers["content-type"] == "application/vnd.nfc.ndef"
    data = response.content
    assert data.hex() == d["ndef_hex_preview"] and len(data) == d["ndef_byte_length"]
    url, text = decode_records(data)
    assert url == base + "/capsule.html?id=" + d["capsule_id"] == d["nfc_url_passcode_only"]
    assert token.encode() not in data and token not in d["qr_svg"]
    assert text == d["capsule_id"] + " 启封 " + d["unlock_date"]
    assert d["nfc_url_private"] == url + "#k=" + token
    with pytest.raises(ValueError):
        encode_ndef("https://" + "x"*150, "mk_id", d["unlock_date"])


def test_x_forwarded_proto(client):
    d = client.get(API+"/capsules/mk_demo_jiang_an_01", headers={
        "Host": "capsule.example", "X-Forwarded-Proto": "https"}).json()
    assert d["nfc_url_passcode_only"].startswith("https://capsule.example/")


def test_upload_exif_gps(client):
    source = Image.new("RGB", (100, 200), "#ee4444")
    exif = Image.Exif()
    exif[270] = "DO-NOT-KEEP-this-description"
    exif[274] = 6
    exif[34853] = {1: "N", 2: (IFDRational(20), IFDRational(10), IFDRational(0)),
                   3: "E", 4: (IFDRational(30), IFDRational(20), IFDRational(0))}
    encoded = BytesIO()
    source.save(encoded, format="JPEG", exif=exif)
    assert Image.open(BytesIO(encoded.getvalue())).getexif().get_ifd(34853)[1] == "N"
    photo = "data:image/jpeg;base64," + base64.b64encode(encoded.getvalue()).decode()
    clean = poster.custom_image(photo)
    assert not clean.info and not clean.getexif() and clean.size == (200, 100)
    created = client.post(API+"/capsules", json=form(custom_image_base64=photo)).json()
    result = client.get(created["poster_url"], headers={"X-Capsule-Token":created["access_token"]})
    assert b"DO-NOT-KEEP" not in result.content and b"eXIf" not in result.content
    final = Image.open(BytesIO(result.content))
    assert not final.getexif() and final.getpixel((600,580))[0] > 220


def test_invalid_images(client):
    for data in ("not an image", "eA==", "data:image/svg+xml;base64,PHN2Zy8+",
                 base64.b64encode(b"x"*(2*1024*1024+1)).decode()):
        r = client.post(API+"/capsules", json=form(custom_image_base64=data))
        assert r.status_code == 400 and r.json()["code"] == "INVALID_IMAGE"


@pytest.mark.parametrize("theme", THEMES)
def test_png_and_aigc(theme):
    cid = "mk_abcdefgh12345678"
    raw = poster.render(cid, "十年后的夏天", "希望你仍记得回家的路。" * 80, theme)
    png = Image.open(BytesIO(raw))
    assert png.size == (1200, 1600) and png.format == "PNG"
    assert png.info["Capsule-ID"] == cid and png.info["AI-Generated"] == "true"
    for field in ("Software", "AI-Generated", "AIGC-Label", "Capsule-ID"):
        assert b"tEXt"+field.encode()+b"\0" in raw
    assert max(hi-lo for lo, hi in png.crop((670,1460,1120,1530)).getextrema()) > 80
    assert len({bytes(poster.font(27).getmask(c)) for c in "时间胶囊"}) == 4


@pytest.mark.parametrize("level,lengths", [
    ("L", [17, 32, 53, 78, 106, 134, 154, 192, 230, 271]),
    ("M", [14, 26, 42, 62, 84, 106, 122, 152, 180, 213]),
])
def test_qr_versions_and_capacity(level, lengths):
    for v, length in enumerate(lengths, 1):
        grid = matrix("a"*length, level)
        assert len(grid) == 17+4*v and all(len(row) == len(grid) for row in grid)
        assert grid[0][:7] == [True] * 7 and grid[1][:7] == [True]+[False]*5+[True]
        assert all(isinstance(cell, bool) for row in grid for cell in row)
    with pytest.raises(ValueError):
        matrix("a"*(lengths[-1]+1), level)


def test_svg_offline():
    svg = qr_svg("https://capsule.example/capsule.html?id=mk_1234567890123456")
    root = ET.fromstring(svg)
    assert all(el.tag.endswith("}path") for el in root)
    assert "href" not in svg and "script" not in svg and "capsule.example" not in svg
    png = Image.open(BytesIO(resvg_py.svg_to_bytes(svg_string=svg, skip_system_fonts=True)))
    assert png.getpixel((0,0))[:3] == (255,255,255)
    assert png.getpixel((32,32))[:3] == (0,0,0)
