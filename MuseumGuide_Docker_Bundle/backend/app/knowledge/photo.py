"""Conservative geometry and illumination correction for one bounded page at a time."""

import numpy as np
from PIL import Image, ImageFilter


def _thumbnail(image, edge=720):
    small = image.copy()
    small.thumbnail((edge, edge), Image.Resampling.BILINEAR)
    return small


def flatten_page(image):
    """Rectify a large bright quadrilateral on a dark background; retain uncertain margins."""
    small = np.asarray(_thumbnail(image, 480))
    h, w = small.shape
    border = np.concatenate([small[0], small[-1], small[:, 0], small[:, -1]])
    cutoff = np.percentile(small, 85) - 50
    if np.median(border) >= cutoff:
        return image
    y, x = np.nonzero(small >= cutoff)
    if x.size < h * w * 0.38:
        return image
    # Extreme points along the four diagonals identify the corners in reading order.
    corners = np.column_stack([x, y])[[np.argmin(x + y), np.argmax(x - y), np.argmax(x + y), np.argmin(x - y)]]
    if len(np.unique(corners, axis=0)) < 4:
        return image
    tl, tr, br, bl = corners
    if min(tr[0] - tl[0], br[0] - bl[0]) < w * 0.45 or min(bl[1] - tl[1], br[1] - tr[1]) < h * 0.45:
        return image
    # Solve inverse homography in normalized coordinates, with a small safe border.
    W, H = image.size
    points = (corners - corners.mean(axis=0)) * 1.02 + corners.mean(axis=0)
    points = points * (W / w, H / h)
    rows = []
    for (u, v), (a, b) in zip(((0, 0), (W, 0), (W, H), (0, H)), points):
        rows += [[u, v, 1, 0, 0, 0, -a * u, -a * v], [0, 0, 0, u, v, 1, -b * u, -b * v]]
    try:
        matrix = np.linalg.solve(rows, points.ravel())
    except np.linalg.LinAlgError:
        return image
    return image.transform(
        image.size, Image.Transform.PERSPECTIVE, matrix, Image.Resampling.BILINEAR, fillcolor=255
    )


def remove_shadow(image):
    """Divide by a low-resolution background estimate. Avoid whitening photographs."""
    background = _thumbnail(image, 240).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(4))
    if background.getextrema()[0] > 230:
        return image
    bg = np.asarray(background.resize(image.size, Image.Resampling.BILINEAR))
    values = np.asarray(image).astype(np.uint16)
    values *= 255
    values //= np.maximum(bg, 115)
    return Image.fromarray(np.minimum(values, 255).astype(np.uint8))


def deskew(image):
    """Favor horizontal text baselines. Low-contrast or sparse pages retain the original transform."""
    small = _thumbnail(image)
    ink = small.point(lambda p: 1 if p < 160 else 0)

    def score(angle):
        rows = np.asarray(ink.rotate(angle, expand=True, fillcolor=0)).sum(axis=1, dtype=float)
        return np.square(rows).sum()

    original = score(0)
    if not original:
        return image
    coarse = max(range(-8, 9), key=score)
    angle = max((coarse + offset / 4 for offset in range(-3, 4)), key=score)
    if angle == 0 or score(angle) < 1.14 * original:
        return image
    return image.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)


def uncurve(image):
    """Approximate gentle book curvature from consistent row offsets across vertical strips."""
    mask = np.asarray(_thumbnail(image, 900)) < 155
    h, w = mask.shape
    if h < 150 or w < 150:
        return image
    profiles = np.array([strip.mean(axis=1) for strip in np.array_split(mask, 9, axis=1)])
    profiles -= profiles.mean(axis=1, keepdims=True)
    reference = profiles[4]
    norm = np.linalg.norm(reference)
    if norm < 0.1:
        return image
    limit = max(3, h // 60)
    offsets = []
    for x, strip in enumerate(profiles):
        corr = np.correlate(strip, reference, mode="full")[h - 1 - limit : h + limit]
        if corr.max() > 0.45 * norm * np.linalg.norm(strip):
            offsets.append((x, corr.argmax() - limit))
    if len(offsets) < 7:
        return image
    xs, ys = np.array(offsets).T
    curve = np.polyfit(xs, ys, 2)
    if abs(curve[0]) < 0.14 or np.abs(np.polyval(curve, xs) - ys).max() > 1.8:
        return image
    W, H = image.size
    grid = np.linspace(0, W, 25, dtype=int)
    dy = np.polyval(curve, grid / W * 9 - 0.5) * H / h
    if np.abs(dy).max() > H * 0.03:
        return image
    mesh = [
        ((int(left), 0, int(right), H), (left, a, left, H + a, right, H + b, right, b))
        for left, right, a, b in zip(grid, grid[1:], dy, dy[1:])
    ]
    return image.transform(image.size, Image.Transform.MESH, mesh, Image.Resampling.BILINEAR, fillcolor=255)


def split_spread(image):
    """Only split a wide page with substantial text on both sides of an empty center gutter."""
    if image.width < image.height * 1.15:
        return [image]
    ink = np.asarray(_thumbnail(image)) < 160
    h, w = ink.shape
    if min(h, w) < 150:
        return [image]
    left, right = np.hsplit(ink[:, : w // 2 * 2], 2)
    if min(left.mean(), right.mean()) < 0.012 or min(left.any(1).mean(), right.any(1).mean()) < 0.16:
        return [image]
    quiet = ink.mean(axis=0) < 0.005
    boundaries = np.flatnonzero(np.diff(np.r_[False, quiet, False])).reshape(-1, 2)
    gutters = [(b - a, (a + b) // 2) for a, b in boundaries if abs(a + b - w) < w * 0.13 and b - a > w * 0.025]
    if not gutters:
        return [image]
    mid = int(max(gutters)[1] * image.width / w)
    return [image.crop((0, 0, mid, image.height)), image.crop((mid, 0, image.width, image.height))]


def blurry(image):
    """Compare edge contrast against local intensity variation, ignoring uniform margins."""
    gray = np.asarray(_thumbnail(image, 1400)).astype(np.int16)
    if min(gray.shape) < 8:
        return True
    delta = np.maximum(np.abs(np.diff(gray, axis=0)[:, 1:]), np.abs(np.diff(gray, axis=1)[1:, :]))
    edges = delta[delta > 12]
    return len(edges) < 30 or bool(np.percentile(edges, 90) < 45)


def prepare(image, rotation=0):
    image = remove_shadow(flatten_page(image))
    if rotation:
        image = image.rotate(-rotation, expand=True, fillcolor=255)
    result = []
    for sheet in split_spread(deskew(image)):
        sheet = uncurve(sheet)
        # Crop excess page border with whitespace retained around glyphs.
        bounds = sheet.point(lambda p: 255 if p < 190 else 0).getbbox()
        if bounds and min(bounds[2] - bounds[0], bounds[3] - bounds[1]) > 16:
            l, t, r, b = bounds
            sheet = sheet.crop(
                (max(0, l - 24), max(0, t - 24), min(sheet.width, r + 24), min(sheet.height, b + 24))
            )
        result.append(sheet)
    return result
