import io

import pytest
from conftest import auth
from PIL import Image

from app.config import settings

ADMIN, KID, SIB = auth("mum"), auth("kid"), auth("sib")


@pytest.fixture(autouse=True)
def tmp_uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))


def img_bytes(fmt="PNG", size=(300, 400), color="white"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, fmt)
    return out.getvalue()


def pdf_bytes(pages=2):
    imgs = [Image.new("RGB", (400, 500), c) for c in ["white", "lightgrey", "pink", "lightblue"][:pages]]
    out = io.BytesIO()
    imgs[0].save(out, "PDF", save_all=True, append_images=imgs[1:])
    return out.getvalue()


def upload(client, files, key="BADC", count=4, headers=ADMIN, **over):
    data = {"title": "Scanned test", "section": "maths", "minutes": "10",
            "question_count": str(count), "answer_key": key, **over}
    return client.post("/api/admin/papers/upload", data=data, headers=headers,
                       files=[("files", f) for f in files])


def f(name, data, ctype="application/octet-stream"):
    return (name, io.BytesIO(data), ctype)


def assign_to_kid(client, pid):
    kid = [p for p in client.get("/api/admin/profiles", headers=ADMIN).json() if p["username"] == "kid"][0]
    assert client.post(f"/api/admin/papers/{pid}/assign", json={"learner_ids": [kid["id"]]}, headers=ADMIN).status_code == 200


def test_png_jpg_and_pdf_all_become_pages(client):
    r = upload(client, [f("a.png", img_bytes("PNG")), f("b.jpg", img_bytes("JPEG")), f("c.pdf", pdf_bytes(2))])
    assert r.status_code == 201, r.text
    assert r.json() == {"id": r.json()["id"], "question_count": 4, "page_count": 4}


def test_wrong_type_is_rejected_even_if_named_like_an_image(client):
    r = upload(client, [f("evil.png", b"<script>alert(1)</script>", "image/png")])
    assert r.status_code == 422 and "PDF, JPG and PNG" in r.json()["detail"]
    assert upload(client, [f("a.docx", b"PK\x03\x04 pretend word file")]).status_code == 422
    assert upload(client, [f("a.gif", b"GIF89a....")]).status_code == 422


def test_corrupt_image_and_pdf_are_rejected_cleanly(client):
    assert upload(client, [f("bad.png", b"\x89PNG\r\n\x1a\n" + b"junk" * 20)]).status_code == 422
    assert upload(client, [f("bad.pdf", b"%PDF-1.4 not really a pdf")]).status_code == 422


def test_size_limits(client, monkeypatch):
    monkeypatch.setattr(settings, "max_file_bytes", 1000)
    assert upload(client, [f("big.png", img_bytes("PNG", (400, 400), "red"))]).status_code in (413, 422)
    monkeypatch.setattr(settings, "max_file_bytes", 20 * 1024 * 1024)
    monkeypatch.setattr(settings, "max_upload_bytes", 1500)
    r = upload(client, [f("a.png", img_bytes("PNG")), f("b.png", img_bytes("PNG"))])
    assert r.status_code in (413, 422)


def test_file_count_and_page_limits(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_files", 2)
    assert upload(client, [f(f"{i}.png", img_bytes()) for i in range(3)]).status_code == 422
    monkeypatch.setattr(settings, "max_upload_files", 30)
    monkeypatch.setattr(settings, "max_pages", 3)
    assert upload(client, [f("a.pdf", pdf_bytes(4))]).status_code == 422
    assert upload(client, [f("a.pdf", pdf_bytes(2)), f("b.png", img_bytes()), f("c.png", img_bytes())]).status_code == 422


def test_huge_dimensions_are_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "max_image_pixels", 10_000)
    assert upload(client, [f("a.png", img_bytes("PNG", (300, 400)))]).status_code == 422


def test_answer_key_must_match(client):
    ok = [f("a.png", img_bytes())]
    assert upload(client, ok, key="BAD", count=4).status_code == 422          # wrong length
    assert upload(client, [f("a.png", img_bytes())], key="BAFC", count=4).status_code == 422  # F not allowed (five options: A-E)
    assert upload(client, [f("a.png", img_bytes())], key=" b a d c ", count=4).status_code == 201  # spaces and case are fine


def test_nothing_is_saved_when_validation_fails(client, tmp_path):
    upload(client, [f("a.png", img_bytes()), f("bad.png", b"\x89PNG\r\n\x1a\njunk")])
    assert client.get("/api/admin/papers", headers=ADMIN).json() == []
    assert not (tmp_path / "uploads").exists() or not any((tmp_path / "uploads").rglob("*.jpg"))


def test_learner_cannot_upload(client):
    assert upload(client, [f("a.png", img_bytes())], headers=KID).status_code == 403


def test_pages_are_only_visible_after_starting_and_only_to_the_assigned_learner(client):
    pid = upload(client, [f("a.png", img_bytes()), f("b.png", img_bytes())]).json()["id"]
    url = lambda n: f"/api/papers/{pid}/pages/{n}"
    assert client.get(url(1)).status_code == 401                     # not signed in
    assert client.get(url(1), headers=KID).status_code == 404        # not assigned
    assign_to_kid(client, pid)
    assert client.get(url(1), headers=KID).status_code == 404        # assigned but not started
    assert client.post(f"/api/papers/{pid}/start", headers=KID).status_code == 200
    r = client.get(url(2), headers=KID)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:3] == b"\xff\xd8\xff"
    assert client.get(url(3), headers=KID).status_code == 404        # no such page
    assert client.get(url(0), headers=KID).status_code == 404
    assert client.get(url(1), headers=SIB).status_code == 404        # a sibling cannot see it
    assert client.get(url(1), headers=ADMIN).status_code == 200      # admins can


def test_stored_pages_are_reencoded_not_the_original_upload(client):
    original = img_bytes("PNG", (3200, 2000))
    pid = upload(client, [f("big.png", original)]).json()["id"]
    got = client.get(f"/api/papers/{pid}/pages/1", headers=ADMIN).content
    assert got != original
    assert Image.open(io.BytesIO(got)).width == settings.page_width_px  # resized down


def test_scanned_paper_is_sat_and_scored_like_any_other(client):
    pid = upload(client, [f("a.png", img_bytes())], key="BADC").json()["id"]
    assign_to_kid(client, pid)
    aid = client.post(f"/api/papers/{pid}/start", headers=KID).json()["attempt_id"]
    s = client.get(f"/api/attempts/{aid}", headers=KID).json()
    assert s["paper"]["kind"] == "pages" and s["paper"]["page_count"] == 1
    assert [q["stem"] for q in s["questions"]] == ["Question 1", "Question 2", "Question 3", "Question 4"]
    assert all(q["options"] == ["A", "B", "C", "D", "E"] for q in s["questions"])
    assert "correct" not in client.get(f"/api/attempts/{aid}", headers=KID).text
    ids = [q["id"] for q in s["questions"]]
    for qid, choice in zip(ids, [1, 0, 3, 0]):  # answers B, A, D, A against key B, A, D, C: first three right
        client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": choice, "seconds_add": 5}, headers=KID)
    assert client.post(f"/api/attempts/{aid}/submit", headers=KID).json()["score"] == 3
    res = client.get(f"/api/attempts/{aid}/result", headers=KID).json()
    assert [q["correct_index"] for q in res["questions"]] == [1, 0, 3, 2]
    assert all(q["seconds"] == 5 for q in res["questions"][:4])


def test_admin_list_shows_kind_and_pages(client):
    upload(client, [f("a.pdf", pdf_bytes(2))])
    row = client.get("/api/admin/papers", headers=ADMIN).json()[0]
    assert row["kind"] == "pages" and row["page_count"] == 2 and row["question_count"] == 4


def test_old_database_gets_new_columns_without_losing_data(client):
    from sqlalchemy import text
    from app import main
    from app.db import SessionLocal, engine
    from app.models import Base, Paper
    with engine.begin() as c:
        c.execute(text("DROP TABLE papers"))
        c.execute(text("CREATE TABLE papers (id INTEGER PRIMARY KEY, title VARCHAR(200), exam VARCHAR(40), "
                       "section VARCHAR(40), minutes INTEGER, status VARCHAR(12), created_by INTEGER, created_at DATETIME)"))
        c.execute(text("INSERT INTO papers VALUES (1,'Old paper','selective','maths',10,'published',1,'2026-01-01 00:00:00')"))
    main.init_db(); main.init_db()  # twice: must be harmless
    with SessionLocal() as db:
        p = db.get(Paper, 1)
        assert p.title == "Old paper" and p.kind == "questions" and p.page_count == 0
