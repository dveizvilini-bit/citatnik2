import io
import math
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFont

WIDTH = 1200
HEIGHT = 600
AVATAR_WIDTH = 460
TEXT_LEFT = 40
TEXT_RIGHT = WIDTH - AVATAR_WIDTH - 40  # 700
TEXT_WIDTH = TEXT_RIGHT - TEXT_LEFT
TEXT_CENTER_X = (TEXT_LEFT + TEXT_RIGHT) // 2

BG_COLOR = (250, 248, 243)
TEXT_COLOR = (22, 22, 22)
SIGNATURE_COLOR = (115, 112, 105)
PLACEHOLDER_COLOR = (222, 218, 209)
PLACEHOLDER_FG = (165, 160, 150)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE_DIR, "fonts")

FONT_CANDIDATES = {
    "regular": [
        r"C:\Windows\Fonts\arial.ttf",
        os.path.join(FONT_DIR, "DejaVuSans.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    ],
    "bold": [
        r"C:\Windows\Fonts\arialbd.ttf",
        os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ],
    "italic": [
        r"C:\Windows\Fonts\ariali.ttf",
        os.path.join(FONT_DIR, "DejaVuSans-Oblique.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Italic.ttf",
    ],
    "serif": [
        r"C:\Windows\Fonts\times.ttf",
        os.path.join(FONT_DIR, "DejaVuSerif.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
    ],
    "serif_bold": [
        r"C:\Windows\Fonts\timesbd.ttf",
        os.path.join(FONT_DIR, "DejaVuSerif-Bold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    ],
    "serif_italic": [
        r"C:\Windows\Fonts\timesi.ttf",
        os.path.join(FONT_DIR, "DejaVuSerif-Italic.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf",
    ],
}

# (path, is_color_font)
EMOJI_FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\seguiemj.ttf", True),
    (os.path.join(FONT_DIR, "NotoColorEmoji.ttf"), True),
    ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", True),
    (os.path.join(FONT_DIR, "NotoEmoji-Regular.ttf"), False),
    ("/usr/share/fonts/truetype/noto/NotoEmoji-Regular.ttf", False),
]

_emoji_cache = {}


def load_font(kind, size):
    for path in FONT_CANDIDATES[kind]:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default(size)


def load_emoji_font(size):
    """Return (font_or_None, is_color). Cached per size."""
    if size in _emoji_cache:
        return _emoji_cache[size]
    result = (None, False)
    for path, is_color in EMOJI_FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                result = (ImageFont.truetype(path, size), is_color)
                break
            except Exception:
                continue
    _emoji_cache[size] = result
    return result


def _is_emoji_char(ch):
    cp = ord(ch)
    return (
        0x1F000 <= cp <= 0x1FAFF
        or 0x2600 <= cp <= 0x27BF
        or 0x2300 <= cp <= 0x23FF
        or 0x2B00 <= cp <= 0x2BFF
        or 0x2190 <= cp <= 0x21FF
        or cp in (0x203C, 0x2049, 0x2122, 0x2139, 0x00A9, 0x00AE, 0x3030, 0x303D)
    )


def split_segments(text):
    """Split text into (segment, is_emoji) runs, keeping ZWJ sequences,
    skin-tone modifiers, variation selectors and flags together."""
    segments = []
    cur = ""
    cur_emoji = False
    for ch in text:
        cp = ord(ch)
        is_modifier = cp in (0xFE0F, 0x200D, 0x20E3) or 0x1F3FB <= cp <= 0x1F3FF
        em = cur_emoji if is_modifier and cur else _is_emoji_char(ch)
        if cur and em != cur_emoji:
            segments.append((cur, cur_emoji))
            cur = ch
            cur_emoji = em
        else:
            cur += ch
            cur_emoji = cur_emoji or em
    if cur:
        segments.append((cur, cur_emoji))
    return segments


def _clean_emoji(seg):
    # Pillow without libraqm shaping cannot compose ZWJ sequences or skin
    # tones; drawing their parts separately shows stray marks. Dropping the
    # joiner/modifier codepoints leaves clean component glyphs instead.
    return "".join(
        ch for ch in seg if ch != "\u200d" and not (0x1F3FB <= ord(ch) <= 0x1F3FF)
    )


def measure_width(draw, text, font, emoji_font):
    total = 0.0
    for seg, is_emoji in split_segments(text):
        if is_emoji:
            seg = _clean_emoji(seg)
            if not seg:
                continue
        seg_font = emoji_font if (is_emoji and emoji_font is not None) else font
        total += draw.textlength(seg, font=seg_font)
    return total


def draw_text_line(draw, text, x, y, font, emoji_info, fill):
    emoji_font, is_color = emoji_info
    cursor = x
    for seg, is_emoji in split_segments(text):
        if is_emoji:
            seg = _clean_emoji(seg)
            if not seg:
                continue
        if is_emoji and emoji_font is not None:
            if is_color:
                draw.text((cursor, y), seg, font=emoji_font, fill=fill, embedded_color=True)
            else:
                draw.text((cursor, y), seg, font=emoji_font, fill=fill)
            cursor += draw.textlength(seg, font=emoji_font)
        else:
            draw.text((cursor, y), seg, font=font, fill=fill)
            cursor += draw.textlength(seg, font=font)
    return cursor - x


def wrap_text(draw, text, font, emoji_font, max_width):
    lines = []
    for paragraph in text.split("\n"):
        paragraph = " ".join(paragraph.split())
        if not paragraph:
            continue
        current = ""
        for word in paragraph.split(" "):
            # Break a single word longer than the whole line by characters.
            while measure_width(draw, word, font, emoji_font) > max_width and len(word) > 1:
                cut = 1
                while cut < len(word) and measure_width(draw, word[: cut + 1], font, emoji_font) <= max_width:
                    cut += 1
                if current:
                    lines.append(current)
                    current = ""
                lines.append(word[:cut])
                word = word[cut:]
            candidate = f"{current} {word}".strip()
            if measure_width(draw, candidate, font, emoji_font) <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def fit_quote(draw, text, max_height=360, font_kind="regular"):
    size = 58
    while size > 26:
        font = load_font(font_kind, size)
        emoji_info = load_emoji_font(size)
        lines = wrap_text(draw, text, font, emoji_info[0], TEXT_WIDTH)
        line_height = int(size * 1.35)
        if len(lines) * line_height <= max_height:
            return font, emoji_info, lines, line_height
        size -= 4
    font = load_font(font_kind, size)
    emoji_info = load_emoji_font(size)
    lines = wrap_text(draw, text, font, emoji_info[0], TEXT_WIDTH)
    # Last resort: keep as many lines as fit and mark the cut with an ellipsis.
    line_height = int(size * 1.35)
    limit = max(1, min(8, max_height // line_height))
    if len(lines) > limit:
        lines = lines[:limit]
        lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
    return font, emoji_info, lines, line_height


def cover_avatar(avatar_bytes, width=AVATAR_WIDTH, height=HEIGHT):
    image = Image.open(io.BytesIO(avatar_bytes)).convert("L").convert("RGB")
    image = ImageEnhance.Contrast(image).enhance(1.08)
    image = ImageEnhance.Brightness(image).enhance(1.02)

    target_ratio = width / height
    img_ratio = image.width / image.height
    if img_ratio > target_ratio:
        new_width = int(image.height * target_ratio)
        left = (image.width - new_width) // 2
        image = image.crop((left, 0, left + new_width, image.height))
    elif img_ratio < target_ratio:
        new_height = int(image.width / target_ratio)
        # Faces usually sit in the upper part of a profile photo.
        top = int((image.height - new_height) * 0.25)
        image = image.crop((0, top, image.width, top + new_height))
    return image.resize((width, height), Image.LANCZOS)


def draw_placeholder(draw, display_name, x0=None):
    if x0 is None:
        x0 = WIDTH - AVATAR_WIDTH
    draw.rectangle([x0, 0, WIDTH, HEIGHT], fill=PLACEHOLDER_COLOR)
    name = display_name.lstrip("@").strip()
    initials = "".join(part[0] for part in name.replace("_", " ").split()[:2]).upper() or "?"
    font = load_font("bold", 150)
    bbox = draw.textbbox((0, 0), initials, font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    cx = x0 + AVATAR_WIDTH // 2
    cy = HEIGHT // 2
    draw.text((cx - w / 2 - bbox[0], cy - h / 2 - bbox[1]), initials, font=font, fill=PLACEHOLDER_FG)


def decode_content_image(content_bytes):
    """Decode a quoted photo/sticker to RGBA (first frame for animated WebP)."""
    if not content_bytes:
        return None
    try:
        img = Image.open(io.BytesIO(content_bytes))
        img.seek(0)
        img.load()
        img = img.convert("RGBA")
        img.thumbnail((1400, 1400), Image.LANCZOS)
        return img
    except Exception:
        return None


def fit_content_image(img, max_w, max_h):
    scale = min(max_w / img.width, max_h / img.height)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    return img.resize(size, Image.LANCZOS)


def apply_circle_mask(img):
    """Crop content to an inscribed circle (for Telegram video notes)."""
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, img.width - 1, img.height - 1], fill=255)
    alpha = img.split()[3] if img.mode == "RGBA" else Image.new("L", img.size, 255)
    img.putalpha(ImageChops.multiply(alpha, mask))
    return img


def apply_right_fade(image):
    """Smoothly fade the avatar's right edge into the black background."""
    fade_start = AVATAR_WIDTH - 180
    mask = Image.new("L", (AVATAR_WIDTH, HEIGHT), 0)
    mask_draw = ImageDraw.Draw(mask)
    for x in range(fade_start, AVATAR_WIDTH):
        alpha = int(255 * (x - fade_start) / (AVATAR_WIDTH - 1 - fade_start))
        mask_draw.line([(x, 0), (x, HEIGHT)], fill=alpha)
    image.paste(Image.new("RGB", (AVATAR_WIDTH, HEIGHT), (0, 0, 0)), (0, 0), mask)


def draw_newspaper_header(draw, center_x):
    font = load_font("serif_bold", 44)
    title = "ЦИТАТНИК"
    w = draw.textlength(title, font=font)
    draw.text((center_x - w / 2, 48), title, font=font, fill=(60, 48, 32))
    draw.line([(TEXT_LEFT, 108), (TEXT_RIGHT, 108)], fill=(60, 48, 32), width=2)
    draw.line([(TEXT_LEFT, 115), (TEXT_RIGHT, 115)], fill=(60, 48, 32), width=1)


def draw_newspaper_frame(draw):
    draw.rectangle([14, 14, WIDTH - 15, HEIGHT - 15], outline=(60, 48, 32), width=2)
    draw.rectangle([22, 22, WIDTH - 23, HEIGHT - 23], outline=(60, 48, 32), width=1)


def _render_meme(quote_text: str, display_name: str, avatar_bytes: bytes | None, dark: bool = False, content_bytes: bytes | None = None, circle_content: bool = False, newspaper: bool = False, return_layout: bool = False):
    bg_color = (0, 0, 0) if dark else BG_COLOR
    text_color = (245, 245, 245) if dark else TEXT_COLOR
    signature_color = (170, 170, 170) if dark else SIGNATURE_COLOR
    if newspaper:
        bg_color = (243, 234, 216)
        text_color = (35, 30, 22)
        signature_color = (95, 82, 62)
    text_center_x = (AVATAR_WIDTH + 40 + WIDTH - 40) // 2 if dark else TEXT_CENTER_X
    avatar_x = 0 if dark else WIDTH - AVATAR_WIDTH

    image = Image.new("RGB", (WIDTH, HEIGHT), bg_color)
    draw = ImageDraw.Draw(image)

    if avatar_bytes:
        try:
            image.paste(cover_avatar(avatar_bytes), (avatar_x, 0))
        except Exception:
            draw_placeholder(draw, display_name, avatar_x)
    else:
        draw_placeholder(draw, display_name, avatar_x)
    if dark:
        apply_right_fade(image)
    if newspaper:
        draw_newspaper_header(draw, text_center_x)

    quote = " ".join(quote_text.split()).strip()
    content_image = decode_content_image(content_bytes)
    layout = None

    if content_image is not None:
        # Layout: quote text (if any), then the photo/sticker at a readable
        # size, then the signature.
        if quote:
            font, emoji_info, lines, line_height = fit_quote(draw, quote, max_height=120 if newspaper else 170, font_kind="serif" if newspaper else "regular")
            text_h = len(lines) * line_height
            fitted = fit_content_image(content_image, 600, 200 if newspaper else 250)
            gap = 18
        else:
            font, emoji_info, lines, line_height = load_font("regular", 58), load_emoji_font(58), [], 78
            text_h = 0
            fitted = fit_content_image(content_image, 600, 360 if newspaper else 430)
            gap = 0
        if circle_content:
            fitted = apply_circle_mask(fitted)
        block_h = text_h + gap + fitted.height + 14 + 48
        y = max(145, (HEIGHT - block_h) // 2) if newspaper else (HEIGHT - block_h) // 2
        for line in lines:
            w = measure_width(draw, line, font, emoji_info[0])
            draw_text_line(draw, line, text_center_x - w / 2, y, font, emoji_info, text_color)
            y += line_height
        content_y = y + gap
        content_x = text_center_x - fitted.width // 2
        layout = (content_x, content_y, fitted.width, fitted.height)
        image.paste(fitted, (content_x, content_y), fitted)
        sig_y = content_y + fitted.height + 14
    else:
        font, emoji_info, lines, line_height = fit_quote(draw, quote, max_height=260 if newspaper else 360, font_kind="serif" if newspaper else "regular")
        block_height = len(lines) * line_height
        y = max(150, (HEIGHT - block_height) // 2 - 30) if newspaper else (HEIGHT - block_height) // 2 - 30
        for line in lines:
            w = measure_width(draw, line, font, emoji_info[0])
            draw_text_line(draw, line, text_center_x - w / 2, y, font, emoji_info, text_color)
            y += line_height
        sig_y = y + 18

    signature = f"— {display_name.strip()} —"
    sig_size = 34
    sig_font = load_font("serif_italic" if newspaper else "italic", sig_size)
    sig_emoji = load_emoji_font(sig_size)
    # Shrink the signature if a long name does not fit the text area.
    while measure_width(draw, signature, sig_font, sig_emoji[0]) > TEXT_WIDTH and sig_size > 20:
        sig_size -= 2
        sig_font = load_font("serif_italic" if newspaper else "italic", sig_size)
        sig_emoji = load_emoji_font(sig_size)
    w = measure_width(draw, signature, sig_font, sig_emoji[0])
    draw_text_line(draw, signature, text_center_x - w / 2, sig_y, sig_font, sig_emoji, signature_color)
    if newspaper:
        draw_newspaper_frame(draw)

    out = io.BytesIO()
    image.save(out, format="PNG")
    out.seek(0)
    if return_layout:
        return out, layout
    return out


def render_meme_animated(quote_text: str, display_name: str, avatar_bytes: bytes | None, frame_bytes_list: list[bytes], dark: bool = False, circle_content: bool = False, newspaper: bool = False, fps: int = 10) -> io.BytesIO:
    """Animated variant: quote content (video/GIF frames) animates inside the card.

    The static card is rendered once with a transparent placeholder, then each
    video frame is composited into the reserved content box using a shared
    palette, which is much faster than re-rendering the whole card per frame.
    """
    if not frame_bytes_list:
        raise ValueError("no frames")
    first = decode_content_image(frame_bytes_list[0])
    if first is None:
        raise ValueError("undecodable frame")
    dummy = io.BytesIO()
    Image.new("RGBA", first.size, (0, 0, 0, 0)).save(dummy, format="PNG")
    base_bytes, layout = _render_meme(
        quote_text, display_name, avatar_bytes, dark=dark,
        content_bytes=dummy.getvalue(), circle_content=circle_content, newspaper=newspaper, return_layout=True,
    )
    if layout is None:
        raise ValueError("no content layout")
    content_x, content_y, box_w, box_h = layout
    base = Image.open(io.BytesIO(base_bytes.getvalue())).convert("RGB")
    # Build the shared palette from a card with the first frame composited in,
    # so saturated video colors survive quantization (the blank base alone is
    # almost grayscale and would crush them).
    first_fitted = fit_content_image(first, box_w, box_h)
    if circle_content:
        first_fitted = apply_circle_mask(first_fitted)
    palette_canvas = base.copy()
    palette_canvas.paste(first_fitted, (content_x, content_y), first_fitted)
    palette_source = palette_canvas.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)

    frames = []
    for frame_bytes in frame_bytes_list:
        frame_img = decode_content_image(frame_bytes)
        if frame_img is None:
            continue
        fitted = fit_content_image(frame_img, box_w, box_h)
        if circle_content:
            fitted = apply_circle_mask(fitted)
        canvas = base.copy()
        canvas.paste(fitted, (content_x, content_y), fitted)
        frames.append(canvas.quantize(colors=256, palette=palette_source))
    if not frames:
        raise ValueError("no decodable frames")
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=max(1, int(1000 / fps)), loop=0, optimize=True)
    out.seek(0)
    return out


def render_meme(quote_text: str, display_name: str, avatar_bytes: bytes | None, content_bytes: bytes | None = None, circle_content: bool = False) -> io.BytesIO:
    """Light card: quote on the left, avatar on the right, author below."""
    return _render_meme(quote_text, display_name, avatar_bytes, dark=False, content_bytes=content_bytes, circle_content=circle_content)


def render_meme_dark(quote_text: str, display_name: str, avatar_bytes: bytes | None, content_bytes: bytes | None = None, circle_content: bool = False) -> io.BytesIO:
    """Dark mirrored card: avatar on the left fading into black, quote on the right."""
    return _render_meme(quote_text, display_name, avatar_bytes, dark=True, content_bytes=content_bytes, circle_content=circle_content)


def render_meme_newspaper(quote_text: str, display_name: str, avatar_bytes: bytes | None, content_bytes: bytes | None = None, circle_content: bool = False) -> io.BytesIO:
    """Newspaper card: masthead, serif quote on paper, avatar right, author below."""
    return _render_meme(quote_text, display_name, avatar_bytes, dark=False, content_bytes=content_bytes, circle_content=circle_content, newspaper=True)


HUMILIATION_TEMPLATE = os.path.join(BASE_DIR, "boy_kisser.gif")
HUMILIATION_TEXT = "я милый фембойчик :3"
# Face oval of the cat in the template, as fractions of width/height.
FACE_BOX = (0.096, 0.104, 0.904, 0.711)


def _cover_color_image(image, width, height):
    target_ratio = width / height
    img_ratio = image.width / image.height
    if img_ratio > target_ratio:
        new_width = int(image.height * target_ratio)
        left = (image.width - new_width) // 2
        image = image.crop((left, 0, left + new_width, image.height))
    elif img_ratio < target_ratio:
        new_height = int(image.width / target_ratio)
        top = int((image.height - new_height) * 0.25)
        image = image.crop((0, top, image.width, top + new_height))
    return image.resize((width, height), Image.LANCZOS)


def _make_face_avatar(display_name: str, avatar_bytes: bytes | None, box_w: int, box_h: int):
    try:
        if not avatar_bytes:
            raise ValueError("no avatar")
        face = _cover_color_image(Image.open(io.BytesIO(avatar_bytes)).convert("RGB"), box_w, box_h).convert("RGBA")
    except Exception:
        face = Image.new("RGBA", (box_w, box_h), PLACEHOLDER_COLOR + (255,))
        draw = ImageDraw.Draw(face)
        name = display_name.lstrip("@").strip()
        initials = "".join(part[0] for part in name.replace("_", " ").split()[:2]).upper() or "?"
        font = load_font("bold", max(24, box_h // 3))
        bbox = draw.textbbox((0, 0), initials, font=font)
        draw.text(((box_w - (bbox[2] - bbox[0])) / 2 - bbox[0], (box_h - (bbox[3] - bbox[1])) / 2 - bbox[1]), initials, font=font, fill=PLACEHOLDER_FG + (255,))
    # Circular/oval crop to the cat face shape
    mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, box_w - 1, box_h - 1], fill=255)
    face.putalpha(ImageChops.multiply(face.split()[3], mask))
    # Blush on both cheeks
    overlay = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for cx in (int(box_w * 0.20), int(box_w * 0.80)):
        cy = int(box_h * 0.68)
        od.ellipse([cx - box_w // 12, cy - box_h // 22, cx + box_w // 12, cy + box_h // 22], fill=(255, 105, 150, 150))
    face.alpha_composite(overlay)
    return face


HUMILIATION_TEMPLATES = [
    ("boy_kisser.gif", [(0, FACE_BOX, True)], True),
    ("boy_kisser_dance.gif", [
        (0, (0.159, 0.082, 0.659, 0.418), True),
        (6, (0.159, 0.091, 0.673, 0.432), True),
        (11, (0.191, 0.091, 0.691, 0.445), True),
        (17, (0.173, 0.100, 0.682, 0.445), True),
        (22, (0.191, 0.114, 0.736, 0.491), True),
        (28, (0.236, 0.136, 0.782, 0.523), True),
        (33, (0.250, 0.127, 0.795, 0.509), True),
        (39, (0.236, 0.136, 0.782, 0.523), True),
    ], True),
    ("boy_kisser_furry.gif", [
        (0, (0.110, 0.123, 0.392, 0.358), True),
        (12, (0.120, 0.123, 0.402, 0.369), True),
        (25, (0.131, 0.134, 0.412, 0.380), True),
        (37, (0.151, 0.157, 0.392, 0.392), True),
        (49, (0.141, 0.168, 0.402, 0.436), True),
        (61, (0.161, 0.190, 0.432, 0.470), True),
        (74, (0.141, 0.179, 0.412, 0.447), True),
        (86, (0.171, 0.201, 0.442, 0.481), True),
    ], True),
    ("humiliate_sauna.jpg", [(0, (0.445, 0.195, 0.585, 0.335), True)], False),
    ("humiliate_child.jpg", [(0, (0.305, 0.075, 0.695, 0.455), True)], False),
]


def _avatar_source(display_name: str, avatar_bytes: bytes | None, size: int = 512):
    try:
        if not avatar_bytes:
            raise ValueError("no avatar")
        return _cover_color_image(Image.open(io.BytesIO(avatar_bytes)).convert("RGB"), size, size).convert("RGBA")
    except Exception:
        img = Image.new("RGBA", (size, size), PLACEHOLDER_COLOR + (255,))
        draw = ImageDraw.Draw(img)
        name = display_name.lstrip("@").strip()
        initials = "".join(part[0] for part in name.replace("_", " ").split()[:2]).upper() or "?"
        font = load_font("bold", size // 3)
        bbox = draw.textbbox((0, 0), initials, font=font)
        draw.text(((size - (bbox[2] - bbox[0])) / 2 - bbox[0], (size - (bbox[3] - bbox[1])) / 2 - bbox[1]), initials, font=font, fill=PLACEHOLDER_FG + (255,))
        return img


def _finish_face(face):
    box_w, box_h = face.size
    mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, box_w - 1, box_h - 1], fill=255)
    face.putalpha(ImageChops.multiply(face.split()[3], mask))
    overlay = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for cx in (int(box_w * 0.20), int(box_w * 0.80)):
        cy = int(box_h * 0.68)
        od.ellipse([cx - box_w // 12, cy - box_h // 22, cx + box_w // 12, cy + box_h // 22], fill=(255, 105, 150, 150))
    face.alpha_composite(overlay)
    return face


def _track_box(track, frame_idx, width, height):
    """Interpolated (x0, y0, x1, y1, visible) face box for a frame."""
    def px(box):
        return (int(box[0] * width), int(box[1] * height), int(box[2] * width), int(box[3] * height))
    if frame_idx <= track[0][0]:
        return (*px(track[0][1]), track[0][2])
    if frame_idx >= track[-1][0]:
        return (*px(track[-1][1]), track[-1][2])
    for (i0, b0, v0), (i1, b1, v1) in zip(track, track[1:]):
        if i0 <= frame_idx <= i1:
            t = (frame_idx - i0) / (i1 - i0) if i1 > i0 else 0.0
            if v0 and v1:
                box = tuple(b0[k] + (b1[k] - b0[k]) * t for k in range(4))
                return (*px(box), True)
            if v0:
                return (*px(b0), t < 0.5)
            if v1:
                return (*px(b1), t >= 0.5)
            return (*px(b0), False)
    return (*px(track[-1][1]), track[-1][2])


def render_humiliation_gif(display_name: str, avatar_bytes: bytes | None, template_name: str | None = None, only_photos: bool = False) -> io.BytesIO:
    """Random boy-kisser template GIF: avatar oval tracks the cat face frame by frame,
    with blush, and the caption on top."""
    available = [
        (name, track, with_text) for name, track, with_text in HUMILIATION_TEMPLATES
        if os.path.exists(os.path.join(BASE_DIR, name)) and (template_name is None or name == template_name) and (not only_photos or name.startswith("humiliate_"))
    ]
    if not available:
        raise FileNotFoundError("no humiliation template found")
    name, track, with_text = random.choice(available)
    template = Image.open(os.path.join(BASE_DIR, name))
    src_w, src_h = template.size
    scale = max(1.0, 498 / src_w)
    width, height = round(src_w * scale), round(src_h * scale)
    font = load_font("bold", max(18, int(width * 0.064)))
    source = _avatar_source(display_name, avatar_bytes, 512)

    total = getattr(template, "n_frames", 1)
    step = 2 if total > 60 else 1
    frames = []
    durations = []
    palette_source = None
    for i in range(0, total, step):
        template.seek(i)
        frame = template.convert("RGBA")
        if scale != 1.0:
            frame = frame.resize((width, height), Image.NEAREST)
        x0, y0, x1, y1, visible = _track_box(track, i, width, height)
        if visible and x1 > x0 and y1 > y0:
            face = _finish_face(_cover_color_image(source.convert("RGB"), x1 - x0, y1 - y0).convert("RGBA"))
            frame.paste(face, (x0, y0), face)
        if with_text:
            draw = ImageDraw.Draw(frame)
            tw = draw.textlength(HUMILIATION_TEXT, font=font)
            draw.text(
                ((width - tw) / 2, int(height * 0.012)), HUMILIATION_TEXT,
                font=font, fill=(255, 105, 180, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255),
            )
        rgb = frame.convert("RGB")
        if palette_source is None:
            palette_source = rgb.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            frames.append(palette_source)
        else:
            frames.append(rgb.quantize(colors=256, palette=palette_source))
        durations.append((template.info.get("duration") or 100) * step)
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


ROFL_TITLES = {
    "clown": ("я клоун :3", (255, 90, 90, 255)),
    "cat": ("я котик :3", (255, 160, 90, 255)),
    "sigma": ("я сигма :3", (255, 255, 255, 255)),
    "cry": ("я плакса :3", (130, 205, 255, 255)),
    "nyasha": ("я няша :3", (255, 105, 180, 255)),
}


def _avatar_square(display_name: str, avatar_bytes: bytes | None, size: int = 640):
    try:
        if not avatar_bytes:
            raise ValueError("no avatar")
        return _cover_color_image(Image.open(io.BytesIO(avatar_bytes)).convert("RGB"), size, size).convert("RGBA")
    except Exception:
        img = Image.new("RGBA", (size, size), PLACEHOLDER_COLOR + (255,))
        draw = ImageDraw.Draw(img)
        name = display_name.lstrip("@").strip()
        initials = "".join(part[0] for part in name.replace("_", " ").split()[:2]).upper() or "?"
        font = load_font("bold", size // 3)
        bbox = draw.textbbox((0, 0), initials, font=font)
        draw.text(((size - (bbox[2] - bbox[0])) / 2 - bbox[0], (size - (bbox[3] - bbox[1])) / 2 - bbox[1]), initials, font=font, fill=PLACEHOLDER_FG + (255,))
        return img


def _draw_heart(draw, cx, cy, s, fill):
    pts = []
    for deg in range(0, 360, 8):
        t = math.radians(deg)
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 16, cy - y * s / 16))
    draw.polygon(pts, fill=fill)


def _draw_sparkle(draw, cx, cy, s, fill):
    draw.polygon(
        [(cx, cy - s), (cx + s // 4, cy - s // 4), (cx + s, cy), (cx + s // 4, cy + s // 4),
         (cx, cy + s), (cx - s // 4, cy + s // 4), (cx - s, cy), (cx - s // 4, cy - s // 4)],
        fill=fill,
    )


def render_rofl_image(kind: str, display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Square funny picture: author's avatar with drawn accessories and a caption."""
    size = 640
    img = _avatar_square(display_name, avatar_bytes, size)
    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    if kind == "clown":
        rainbow = [(255, 60, 60, 255), (255, 150, 40, 255), (255, 220, 60, 255), (80, 200, 90, 255), (70, 140, 255, 255), (170, 100, 255, 255)]
        for i, color in enumerate(rainbow):
            fx = 0.10 + 0.80 * i / (len(rainbow) - 1)
            fy = 0.26 - 0.13 * math.sin(math.pi * i / (len(rainbow) - 1))
            r = int(size * 0.11)
            d.ellipse([fx * size - r, fy * size - r, fx * size + r, fy * size + r], fill=color)
        for fx in (0.07, 0.93):
            r = int(size * 0.12)
            d.ellipse([fx * size - r, 0.40 * size - r, fx * size + r, 0.40 * size + r], fill=rainbow[0] if fx < 0.5 else rainbow[-1])
        r = int(size * 0.075)
        d.ellipse([0.5 * size - r, 0.60 * size - r, 0.5 * size + r, 0.60 * size + r], fill=(255, 40, 40, 255))
        d.arc([0.38 * size, 0.60 * size, 0.62 * size, 0.82 * size], start=15, end=165, fill=(220, 40, 40, 255), width=max(4, size // 80))
    elif kind == "cat":
        for left in (True, False):
            if left:
                ear = [(0.03 * size, 0.30 * size), (0.15 * size, 0.03 * size), (0.35 * size, 0.24 * size)]
                inner = [(0.10 * size, 0.24 * size), (0.16 * size, 0.11 * size), (0.27 * size, 0.22 * size)]
            else:
                ear = [(0.97 * size, 0.30 * size), (0.85 * size, 0.03 * size), (0.65 * size, 0.24 * size)]
                inner = [(0.90 * size, 0.24 * size), (0.84 * size, 0.11 * size), (0.73 * size, 0.22 * size)]
            d.polygon(ear, fill=(70, 70, 80, 255))
            d.polygon(inner, fill=(255, 150, 180, 255))
        for side in (-1, 1):
            cx = 0.5 * size + side * 0.24 * size
            for dy in (-0.05, 0.0, 0.05):
                d.line([(cx, 0.62 * size + dy * size), (cx + side * 0.24 * size, (0.62 + dy * 1.4) * size)], fill=(30, 30, 30, 255), width=max(3, size // 128))
        for fx in (0.20, 0.80):
            d.ellipse([(fx - 0.055) * size, 0.64 * size, (fx + 0.055) * size, 0.70 * size], fill=(255, 105, 150, 150))
        s = size * 0.028
        d.polygon([(0.5 * size - s, 0.615 * size), (0.5 * size + s, 0.615 * size), (0.5 * size, 0.645 * size)], fill=(255, 105, 150, 255))
    elif kind == "sigma":
        def lens(points):
            d.polygon([(fx * size, fy * size) for fx, fy in points], fill=(15, 15, 20, 255))
        lens([(0.06, 0.37), (0.40, 0.37), (0.44, 0.43), (0.44, 0.52), (0.38, 0.56), (0.10, 0.56), (0.06, 0.50)])
        lens([(0.94, 0.37), (0.60, 0.37), (0.56, 0.43), (0.56, 0.52), (0.62, 0.56), (0.90, 0.56), (0.94, 0.50)])
        d.rectangle([0.44 * size, 0.43 * size, 0.56 * size, 0.485 * size], fill=(15, 15, 20, 255))
        d.line([(0, 0.40 * size), (0.06 * size, 0.39 * size)], fill=(15, 15, 20, 255), width=max(4, size // 64))
        d.line([(size, 0.40 * size), (0.94 * size, 0.39 * size)], fill=(15, 15, 20, 255), width=max(4, size // 64))
        d.arc([0.42 * size, 0.66 * size, 0.58 * size, 0.78 * size], start=200, end=340, fill=(20, 20, 20, 255), width=max(3, size // 96))
    elif kind == "cry":
        for fx in (0.35, 0.65):
            cx = fx * size
            pts = [(cx, 0.44 * size), (cx - 0.018 * size, 0.55 * size), (cx + 0.018 * size, 0.65 * size), (cx, 0.73 * size)]
            d.line(pts, fill=(110, 190, 255, 230), width=max(5, size // 56))
            for fy, r in ((0.52, 0.020), (0.64, 0.016), (0.75, 0.013)):
                d.ellipse([cx - r * size, fy * size - r * size * 1.4, cx + r * size, fy * size + r * size * 1.4], fill=(140, 210, 255, 230))
        d.arc([0.42 * size, 0.70 * size, 0.58 * size, 0.84 * size], start=200, end=340, fill=(30, 30, 30, 255), width=max(3, size // 96))
    elif kind == "nyasha":
        for fx, fy, s in ((0.13, 0.20, 0.055), (0.87, 0.18, 0.045), (0.15, 0.82, 0.042), (0.85, 0.84, 0.058), (0.92, 0.52, 0.035)):
            _draw_heart(d, fx * size, fy * size, s * size, (255, 80, 140, 255))
        for fx, fy in ((0.78, 0.10), (0.10, 0.60), (0.30, 0.08)):
            _draw_sparkle(d, fx * size, fy * size, int(size * 0.035), (255, 220, 80, 255))
        for fx in (0.20, 0.80):
            d.ellipse([(fx - 0.065) * size, 0.63 * size, (fx + 0.065) * size, 0.71 * size], fill=(255, 105, 150, 170))

    img.alpha_composite(overlay)
    draw = ImageDraw.Draw(img)
    draw.rectangle([6, 6, size - 7, size - 7], outline=(255, 255, 255, 255), width=4)
    title, color = ROFL_TITLES[kind]
    font = load_font("bold", int(size * 0.082))
    tw = draw.textlength(title, font=font)
    draw.text(((size - tw) / 2, size * 0.018), title, font=font, fill=color, stroke_width=3, stroke_fill=(0, 0, 0, 255))

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG")
    out.seek(0)
    return out


THEATRE_TEMPLATE = os.path.join(BASE_DIR, "theatre_audience.gif")
# Projection screen area in the template, as fractions of width/height.
THEATRE_SCREEN = (0.14, 0.06, 0.86, 0.48)


def _stage_insert(display_name: str, avatar_bytes: bytes | None, message_text: str, width: int, height: int):
    insert = Image.new("RGBA", (width, height), (245, 245, 245, 255))
    draw = ImageDraw.Draw(insert)
    draw.rectangle([0, 0, width - 1, height - 1], outline=(120, 120, 120, 255), width=3)
    pad = int(height * 0.14)
    avatar_d = int(height * 0.62)
    avatar_img = _avatar_source(display_name, avatar_bytes, 256).resize((avatar_d, avatar_d), Image.LANCZOS)
    mask = Image.new("L", (avatar_d, avatar_d), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, avatar_d - 1, avatar_d - 1], fill=255)
    avatar_img.putalpha(ImageChops.multiply(avatar_img.split()[3], mask))
    insert.paste(avatar_img, (pad, (height - avatar_d) // 2), avatar_img)

    text_x = pad + avatar_d + int(height * 0.14)
    text_w = width - text_x - pad
    name = display_name.strip() or "Неизвестный автор"
    name_size = int(height * 0.21)
    name_font = load_font("bold", name_size)
    while name_size > 10 and draw.textlength(name, font=name_font) > text_w:
        name_size -= 2
        name_font = load_font("bold", name_size)
    draw.text((text_x, int(height * 0.16)), name, font=name_font, fill=(60, 60, 60, 255))

    msg = " ".join(message_text.split()).strip()
    msg_size = int(height * 0.36)
    msg_font = load_font("bold", msg_size)
    while msg_size > 10 and draw.textlength(msg, font=msg_font) > text_w:
        msg_size -= 2
        msg_font = load_font("bold", msg_size)
    draw.text((text_x, int(height * 0.44)), msg, font=msg_font, fill=(15, 15, 15, 255))
    return insert


def render_theatre_gif(display_name: str, avatar_bytes: bytes | None, message_text: str) -> io.BytesIO:
    """Theatre template with the sender's message projected on the big screen."""
    template = Image.open(THEATRE_TEMPLATE)
    width, height = template.size
    sx0, sy0 = int(width * THEATRE_SCREEN[0]), int(height * THEATRE_SCREEN[1])
    sx1, sy1 = int(width * THEATRE_SCREEN[2]), int(height * THEATRE_SCREEN[3])
    insert = _stage_insert(display_name, avatar_bytes, message_text, sx1 - sx0, sy1 - sy0)

    total = getattr(template, "n_frames", 1)
    step = 2 if total > 60 else 1
    frames = []
    durations = []
    palette_source = None
    for i in range(0, total, step):
        template.seek(i)
        frame = template.convert("RGBA").copy()
        frame.paste(insert, (sx0, sy0))
        rgb = frame.convert("RGB")
        if palette_source is None:
            palette_source = rgb.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            frames.append(palette_source)
        else:
            frames.append(rgb.quantize(colors=256, palette=palette_source))
        durations.append((template.info.get("duration") or 100) * step)
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


BOTTLE_TEMPLATE = os.path.join(BASE_DIR, "bottle.webp")


def _keyout_white(img):
    img = img.convert("RGBA")
    r, g, b, _a = img.split()
    min_ch = ImageChops.darker(ImageChops.darker(r, g), b)
    alpha = ImageChops.invert(min_ch).point(lambda v: min(255, v * 6))
    img.putalpha(alpha)
    return img


def render_bottle_gif(display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Author's avatar bouncing on a small wine bottle, as a looping GIF."""
    size = 640
    bottle_src = _keyout_white(Image.open(BOTTLE_TEMPLATE))
    bottle_h = int(size * 0.66)
    bottle_w = round(bottle_src.width * bottle_h / bottle_src.height)
    bottle = bottle_src.resize((bottle_w, bottle_h), Image.LANCZOS)
    bottle_x = (size - bottle_w) // 2
    bottle_y = size - 20 - bottle_h

    avatar_d = int(size * 0.41)
    avatar_img = _avatar_source(display_name, avatar_bytes, 512).resize((avatar_d, avatar_d), Image.LANCZOS)

    base = Image.new("RGB", (size, size), (255, 255, 255))
    shadow = ImageDraw.Draw(base)
    shadow.ellipse([size // 2 - 110, size - 38, size // 2 + 110, size - 14], fill=(205, 205, 205))

    center_x = size // 2
    base_center_y = bottle_y + avatar_d // 2 - int(avatar_d * 0.13)
    frames = []
    durations = []
    palette_source = None
    frame_count = 16
    for i in range(frame_count):
        phase = i / frame_count
        hop = abs(math.sin(math.pi * phase * 2)) ** 0.85
        center_y = base_center_y - int(size * 0.10 * hop)
        frame = base.copy()
        frame.paste(bottle, (bottle_x, bottle_y), bottle)
        frame.paste(avatar_img, (center_x - avatar_d // 2, center_y - avatar_d // 2))
        if palette_source is None:
            palette_source = frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            frames.append(palette_source)
        else:
            frames.append(frame.quantize(colors=256, palette=palette_source))
        durations.append(75)
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


SOLDER_TEMPLATE = os.path.join(BASE_DIR, "soldering_iron.png")
SLAP_TEMPLATE = os.path.join(BASE_DIR, "slap_hand.gif")


def _keyout_green(img):
    img = img.convert("RGBA")
    r, g, b, a = img.split()
    excess = ImageChops.subtract(g, ImageChops.lighter(r, b))
    green_alpha = ImageChops.invert(excess).point(lambda v: min(255, v * 3))
    img.putalpha(ImageChops.multiply(a, green_alpha))
    return img


def render_solder_gif(quoted_display: str, quoted_avatar: bytes | None, sender_display: str, sender_avatar: bytes | None) -> io.BytesIO:
    """Left: quoted author's avatar (victim). Right: replier's avatar. Soldering iron
    between them jabs toward the left avatar with sparks on contact."""
    width, height = 960, 640
    avatar_d = 290
    left_box = (36, 175, 36 + avatar_d, 175 + avatar_d)
    right_box = (width - 36 - avatar_d, 175, width - 36, 175 + avatar_d)

    base = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(base)
    for box, disp, av in ((left_box, quoted_display, quoted_avatar), (right_box, sender_display, sender_avatar)):
        av_img = _avatar_source(disp, av, 512).resize((avatar_d, avatar_d), Image.LANCZOS)
        base.paste(av_img, (box[0], box[1]))
        draw.rectangle([box[0], box[1], box[2] - 1, box[3] - 1], outline=(90, 90, 90), width=3)

    iron_src = Image.open(SOLDER_TEMPLATE).convert("RGBA")
    iron_w = 360
    iron_h = round(iron_w * iron_src.height / iron_src.width)
    iron = iron_src.resize((iron_w, iron_h), Image.LANCZOS)
    tip_rel = (0.063, 0.545)
    center_y = (left_box[1] + left_box[3]) // 2
    iron_base_x = left_box[2] - int(iron_w * tip_rel[0]) + 18
    iron_base_y = center_y - int(iron_h * tip_rel[1])

    frames = []
    durations = []
    palette_source = None
    frame_count = 16
    for i in range(frame_count):
        phase = i / frame_count
        jab = 0.5 - 0.5 * math.cos(2 * math.pi * phase * 2)
        iron_x = iron_base_x - int(22 * jab)
        frame = base.copy()
        frame.paste(iron, (iron_x, iron_base_y), iron)
        if jab > 0.75:
            tip_x = iron_x + int(iron_w * tip_rel[0])
            tip_y = iron_base_y + int(iron_h * tip_rel[1])
            sd = ImageDraw.Draw(frame)
            glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gr = int(26 * jab)
            gd.ellipse([tip_x - gr, tip_y - gr, tip_x + gr, tip_y + gr], fill=(255, 180, 60, 130))
            frame = Image.alpha_composite(frame.convert("RGBA"), glow).convert("RGB")
            sd = ImageDraw.Draw(frame)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                sd.line([(tip_x, tip_y), (tip_x + dx * 30, tip_y + dy * 30)], fill=(255, 140, 0), width=3)
        if palette_source is None:
            palette_source = frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            frames.append(palette_source)
        else:
            frames.append(frame.quantize(colors=256, palette=palette_source))
        durations.append(75)
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


def render_slap_gif(display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Quoted author's avatar full-frame, with the slap-hand sticker animated over its lower part."""
    size = 640
    avatar = _avatar_source(display_name, avatar_bytes, size).convert("RGB")
    sticker = Image.open(SLAP_TEMPLATE)
    total = getattr(sticker, "n_frames", 1)

    # Union bbox of the hand across all frames (after green keying), so the
    # hand keeps its motion while the green screen is removed.
    union = None
    for i in range(total):
        sticker.seek(i)
        bbox = _keyout_green(sticker.convert("RGBA")).split()[3].getbbox()
        if bbox:
            union = bbox if union is None else (
                min(union[0], bbox[0]), min(union[1], bbox[1]),
                max(union[2], bbox[2]), max(union[3], bbox[3]),
            )
    if union is None:
        raise ValueError("empty slap sticker")
    hand_w = int(size * 0.75)
    hand_h = round(hand_w * (union[3] - union[1]) / (union[2] - union[0]))
    hand_x = (size - hand_w) // 2
    hand_y = size - hand_h + 10

    step = 2 if total > 60 else 1
    frames = []
    durations = []
    palette_source = None
    for i in range(0, total, step):
        sticker.seek(i)
        hand = _keyout_green(sticker.convert("RGBA")).crop(union).resize((hand_w, hand_h), Image.LANCZOS)
        frame = avatar.copy()
        frame.paste(hand, (hand_x, hand_y), hand)
        if palette_source is None:
            palette_source = frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            frames.append(palette_source)
        else:
            frames.append(frame.quantize(colors=256, palette=palette_source))
        durations.append((sticker.info.get("duration") or 100) * step)
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


def render_narrowing_gif(display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Reverse magic zoom: avatar face fills the frame, then shrinks to a small
    centered photo over the loop (exponential scale for constant perceived speed)."""
    size = 640
    source = _avatar_source(display_name, avatar_bytes, 1024).convert("RGB")
    start_scale, end_scale = 1500, 280
    frame_count = 24
    rgb_frames = []
    durations = []
    for i in range(frame_count):
        t = i / (frame_count - 1)
        scale = round(start_scale * (end_scale / start_scale) ** t)
        resized = source.resize((scale, scale), Image.LANCZOS)
        if scale >= size:
            left = (scale - size) // 2
            frame = resized.crop((left, left, left + size, left + size))
        else:
            frame = Image.new("RGB", (size, size), (255, 255, 255))
            x = (size - scale) // 2
            frame.paste(resized, (x, x))
            ImageDraw.Draw(frame).rectangle([x, x, x + scale - 1, x + scale - 1], outline=(120, 120, 120), width=3)
        rgb_frames.append(frame)
        durations.append(90)
    palette_source = rgb_frames[12].convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
    frames = [f.quantize(colors=256, palette=palette_source) if idx else palette_source for idx, f in enumerate(rgb_frames)]
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


def render_magic_gif(display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Magic-photo prank: innocuous static photo first, then the avatar rushes
    fullscreen with glitch flashes, loops back to the innocent photo."""
    size = 640
    source = _avatar_source(display_name, avatar_bytes, 640).convert("RGB")

    def zoomed(scale):
        resized = source.resize((scale, scale), Image.LANCZOS)
        if scale >= size:
            left = (scale - size) // 2
            return resized.crop((left, left, left + size, left + size))
        canvas = Image.new("RGB", (size, size), (255, 255, 255))
        canvas.paste(resized, ((size - scale) // 2, (size - scale) // 2))
        return canvas

    rgb_frames = []
    durations = []
    for i in range(24):
        if i < 8:
            frame = zoomed(300)
            d = ImageDraw.Draw(frame)
            m = (size - 300) // 2
            d.rectangle([m, m, size - m - 1, size - m - 1], outline=(120, 120, 120), width=3)
            caption_font = load_font("bold", 30)
            caption = "это фото или гифка?"
            tw = d.textlength(caption, font=caption_font)
            d.text(((size - tw) / 2, m - 42), caption, font=caption_font, fill=(20, 20, 20))
            durations.append(100)
        elif i < 16:
            scale = int(300 * (1.45 ** (i - 7)))
            frame = zoomed(scale)
            glitched = frame.copy()
            for band_y in range(0, size, 72):
                offset = ((i * 41 + band_y * 13) % 25) - 12
                band = frame.crop((0, band_y, size, min(size, band_y + 72)))
                glitched.paste(band, (offset, band_y))
            frame = glitched
            durations.append(70)
        elif i < 20:
            frame = zoomed(1600)
            if i % 2 == 1:
                from PIL import ImageOps
                frame = ImageOps.invert(frame)
            d = ImageDraw.Draw(frame)
            font = load_font("bold", 96)
            text = "БУ!"
            tw = d.textlength(text, font=font)
            d.text(((size - tw) / 2, 30), text, font=font, fill=(255, 40, 40), stroke_width=4, stroke_fill=(255, 255, 255))
            durations.append(90)
        else:
            frame = zoomed(300)
            d = ImageDraw.Draw(frame)
            m = (size - 300) // 2
            d.rectangle([m, m, size - m - 1, size - m - 1], outline=(120, 120, 120), width=3)
            durations.append(120)
        rgb_frames.append(frame)

    palette_source = rgb_frames[14].convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
    frames = [f.quantize(colors=256, palette=palette_source) if idx else palette_source for idx, f in enumerate(rgb_frames)]
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


def render_press_gif(display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Hydraulic press prank: the author's avatar is squashed flat by the moving
    plate (widening as it flattens), shakes at max compression, then springs back."""
    size = 720
    bottom = 600
    center_x = size // 2
    source = _avatar_source(display_name, avatar_bytes, 512).convert("RGB")

    rgb_frames = []
    durations = []
    for i in range(20):
        if i < 4:
            plate_bottom = 250
        elif i < 10:
            plate_bottom = round(250 + 200 * (i - 3) / 6)
        elif i < 14:
            plate_bottom = 450
        elif i < 18:
            plate_bottom = round(450 - 200 * (i - 13) / 4)
        else:
            plate_bottom = 250

        avatar_h = bottom - max(bottom - 300, plate_bottom)
        avatar_w = round(300 * (300 / max(1, avatar_h)) ** 0.55)
        avatar_w = min(avatar_w, 460)
        jitter_x = 0
        if 10 <= i < 14:
            avatar_w += int(16 * math.sin(i * 2.1))
            jitter_x = int(5 * math.sin(i * 3.7))
        if i == 17:
            avatar_h, avatar_w = 312, 286
        avatar_top = bottom - avatar_h
        avatar_x = center_x - avatar_w // 2 + jitter_x

        frame = Image.new("RGB", (size, size), (228, 231, 234))
        d = ImageDraw.Draw(frame)
        # press frame: pillars, top beam, base
        d.rectangle([70, 90, 122, 650], fill=(72, 77, 84))
        d.rectangle([598, 90, 650, 650], fill=(72, 77, 84))
        d.rectangle([50, 64, 670, 148], fill=(52, 56, 62))
        for bx in (86, 634):
            for by in (82, 116):
                d.ellipse([bx - 9, by - 9, bx + 9, by + 9], fill=(170, 175, 182))
        d.rectangle([50, bottom, 670, 662], fill=(52, 56, 62))
        d.rectangle([50, bottom, 670, bottom + 8], fill=(120, 126, 134))

        # squashed avatar
        avatar_img = source.resize((avatar_w, avatar_h), Image.LANCZOS)
        frame.paste(avatar_img, (avatar_x, avatar_top))
        d = ImageDraw.Draw(frame)
        d.rectangle([avatar_x, avatar_top, avatar_x + avatar_w - 1, avatar_top + avatar_h - 1], outline=(40, 40, 40), width=3)
        if 10 <= i < 14:
            for sx in (avatar_x - 18, avatar_x + avatar_w + 6):
                for ly in (avatar_top + 24, avatar_top + avatar_h // 2, avatar_top + avatar_h - 24):
                    d.line([(sx, ly), (sx + (10 if sx < center_x else -10), ly + 10)], fill=(90, 90, 90), width=3)

        # piston rod + moving plate (in front of the avatar's top)
        plate_h = 34
        plate_top = plate_bottom - plate_h
        d.rectangle([330, 148, 390, plate_top], fill=(175, 182, 190), outline=(90, 95, 102))
        d.rectangle([170, plate_top, 550, plate_bottom], fill=(62, 66, 72))
        d.rectangle([170, plate_top, 550, plate_top + 8], fill=(120, 126, 134))

        rgb_frames.append(frame)
        durations.append(85)

    palette_source = rgb_frames[10].convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
    frames = [f.quantize(colors=256, palette=palette_source) if idx else palette_source for idx, f in enumerate(rgb_frames)]
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


def _draw_bike_pump(frame, hose_end):
    d = ImageDraw.Draw(frame)
    pump_x0, pump_x1 = 590, 638
    # hose from pump top to the avatar's right edge (quadratic bezier, sampled)
    x0, y0 = pump_x0 + 10, 185
    x1, y1 = hose_end
    cx, cy = 565, 135
    pts = []
    for k in range(21):
        t = k / 20
        px = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
        py = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
        pts.append((px, py))
    d.line(pts, fill=(35, 35, 40), width=13, joint="curve")
    # barrel
    d.rounded_rectangle([pump_x0, 175, pump_x1, 565], radius=18, fill=(40, 120, 220), outline=(35, 60, 110), width=3)
    d.line([(pump_x0 + 12, 200), (pump_x0 + 12, 540)], fill=(130, 200, 255), width=6)
    # piston rod + T-handle
    d.rectangle([606, 120, 622, 180], fill=(170, 175, 182), outline=(90, 95, 102))
    d.rounded_rectangle([552, 96, 676, 128], radius=14, fill=(35, 35, 40))
    # base
    d.rectangle([548, 560, 680, 592], fill=(52, 56, 62))
    d.rectangle([548, 560, 680, 570], fill=(120, 126, 134))


def render_pump_gif(display_name: str, avatar_bytes: bytes | None) -> io.BytesIO:
    """Replier's avatar inflates from a bike pump and bursts (star flash + smoke)."""
    size = 720
    center_x, center_y = 330, 360
    bottom = 600
    source = _avatar_source(display_name, avatar_bytes, 512).convert("RGB")

    rgb_frames = []
    durations = []
    for i in range(20):
        frame = Image.new("RGB", (size, size), (255, 255, 255))
        if i < 14:
            grow = (i / 13) ** 1.5 if i > 0 else 0.0
            aw = round(240 + 280 * grow)
            ah = aw
            wobble = int(6 * math.sin(i * 1.7)) if i > 3 else 0
            aw += wobble
            ax = center_x - aw // 2
            ay = bottom - ah
            avatar_img = source.resize((aw, ah), Image.LANCZOS)
            frame.paste(avatar_img, (ax, ay))
            _draw_bike_pump(frame, (ax + aw, center_y))
            d = ImageDraw.Draw(frame)
            d.rectangle([ax, ay, ax + aw - 1, ay + ah - 1], outline=(40, 40, 40), width=3)
            durations.append(80)
        elif i < 16:
            _draw_bike_pump(frame, (center_x + 180, center_y))
            d = ImageDraw.Draw(frame)
            cx, cy = center_x, center_y
            pts = []
            for k in range(24):
                ang = math.pi * k / 12
                r = 270 if k % 2 == 0 else 170
                pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
            d.polygon(pts, fill=(255, 200, 40), outline=(255, 100, 0))
            rng = random.Random(42)
            for _ in range(12):
                fx = cx + rng.randint(-260, 260)
                fy = cy + rng.randint(-240, 240)
                s = rng.randint(10, 28)
                d.rectangle([fx, fy, fx + s, fy + s], fill=rng.choice([(255, 140, 40), (90, 90, 90), (210, 210, 210)]))
            font = load_font("bold", 84)
            text = "БУМ!"
            tw = d.textlength(text, font=font)
            d.text(((size - tw) / 2, cy - 42), text, font=font, fill=(220, 30, 30), stroke_width=4, stroke_fill=(255, 255, 255))
            durations.append(120)
        else:
            _draw_bike_pump(frame, (center_x + 180, center_y))
            overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            for dx, dy, r in ((-70, 20, 62), (30, -25, 78), (95, 35, 52), (-10, 70, 58)):
                od.ellipse([center_x + dx - r, center_y + dy - r, center_x + dx + r, center_y + dy + r], fill=(170, 170, 170, 170))
            frame = Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")
            durations.append(140)
        rgb_frames.append(frame)

    palette_source = rgb_frames[14].convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
    frames = [f.quantize(colors=256, palette=palette_source) for f in rgb_frames]
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out


CUCUMBER_TEMPLATE = os.path.join(BASE_DIR, "cucumber.png")


def render_cucumber_gif(quoted_display: str, quoted_avatar: bytes | None, sender_display: str, sender_avatar: bytes | None) -> io.BytesIO:
    """Огурчик: quoted author's avatar bounces on top of a cucumber; the replier's
    avatar hangs upside down (180°) underneath it. Cartoon sandwich, no text."""
    size = 800
    cucumber_src = Image.open(CUCUMBER_TEMPLATE).convert("RGBA")
    bbox = cucumber_src.split()[3].getbbox()
    if bbox:
        cucumber_src = cucumber_src.crop(bbox)
    cucumber_src = cucumber_src.transpose(Image.Transpose.ROTATE_90)
    cuc_h = 300
    cuc_w = round(cuc_h * cucumber_src.width / cucumber_src.height)
    cucumber = cucumber_src.resize((cuc_w, cuc_h), Image.LANCZOS)
    cuc_x = (size - cuc_w) // 2
    cuc_y = 300

    top_src = _avatar_source(quoted_display, quoted_avatar, 512)
    bottom_src = _avatar_source(sender_display, sender_avatar, 512)
    top_size = 220
    bottom_size = 220
    top_bottom_base = cuc_y + 45
    bottom_center_y = cuc_y + cuc_h + bottom_size // 2 - 45

    rgb_frames = []
    durations = []
    for i in range(20):
        t = i / 19
        hop = abs(math.sin(math.pi * t * 2))
        squeeze = 1 - hop
        top_h = round(top_size * (1 - 0.18 * squeeze))
        top_w = round(top_size * (1 + 0.12 * squeeze))
        top_bottom = top_bottom_base - int(45 * hop)
        top_x = size // 2 - top_w // 2
        top_y = top_bottom - top_h

        bot_h = round(bottom_size * (1 - 0.10 * squeeze))
        bot_w = round(bottom_size * (1 + 0.08 * squeeze))
        angle = 180 + (int(4 * math.sin(i * 1.9)) if squeeze > 0.7 else 0)
        bottom_img = _cover_color_image(bottom_src.convert("RGB"), bot_w, bot_h).convert("RGBA")
        bottom_img = bottom_img.rotate(angle, resample=Image.BICUBIC, expand=False)
        jitter_x = int(5 * math.sin(i * 2.3)) if squeeze > 0.7 else 0
        bot_x = size // 2 - bot_w // 2 + jitter_x
        bot_y = bottom_center_y - bot_h // 2

        frame = Image.new("RGB", (size, size), (255, 255, 255))
        cuc_shift_y = cuc_y + int(10 * squeeze)
        frame.paste(cucumber, (cuc_x, cuc_shift_y), cucumber)
        frame.paste(bottom_img, (bot_x, bot_y), bottom_img)
        top_img = _cover_color_image(top_src.convert("RGB"), top_w, top_h).convert("RGBA")
        frame.paste(top_img, (top_x, top_y))
        rgb_frames.append(frame)
        durations.append(80)

    palette_source = rgb_frames[10].convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
    frames = [f.quantize(colors=256, palette=palette_source) for f in rgb_frames]
    out = io.BytesIO()
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    out.seek(0)
    return out

