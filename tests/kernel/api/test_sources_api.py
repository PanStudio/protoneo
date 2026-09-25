"""§17 uploads: size limit while streaming, no client paths, originals served inertly."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

TEX = r"""\documentclass{article}
\begin{document}
\section{Intro}
The cache flushes every second.
\end{document}
"""


async def _ready(api: httpx.AsyncClient, kit: Any, source_id: str) -> dict[str, Any]:
    async def ready() -> bool:
        return (await api.get(f"/api/v1/sources/{source_id}")).json()["status"] == "ready"

    await kit.until(ready)
    body: dict[str, Any] = (await api.get(f"/api/v1/sources/{source_id}")).json()
    return body


async def test_upload_keeps_only_suffix_and_base_name(api: httpx.AsyncClient, kit: Any) -> None:
    data = (kit.FIXTURES / "synthetic_adr.md").read_bytes()
    files = {"file": ("../../etc/evil\x00name.md", data, "text/markdown")}
    made = await api.post("/api/v1/sources", files=files, data={"fast": "true"})
    assert made.status_code == 202 and made.json()["status"] == "parsing"
    sid = made.json()["source_id"]
    source = await _ready(api, kit, sid)
    assert source["mime"] == "text/markdown" and "/" not in source["title"]

    original = await api.get(f"/api/v1/sources/{sid}/file")
    assert original.content == data
    assert original.headers["content-disposition"].startswith("inline;")
    assert original.headers["content-security-policy"] == "sandbox"
    markdown = await api.get(f"/api/v1/sources/{sid}/markdown")
    assert markdown.headers["content-type"].startswith("text/markdown")
    hits = (await api.get(f"/api/v1/sources/{sid}/search", params={"q": "decision"})).json()
    assert hits["items"] and hits["items"][0]["source_id"] == sid
    not_tex = await api.get(f"/api/v1/sources/{sid}/files")
    assert not_tex.status_code == 404
    assert [s["source_id"] for s in (await api.get("/api/v1/sources")).json()["items"]] == [sid]


async def test_upload_over_the_limit_is_refused(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROTONEO_MAX_UPLOAD_MB", "1")
    big = b"x" * (1024 * 1024 + 1)
    response = await api.post("/api/v1/sources", files={"file": ("big.md", big, "text/markdown")})
    assert response.status_code == 413
    assert response.headers["content-type"] == "application/problem+json"
    assert (await api.get("/api/v1/sources")).json()["items"] == []


async def test_latex_upload_lists_its_files(api: httpx.AsyncClient, kit: Any) -> None:
    files = {"file": ("main.tex", TEX.encode(), "application/x-tex")}
    made = await api.post("/api/v1/sources", files=files)
    assert made.status_code == 202, made.text
    sid = made.json()["source_id"]
    assert (await _ready(api, kit, sid))["parser"] == "latex"
    listed = (await api.get(f"/api/v1/sources/{sid}/files")).json()
    assert [f["path"] for f in listed["items"]] == ["upload.tex"]
    assert "cache flushes" in listed["items"][0]["text"]
