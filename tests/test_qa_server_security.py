# -*- coding: utf-8 -*-
"""QA: безопасность локального HTTP-сервера (SEC-01 … SEC-08, N-01)."""
from __future__ import annotations

import json
import os
import socket
import time
from pathlib import Path
from unittest.mock import patch

import pytest

import library_db as db
from conftest import add_book, add_image


# --------------------------------------------------------------------------- SEC-01: /files/
@pytest.fixture()
def populated(app, lib, conn):
    add_book(conn)
    add_image(conn, lib, 1)
    conn.commit()
    (lib / "settings.json").write_text('{"secret": "do-not-leak"}', encoding="utf-8")
    (lib / "pdfs" / "secret.pdf").write_bytes(b"%PDF-1.4 secret")
    (lib / ".browser").mkdir()
    (lib / ".browser" / "Cookies").write_bytes(b"cookie-jar")
    return lib


def test_files_whitelisted_image_is_served_with_correct_type(server, populated):
    status, headers, body = server.raw("GET", "/files/images/1/1.jpg")
    assert status == 200
    assert headers["Content-Type"] == "image/jpeg"
    assert body[:2] == b"\xff\xd8"


@pytest.mark.parametrize("path", [
    "/files/images/../library.db",
    "/files/images/%2e%2e/library.db",
    "/files/images/../settings.json",
    "/files/pages/../pdfs/secret.pdf",
    "/files/thumbs/../.browser/Cookies",
    "/files/images/1/../../settings.json",
])
def test_files_whitelist_cannot_be_escaped_with_dotdot_inside_library(server, populated, path):
    # SEC-01: белый список папок (_FILE_DIRS) не должен обходиться через «images/..»
    status, _, body = server.raw("GET", path)
    assert status == 404, f"{path} отдал {status}: {body[:60]!r}"
    assert b"do-not-leak" not in body and b"secret" not in body.lower()


@pytest.mark.parametrize("path", [
    "/files/../server.py",
    "/files/images/../../server.py",
    "/files/..%2f..%2fserver.py",
    "/files//etc/passwd",
    "/files/images//etc/passwd",
    "/files/",
    "/files/images",
    "/files/unknown_dir/x.jpg",
])
def test_files_outside_library_or_whitelist_are_404(server, populated, path):
    status, _, _ = server.raw("GET", path)
    assert status == 404


def test_files_symlink_pointing_outside_library_is_not_followed(server, populated, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("outside-secret")
    try:
        os.symlink(outside, populated / "images" / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink не поддерживается файловой системой")
    status, _, body = server.raw("GET", "/files/images/link/secret.txt")
    assert status == 404 and b"outside-secret" not in body


# --------------------------------------------------------------------------- B-01: Range
@pytest.mark.parametrize("rng,expected", [
    ("bytes=0-0", 206), ("bytes=-5", 206), ("bytes=2-", 206), ("bytes=0-99999999", 206),
    ("bytes=999999-", 416), ("bytes=5-2", 416), ("bytes=-0", 416),
    ("bytes=abc", 200), ("items=0-5", 200), ("", 200),
])
def test_files_range_header_edge_cases_never_500(server, populated, rng, expected):
    headers = {"Range": rng} if rng else {}
    status, h, body = server.raw("GET", "/files/images/1/1.jpg", headers=headers)
    assert status == expected, (rng, status)
    if status == 206:
        assert len(body) == int(h["Content-Length"]) > 0


def test_files_empty_file_is_served_without_error(server, populated):
    (populated / "images" / "empty.jpg").write_bytes(b"")
    status, h, body = server.raw("GET", "/files/images/empty.jpg")
    assert status == 200 and body == b"" and h["Content-Length"] == "0"


def test_files_etag_conditional_request_returns_304(server, populated):
    _, h, _ = server.raw("GET", "/files/images/1/1.jpg")
    status, _, body = server.raw("GET", "/files/images/1/1.jpg", headers={"If-None-Match": h["ETag"]})
    assert status == 304 and body == b""


# --------------------------------------------------------------------------- SEC-02: /ui/
@pytest.mark.parametrize("path", ["/ui/../server.py", "/ui/%2e%2e/server.py", "/ui//etc/passwd", "/ui/", "/ui/nope.js"])
def test_ui_static_path_traversal_is_blocked(server, path):
    status, _, body = server.raw("GET", path, cookie=False)
    assert status == 404
    assert b"ThreadingHTTPServer" not in body


def test_ui_static_serves_known_assets_with_utf8_mime(server):
    status, h, _ = server.raw("GET", "/ui/app.js", cookie=False)
    assert status == 200 and h["Content-Type"].startswith("text/javascript")


# --------------------------------------------------------------------------- SEC-03: авторизация
@pytest.mark.parametrize("path", ["/api/library", "/api/bootstrap", "/api/settings", "/files/images/1/1.jpg", "/thumb/1.jpg"])
def test_authenticated_routes_reject_missing_cookie(server, populated, path):
    status, _, _ = server.raw("GET", path, cookie=False)
    assert status == 403


def test_wrong_token_cookie_is_rejected(server, populated):
    status, _, _ = server.raw("GET", "/api/library", headers={"Cookie": "dt=" + "0" * 32}, cookie=False)
    assert status == 403


def test_cookie_with_token_as_substring_of_other_cookie_is_rejected(server, populated):
    token = server.cookie.split("=", 1)[1]
    status, _, _ = server.raw("GET", "/api/library", headers={"Cookie": f"xdt={token}; other=1"}, cookie=False)
    assert status == 403


@pytest.mark.parametrize("host", ["evil.example:%d", "evil.example", "127.0.0.1", "localhost.evil.com:%d", "127.0.0.1:1"])
def test_api_rejects_foreign_or_portless_host_header(server, populated, host):
    # защита от DNS-rebinding
    host = host % server.port if "%d" in host else host
    status, _, _ = server.raw("GET", "/api/library", host=host)
    assert status == 403


def test_api_accepts_localhost_host_header(server, populated):
    status, _, _ = server.raw("GET", "/api/library", host=f"localhost:{server.port}")
    assert status == 200


def test_api_rejects_foreign_origin_and_accepts_own_origin(server, populated):
    bad, _, _ = server.raw("POST", "/api/settings", {"theme": "light"}, headers={"Origin": "http://evil.example"})
    ok, _, _ = server.raw("POST", "/api/settings", {"theme": "light"}, headers={"Origin": f"http://127.0.0.1:{server.port}"})
    assert bad == 403 and ok == 200


def test_ping_with_valid_host_reports_app_identity_only(server):
    status, _, body = server.raw("GET", "/ping", cookie=False)
    data = json.loads(body)
    assert status == 200 and set(data) == {"app", "library"} and data["app"] == "prism_practice"


@pytest.mark.parametrize("path", ["/ping", "/", "/index.html"])
def test_unauthenticated_routes_also_check_host_header(server, path):
    # SEC-03: DNS-rebinding не должен получать ни токен (Set-Cookie), ни путь к библиотеке из /ping
    status, h, body = server.raw("GET", path, cookie=False, host="evil.example:%d" % server.port)
    assert status == 403, f"{path}: {status}"
    assert "Set-Cookie" not in h and b"library" not in body


def test_index_sets_httponly_samesite_cookie(server):
    status, h, _ = server.raw("GET", "/", cookie=False)
    assert status == 200
    sc = h["Set-Cookie"]
    assert "HttpOnly" in sc and "SameSite=Strict" in sc and sc.startswith("dt=")


# --------------------------------------------------------------------------- SEC-04: загрузка
def _upload_paths(lib: Path):
    return sorted(p.name for p in (lib / "pdfs").iterdir())


@pytest.mark.parametrize("name", [
    "../../evil.pdf", "..\\..\\evil.pdf", "C:\\Windows\\evil.pdf", "/etc/evil.pdf", "a/b/c.pdf", "evil%00.pdf", "..%2f..%2fevil.pdf",
])
def test_upload_filename_cannot_escape_pdfs_dir(server, lib, tmp_path, name):
    from urllib.parse import quote
    q = quote(name, safe="%") if "%" in name else quote(name)
    status, resp = server.json("POST", f"/api/upload?name={q}", b"%PDF-1.4 x")
    assert status == 200, resp
    saved = Path(resp["path"]).resolve()
    assert saved.parent == (lib / "pdfs").resolve()
    assert not (tmp_path / "evil.pdf").exists() and not (lib / "evil.pdf").exists()
    assert saved.read_bytes() == b"%PDF-1.4 x"


def test_upload_same_name_twice_keeps_both_files(server, lib):
    a = server.json("POST", "/api/upload?name=book.pdf", b"AAA")[1]["path"]
    b = server.json("POST", "/api/upload?name=book.pdf", b"BBB")[1]["path"]
    assert a != b and Path(a).read_bytes() == b"AAA" and Path(b).read_bytes() == b"BBB"
    assert not [n for n in _upload_paths(lib) if n.endswith(".part")]


def test_upload_unicode_filename_is_preserved(server):
    from urllib.parse import quote
    status, resp = server.json("POST", "/api/upload?name=" + quote("Анатомия 人体 🎨.pdf"), b"x")
    assert status == 200 and Path(resp["path"]).name.endswith(".pdf") and "Анатомия" in Path(resp["path"]).name


@pytest.mark.parametrize("name", ["book.txt", "book", "book.pdf.exe", ""])
def test_upload_non_pdf_extension_is_rejected(server, lib, name):
    status, resp = server.json("POST", f"/api/upload?name={name}", b"data")
    if name == "":
        assert status == 200       # пустое имя → book.pdf по умолчанию
    else:
        assert status == 400 and "PDF" in resp["error"]


def test_upload_empty_body_is_rejected(server):
    status, resp = server.json("POST", "/api/upload?name=a.pdf", b"")
    assert status == 400


def test_upload_truncated_body_is_rejected_and_part_file_removed(server, lib):
    s = socket.create_connection(("127.0.0.1", server.port), timeout=5)
    try:
        s.sendall((f"POST /api/upload?name=cut.pdf HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
                   f"Cookie: {server.cookie}\r\nContent-Length: 100\r\n\r\n").encode() + b"x" * 10)
        s.shutdown(socket.SHUT_WR)
        data = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
    finally:
        s.close()
    assert b" 400 " in data.split(b"\r\n", 1)[0]
    assert _upload_paths(lib) == []


# --------------------------------------------------------------------------- SEC-05: инъекции
@pytest.mark.parametrize("value", ["1;DROP TABLE images", "1 OR 1=1", "' OR ''='", "0x10"])
def test_duplicates_threshold_query_param_rejects_garbage_without_touching_db(server, populated, conn, value):
    from urllib.parse import quote
    status, resp = server.json("GET", f"/api/duplicates?threshold={quote(value)}")
    assert status == 400
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 1


def test_duplicates_threshold_huge_integer_is_clamped_not_rejected(server, populated):
    status, resp = server.json("GET", "/api/duplicates?threshold=" + "9" * 400)
    assert status == 200 and resp["threshold"] == 32


def test_tag_and_collection_names_with_sql_metacharacters_are_stored_literally(server, populated, conn):
    evil = "x'); DROP TABLE images;--"
    s1, r1 = server.json("POST", "/api/image/1", {"add_tags": [evil]})
    s2, r2 = server.json("POST", "/api/collections", {"name": evil})
    assert s1 == 200 and s2 == 200
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 1
    assert [c["name"] for c in r2["collections"]] == [evil[:60]]
    assert db.clean_tag(evil) in r1["rows"][0]["ut"]


# --------------------------------------------------------------------------- SEC-07: reveal / argv
def test_reveal_file_path_traversal_is_rejected(server, populated):
    with patch("server.open_in_os") as op, patch("server.subprocess.Popen") as popen:
        for rel in ("../server.py", "images/../../server.py", "/etc/passwd", "nope.txt", ""):
            status, _ = server.json("POST", "/api/reveal", {"what": "file", "path": rel})
            assert status == 404, rel
        assert not op.called and not popen.called


def test_reveal_library_opens_only_the_library_folder(server, populated, lib):
    with patch("server.open_in_os") as op:
        status, resp = server.json("POST", "/api/reveal", {"what": "library"})
    assert status == 200 and op.call_args[0][0] == lib.resolve()


def test_job_params_never_reach_a_shell(app):
    argv, _ = app.build_argv("report", {"title": "$(rm -rf /); `id`"})
    assert isinstance(argv, list) and all(isinstance(a, str) for a in argv)


# --------------------------------------------------------------------------- SEC-08 / N-01: тела запросов
def test_oversized_json_body_is_rejected_with_413(server):
    status, _, _ = server.raw("POST", "/api/settings", b" " * 8_000_001)
    assert status == 413


def test_invalid_json_body_returns_400(server):
    status, resp = server.json("POST", "/api/settings", b"{not json")
    assert status == 400 and "JSON" in resp["error"]


@pytest.mark.parametrize("payload", [b"[1,2,3]", b'"string"', b"123", b"null"])
def test_non_object_json_body_is_treated_as_empty(server, payload):
    status, resp = server.json("POST", "/api/settings", payload)
    assert status == 200 and "settings" in resp


@pytest.mark.parametrize("cl", ["abc", "-1", "1e3"])
def test_bogus_content_length_returns_400_not_500_or_hang(server, cl):
    s = socket.create_connection(("127.0.0.1", server.port), timeout=3)
    try:
        s.sendall((f"POST /api/settings HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nCookie: {server.cookie}\r\n"
                   f"Content-Length: {cl}\r\nConnection: close\r\n\r\n").encode())
        data = b""
        try:
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    break
                data += chunk
        except socket.timeout:
            pytest.fail(f"сервер завис на Content-Length={cl!r}")
    finally:
        s.close()
    status_line = data.split(b"\r\n", 1)[0]
    assert b" 400 " in status_line, status_line


# --------------------------------------------------------------------------- E-07: обрыв клиента
def test_client_disconnect_while_streaming_a_large_file_is_not_a_server_error(server, app, lib):
    (lib / "images" / "big.jpg").write_bytes(b"\xff\xd8" + os.urandom(6_000_000))
    errors = []
    app.httpd.handle_error = lambda request, client_address: errors.append(client_address)
    for _ in range(3):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        s.connect(("127.0.0.1", server.port))
        s.sendall((f"GET /files/images/big.jpg HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nCookie: {server.cookie}\r\n\r\n").encode())
        s.recv(1024)
        s.close()                                                 # окно закрыли посреди загрузки
    time.sleep(0.5)
    assert server.json("GET", "/api/ping")[0] == 200
    assert errors == [], "необработанное исключение в обработчике при обрыве соединения"
