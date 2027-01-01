import io
import os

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


def fit_quote(draw, text, max_height=360):
    size = 58
    while size > 26:
        font = load_font("regular", size)
        emoji_info = load_emoji_font(size)
        lines = wrap_text(draw, text, font, emoji_info[0], TEXT_WIDTH)
        line_height = int(size * 1.35)
        if len(lines) * line_height <= max_height:
            return font, emoji_info, lines, line_height
        size -= 4
    font = load_font("regular", size)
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


def _render_meme(quote_text: str, display_name: str, avatar_bytes: bytes | None, dark: bool = False, content_bytes: bytes | None = None, circle_content: bool = False, return_layout: bool = False):
    bg_color = (0, 0, 0) if dark else BG_COLOR
    text_color = (245, 245, 245) if dark else TEXT_COLOR
    signature_color = (170, 170, 170) if dark else SIGNATURE_COLOR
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

    quote = " ".join(quote_text.split()).strip()
    content_image = decode_content_image(content_bytes)
    layout = None

    if content_image is not None:
        # Layout: quote text (if any), then the photo/sticker at a readable
        # size, then the signature.
        if quote:
            font, emoji_info, lines, line_height = fit_quote(draw, quote, max_height=170)
            text_h = len(lines) * line_height
            fitted = fit_content_image(content_image, 600, 250)
            gap = 18
        else:
            font, emoji_info, lines, line_height = load_font("regular", 58), load_emoji_font(58), [], 78
            text_h = 0
            fitted = fit_content_image(content_image, 600, 430)
            gap = 0
        if circle_content:
            fitted = apply_circle_mask(fitted)
        block_h = text_h + gap + fitted.height + 14 + 48
        y = (HEIGHT - block_h) // 2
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
        font, emoji_info, lines, line_height = fit_quote(draw, quote)
        block_height = len(lines) * line_height
        y = (HEIGHT - block_height) // 2 - 30
        for line in lines:
            w = measure_width(draw, line, font, emoji_info[0])
            draw_text_line(draw, line, text_center_x - w / 2, y, font, emoji_info, text_color)
            y += line_height
        sig_y = y + 18

    signature = f"— {display_name.strip()} —"
    sig_size = 34
    sig_font = load_font("italic", sig_size)
    sig_emoji = load_emoji_font(sig_size)
    # Shrink the signature if a long name does not fit the text area.
    while measure_width(draw, signature, sig_font, sig_emoji[0]) > TEXT_WIDTH and sig_size > 20:
        sig_size -= 2
        sig_font = load_font("italic", sig_size)
        sig_emoji = load_emoji_font(sig_size)
    w = measure_width(draw, signature, sig_font, sig_emoji[0])
    draw_text_line(draw, signature, text_center_x - w / 2, sig_y, sig_font, sig_emoji, signature_color)

    out = io.BytesIO()
    image.save(out, format="PNG")
    out.seek(0)
    if return_layout:
        return out, layout
    return out


def render_meme_animated(quote_text: str, display_name: str, avatar_bytes: bytes | None, frame_bytes_list: list[bytes], dark: bool = False, circle_content: bool = False, fps: int = 10) -> io.BytesIO:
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
        content_bytes=dummy.getvalue(), circle_content=circle_content, return_layout=True,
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
