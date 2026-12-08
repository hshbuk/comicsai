from io import BytesIO
import json
import zipfile

from PIL import Image

from app.comfyui_client import prepare_workflow
from app.manga_layouts import build_moss5b_prompt_json, compose_manga_page, list_layouts, select_layout
from app.models import BookPlan, ComicPage, Panel, ReferenceAsset
import app.service as service


def _sample_png(color=(120, 180, 220)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (128, 128), color).save(buf, format="PNG")
    return buf.getvalue()


def test_all_11_manga_layouts_loaded():
    layouts = list_layouts()
    assert len(layouts) == 11
    assert select_layout(4, "auto")["layout_id"] == "comic_4panel"
    assert select_layout(1, "auto")["layout_id"] == "splash_page"


def test_compose_manga_page_creates_framed_896x1152_png():
    panels = [_sample_png((i * 40, 100, 150)) for i in range(4)]
    page_bytes = compose_manga_page(panels, layout_id="comic_4panel")
    img = Image.open(BytesIO(page_bytes))
    assert img.size == (896, 1152)


def test_build_moss5b_prompt_json_format():
    prompt_str, layout = build_moss5b_prompt_json(
        "Neon Blade",
        [
            {"prompt": "hero standing on rooftop", "dialogue": ["STILL STANDING?"]},
            {"prompt": "close up reaction", "narration": "TOKYO"},
        ],
        layout_id="comic_4panel",
    )
    data = json.loads(prompt_str)
    assert layout["layout_id"] == "comic_4panel"
    assert data["bbox_coord_space"] == "abs_centralized"
    assert data["bbox_format"] == "yxyx"
    assert any(item["label"] == "object" for item in data["items"])
    assert any(item["label"] == "text" and item["text"] == "STILL STANDING?" for item in data["items"])


def test_prepare_workflow_replaces_width_and_height():
    wf = json.loads((service.WORKFLOW_DIR / "moss5b_manga_page_api.json").read_text(encoding="utf-8"))
    prepared = prepare_workflow(wf, "json", "neg", 99, width=896, height=1152)
    assert prepared["8"]["inputs"]["width"] == 896
    assert prepared["8"]["inputs"]["height"] == 1152
    assert prepared["9"]["inputs"]["seed"] == 99


def test_canonical_context_preserves_full_character_and_location_details():
    asset_char = ReferenceAsset(
        id="c1",
        kind="character",
        name="Kai",
        description="Cyber samurai",
        canonical_prompt="young man with silver ponytail, scarred left cheek, crimson trench coat, glowing katana",
        prompt="full-body standing character design of young man with silver ponytail, plain white background",
    )
    asset_loc = ReferenceAsset(
        id="l1",
        kind="location",
        name="Neon Alley",
        description="Rainy alley",
        canonical_prompt="rain-slicked cyberpunk alley with holographic kanji signs and steam vents",
        prompt="wide architectural establishing shot of rain-slicked cyberpunk alley",
    )
    plan = BookPlan(
        title="Test",
        style="japanese_manga",
        assets=[asset_char, asset_loc],
        pages=[ComicPage(number=1, panels=[Panel(number=1, description="Kai in Neon Alley", prompt="Kai drawing sword in Neon Alley")])],
    )
    ctx = service._canonical_context(plan, plan.pages[0].panels[0])
    assert "crimson trench coat" in ctx
    assert "holographic kanji signs" in ctx
    assert "plain white background" not in ctx


def test_export_cbz_with_manga_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "OUTPUT_DIR", tmp_path)
    proj_id = "20261209-manga-test"
    proj_dir = tmp_path / proj_id
    proj_dir.mkdir(parents=True)

    urls = []
    for i in range(1, 5):
        name = f"page-001-panel-{i:02d}-view-01.png"
        (proj_dir / name).write_bytes(_sample_png())
        urls.append(f"/outputs/{proj_id}/{name}")

    (proj_dir / "project.json").write_text(
        json.dumps(
            {
                "project_id": proj_id,
                "request": {"brief": "Manga test"},
                "plan": {"title": "Manga Test", "style": "japanese_manga", "pages": []},
                "images": urls,
            }
        ),
        encoding="utf-8",
    )

    cbz_path, media = service.export_project(proj_id, "cbz", layout="comic_4panel")
    assert media == "application/vnd.comicbook+zip"
    assert cbz_path.exists()
    with zipfile.ZipFile(cbz_path, "r") as zf:
        names = zf.namelist()
        assert "0001.png" in names
        assert "ComicInfo.xml" in names
        assert "<PageCount>1</PageCount>" in zf.read("ComicInfo.xml").decode("utf-8")
