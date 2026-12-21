# -*- coding: utf-8 -*-
"""Общие фикстуры для QA-тестов Prism Practice.

Правила: без сети, без LM Studio, без реального времени; каждая фикстура работает во временной папке.
"""
from __future__ import annotations

import http.client
import io
import json
import sys
import threading
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import library_db as db  # noqa: E402
from server import App, make_server  # noqa: E402


def make_jpeg(path: Path, size=(64, 48), color=(200, 30, 30)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, "JPEG")


def make_png_bytes(size=(32, 32), color=(10, 20, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def add_book(conn, book_id=1, title="Book", path=None):
    conn.execute("INSERT INTO books(id,title,path,pages,sha1) VALUES(?,?,?,?,?)",
                 (book_id, title, path, 10, f"sha-{book_id}"))


def add_image(conn, lib: Path, iid: int, book_id=1, page=1, phash="0000000000000000", real_file=True, **extra):
    rel = f"images/{book_id}/{iid}.jpg"
    if real_file:
        make_jpeg(lib / rel, color=(iid * 17 % 255, 40, 90))
    cols = {"id": iid, "book_id": book_id, "page": page, "file": rel, "w": 64, "h": 48,
            "bbox": f"b{iid}", "phash": phash, "usable": 1, "analysis_level": 2, "confidence": 0.8}
    cols.update(extra)
    names = ",".join(cols)
    conn.execute(f"INSERT INTO images({names}) VALUES({','.join('?' * len(cols))})", list(cols.values()))
    return rel


@pytest.fixture()
def lib(tmp_path):
    p = tmp_path / "library"
    p.mkdir()
    return p


@pytest.fixture()
def app(lib):
    a = App(lib, ROOT / "ui", runner=lambda argv: 0)
    yield a
    a.close()


@pytest.fixture()
def conn(app):
    c = db.connect(app.db_path)
    yield c
    c.close()


class Client:
    """Низкоуровневый HTTP-клиент: позволяет подменять Host/Origin/Cookie и слать «грязные» заголовки."""

    def __init__(self, port: int, cookie: str):
        self.port = port
        self.cookie = cookie

    def raw(self, method, path, body=None, headers=None, cookie=True, host=None):
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if cookie:
            h["Cookie"] = self.cookie
        if headers:
            h.update(headers)
        data = body
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for k, v in h.items():
                c.putheader(k, v)
            if data is not None and "Content-Length" not in h:
                c.putheader("Content-Length", str(len(data)))
            c.endheaders(data if isinstance(data, (bytes, bytearray)) else None)
            r = c.getresponse()
            payload = r.read()
            return r.status, dict(r.getheaders()), payload
        finally:
            c.close()

    def json(self, method, path, body=None, **kw):
        status, headers, payload = self.raw(method, path, body, **kw)
        try:
            return status, json.loads(payload.decode("utf-8")) if payload else None
        except ValueError:
            return status, payload


@pytest.fixture()
def server(app):
    httpd = make_server(app, 0)
    t = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    t.start()
    c0 = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
    c0.request("GET", "/", headers={"Host": f"127.0.0.1:{app.port}"})
    r = c0.getresponse()
    r.read()
    cookie = r.getheader("Set-Cookie").split(";", 1)[0]
    c0.close()
    yield Client(app.port, cookie)
    httpd.shutdown()
    httpd.server_close()
    t.join(timeout=3)


# --------------------------------------------------------------------------- тестовые PDF (общие для импорта и конвейера)
@pytest.fixture()
def raster_pdf(tmp_path):
    """PDF из трёх «сканов» (на каждой странице одна картинка на весь лист) — без внешних зависимостей."""
    pages = []
    for n in range(3):
        im = Image.new("RGB", (595, 842), "white")
        d = ImageDraw.Draw(im)
        d.ellipse((150, 150, 450, 450), outline="black", width=4)
        d.rectangle((200, 500, 400, 700), outline="black", width=3)
        d.text((100, 60), f"Page {n + 1}", fill="black")
        pages.append(im)
    p = tmp_path / "scan.pdf"
    pages[0].save(p, save_all=True, append_images=pages[1:], resolution=72)
    return p


@pytest.fixture()
def mixed_pdf(tmp_path):
    canvas_mod = pytest.importorskip("reportlab.pdfgen.canvas")
    from reportlab.lib.pagesizes import A4
    c = canvas_mod.Canvas(str(tmp_path / "mixed.pdf"), pagesize=A4)
    W, H = A4
    for n in range(1, 4):
        for k, (x, y, w, h) in enumerate(((60, H - 450, 300, 225), (60, H - 760, 240, 180))):
            im = Image.new("RGB", (400, 300), (250, 250, 250))
            d = ImageDraw.Draw(im)
            for i in range(8):
                d.ellipse((20 + i * n * 3 % 200 + k * 5, 20 + i * 17, 120 + i * 20, 100 + i * 15), outline=(n * 40, 30, 90), width=3)
            fp = tmp_path / f"f{n}_{k}.png"
            im.save(fp)
            c.drawImage(str(fp), x, y, width=w, height=h)
        c.setFont("Helvetica-Bold", 24); c.drawString(60, H - 80, f"Chapter {n}: The nose")
        c.setFont("Helvetica", 11)
        c.drawString(60, H - 110, "The nose is built from simple planes. Proportions of the nose matter.")
        c.drawString(60, H - 470, f"Figure {n}. Construction of the nose in profile.")
        c.drawString(60, H - 780, f"Figure {n}b. Nostril shapes.")
        c.showPage()
    c.save()
    return tmp_path / "mixed.pdf"
