from io import BytesIO
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageOps

_LAYOUTS_PATH = Path(__file__).resolve().parent / "data" / "manga_layouts.json"
_LAYOUTS: dict[str, dict[str, Any]] = json.loads(_LAYOUTS_PATH.read_text(encoding="utf-8"))

_DEFAULT_BY_COUNT = {
    1: "splash_page",
    2: "full_bleed",
    3: "full_bleed",
    4: "comic_4panel",
    5: "standard_5panel",
    6: "standard_6panel",
}


def list_layouts() -> list[dict[str, Any]]:
    """Return summary metadata for all 11 manga page layouts."""
    return [
        {
            "layout_id": item["layout_id"],
            "label": item["label"],
            "canvas": item["canvas"],
            "width": item["width"],
            "height": item["height"],
            "panel_count": len(item["panels"]),
        }
        for item in _LAYOUTS.values()
    ]


def get_layout(layout_id: str) -> dict[str, Any]:
    if layout_id not in _LAYOUTS:
        raise ValueError(f"Unknown manga layout: {layout_id}")
    return _LAYOUTS[layout_id]


def select_layout(panel_count: int, layout_id: str | None = None) -> dict[str, Any]:
    """Select an explicit layout or pick the best matching layout for the panel count."""
    if layout_id and layout_id != "auto":
        return get_layout(layout_id)
    clamped = max(1, min(6, panel_count))
    return _LAYOUTS[_DEFAULT_BY_COUNT[clamped]]


def _abs_yxyx_to_xyxy(bbox: list[int], width: int, height: int) -> tuple[int, int, int, int]:
    y1, x1, y2, x2 = bbox
    cx, cy = width // 2, height // 2
    return (
        max(0, min(width, x1 + cx)),
        max(0, min(height, y1 + cy)),
        max(0, min(width, x2 + cx)),
        max(0, min(height, y2 + cy)),
    )


def compose_manga_page(panel_images: list[bytes], layout_id: str | None = None) -> bytes:
    """Composite individual panel images into a framed multi-panel manga page."""
    if not panel_images:
        raise ValueError("At least one panel image is required")
    layout = select_layout(len(panel_images), layout_id)
    width = int(layout["width"])
    height = int(layout["height"])
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    slots = layout["panels"]
    for img_bytes, slot in zip(panel_images, slots):
        x1, y1, x2, y2 = _abs_yxyx_to_xyxy(slot["bbox_abs_centralized_yxyx"], width, height)
        box_w, box_h = max(16, x2 - x1), max(16, y2 - y1)
        panel_img = Image.open(BytesIO(img_bytes)).convert("RGB")
        fitted = ImageOps.fit(panel_img, (box_w, box_h), method=Image.Resampling.LANCZOS)
        canvas.paste(fitted, (x1, y1))
        draw.rectangle((x1, y1, x2 - 1, y2 - 1), outline=(15, 15, 15), width=4)

    out = BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()


def build_moss5b_prompt_json(
    title: str,
    panels: list[dict[str, Any]],
    layout_id: str | None = None,
    style_hint: str = "manga sequential art, crisp black ink linework",
) -> tuple[str, dict[str, Any]]:
    """Build MOSS-Image-5B structured JSON layout prompt using abs_centralized yxyx coordinates."""
    layout = select_layout(len(panels), layout_id)
    slots = layout["panels"]
    items: list[dict[str, Any]] = []

    for idx, slot in enumerate(slots):
        panel_data = panels[idx] if idx < len(panels) else (panels[-1] if panels else {})
        scene_prompt = str(panel_data.get("prompt") or panel_data.get("description") or slot.get("role") or f"Panel {idx + 1}").strip()
        items.append({
            "label": "object",
            "caption": f"{slot.get('role', f'Panel {idx + 1}')}: {scene_prompt}",
            "bbox": slot["bbox_abs_centralized_yxyx"],
        })
        dialogue = panel_data.get("dialogue") or []
        narration = str(panel_data.get("narration") or "").strip()
        text_line = str(dialogue[0]).strip() if dialogue else narration
        if text_line and slot.get("text_bbox_abs_centralized_yxyx"):
            items.append({
                "label": "text",
                "caption": "white speech bubble with clean dark lettering",
                "text": text_line[:60],
                "bbox": slot["text_bbox_abs_centralized_yxyx"],
            })

    payload = {
        "summary": {
            "meta": ["manga page", layout["canvas"], style_hint],
            "canvas": layout["canvas"],
            "caption": f"{title} — {layout['label']}",
        },
        "bbox_coord_space": "abs_centralized",
        "bbox_format": "yxyx",
        "items": items,
    }
    return json.dumps(payload, ensure_ascii=False), layout
