"""Tête : profil de coupes, relief du visage et texture peinte (yeux, sourcils, bouche).

La texture est paramétrée par une projection cylindrique qui ne dépend que de (x, z) :
la peinture et le maillage restent donc parfaitement alignés quelle que soit la
déformation (nez, orbites…) appliquée au maillage.
"""
from __future__ import annotations

import math

import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFilter

# --------------------------------------------------------------- profil de la tête
# (z, a=demi-largeur, b=demi-profondeur, yc=décalage en Y du centre) ; devant = -Y
HEAD_RINGS = [
    (1.558, 0.016, 0.026, -0.060),
    (1.568, 0.030, 0.042, -0.050),
    (1.582, 0.046, 0.060, -0.034),
    (1.600, 0.060, 0.077, -0.016),
    (1.625, 0.070, 0.090, -0.004),
    (1.655, 0.075, 0.097, 0.000),
    (1.690, 0.077, 0.100, 0.001),
    (1.725, 0.073, 0.099, 0.003),
    (1.758, 0.060, 0.088, 0.004),
    (1.784, 0.038, 0.062, 0.004),
    (1.799, 0.014, 0.026, 0.004),
]
HEAD_P = 2.35  # exposant de super-ellipse


def _interp_ring(z: float):
    zs = [r[0] for r in HEAD_RINGS]
    if z <= zs[0]:
        return HEAD_RINGS[0][1:]
    if z >= zs[-1]:
        return HEAD_RINGS[-1][1:]
    for i in range(len(zs) - 1):
        if zs[i] <= z <= zs[i + 1]:
            t = (z - zs[i]) / (zs[i + 1] - zs[i])
            a = [HEAD_RINGS[i][k] * (1 - t) + HEAD_RINGS[i + 1][k] * t for k in (1, 2, 3)]
            return tuple(a)


def head_front_y(x: float, z: float) -> float:
    """Ordonnée (Y) de la surface avant de la tête (avant déformation)."""
    a, b, yc = _interp_ring(z)
    r = min(abs(x) / a, 1.0)
    return yc - b * (1 - r**HEAD_P) ** (1 / HEAD_P)


# ------------------------------------------------------------ relief (déplacement)
def _g(x, z, cx, cz, sx, sz):
    return math.exp(-(((x - cx) / sx) ** 2 + ((z - cz) / sz) ** 2))


def face_displace(co: Vector) -> Vector:
    """Sculpte nez, orbites, arcades, lèvres, joues, menton (zone avant uniquement)."""
    x, y, z = co.x, co.y, co.z
    ax = abs(x)
    yf = head_front_y(x, z)
    # poids « face avant » : 1 sur la face, 0 sur les côtés / l'arrière
    front = 1.0 if y < yf + 0.012 else 0.0 if y > yf + 0.05 else 1 - (y - (yf + 0.012)) / 0.038
    d = 0.0
    # nez (bosse + pointe + ailes)
    d -= 0.0135 * _g(ax, z, 0, 1.640, 0.0105, 0.020)
    d -= 0.0085 * _g(ax, z, 0, 1.628, 0.0085, 0.0085)
    d -= 0.0035 * _g(ax, z, 0.0105, 1.625, 0.0065, 0.0065)
    # arête du nez entre les yeux
    d -= 0.0045 * _g(ax, z, 0, 1.672, 0.008, 0.016)
    # orbites (creux) et arcades
    d += 0.0050 * _g(ax, z, 0.037, 1.660, 0.024, 0.017)
    d -= 0.0030 * _g(ax, z, 0.036, 1.690, 0.026, 0.008)
    # pommettes
    d -= 0.0040 * _g(ax, z, 0.050, 1.627, 0.016, 0.012)
    # sous les pommettes / joues creusées légèrement
    d += 0.0025 * _g(ax, z, 0.046, 1.600, 0.014, 0.012)
    # lèvres + creux sous la lèvre + philtrum
    d -= 0.0040 * _g(ax, z, 0, 1.5995, 0.013, 0.0050)
    d += 0.0030 * _g(ax, z, 0, 1.585, 0.012, 0.0045)
    d -= 0.0030 * _g(ax, z, 0, 1.568, 0.012, 0.009)  # menton
    return Vector((x, y + d * front, z))


# --------------------------------------------------------------------- UV / texture
UV_R = 0.082
UV_THETA = math.radians(75)
UV_Z0, UV_Z1 = 1.540, 1.800


def face_uv(co: Vector) -> tuple[float, float]:
    th = math.asin(max(-1.0, min(1.0, co.x / UV_R)))
    u = 0.5 + th / (2 * UV_THETA)
    v = (co.z - UV_Z0) / (UV_Z1 - UV_Z0)
    return (max(0.001, min(0.999, u)), max(0.001, min(0.999, v)))


SKIN_RGB = (232, 182, 151)


def _col(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def paint_face(path: str, size: int = 2048, ss: int = 2) -> str:
    W = size * ss

    def px(x, z):
        u, v = face_uv(Vector((x, 0, z)))
        return (u * W, (1 - v) * W)

    def m_to_px(m):  # longueur en mètres -> pixels (à hauteur de z, échelle verticale)
        return m / (UV_Z1 - UV_Z0) * W

    img = Image.new("RGB", (W, W), SKIN_RGB)

    def new_mask():
        return Image.new("L", (W, W), 0)

    def comp(color, mask, alpha=1.0, blur=0.0):
        nonlocal img
        if blur:
            mask = mask.filter(ImageFilter.GaussianBlur(blur))
        if alpha < 1.0:
            mask = mask.point(lambda p: int(p * alpha))
        img.paste(Image.new("RGB", (W, W), color), mask=mask)

    def ellipse(cx, cz, rx, rz):
        m = new_mask()
        d = ImageDraw.Draw(m)
        x0, z0 = px(cx - rx, cz + rz)
        x1, z1 = px(cx + rx, cz - rz)
        d.ellipse([x0, z0, x1, z1], fill=255)
        return m

    def poly(points):
        m = new_mask()
        ImageDraw.Draw(m).polygon([px(*p) for p in points], fill=255)
        return m

    def stroke(points, w0, w1, rounded=True):
        m = new_mask()
        d = ImageDraw.Draw(m)
        n = len(points)
        for i in range(n - 1):
            t = i / max(1, n - 2)
            w = m_to_px(w0 + (w1 - w0) * t)
            p0, p1 = px(*points[i]), px(*points[i + 1])
            d.line([p0, p1], fill=255, width=max(1, int(w)))
            if rounded:
                r = w / 2
                d.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=255)
        w = m_to_px(w1)
        p = px(*points[-1])
        if rounded:
            d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=255)
        return m

    def inter(a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    # ---- joues / teint
    for s in (1, -1):
        comp(_col("#f29a90"), ellipse(s * 0.043, 1.612, 0.020, 0.0105), 0.34, blur=m_to_px(0.0055))
        comp(_col("#e8a99a"), ellipse(s * 0.030, 1.680, 0.020, 0.010), 0.14, blur=m_to_px(0.006))  # ombre des paupières
    comp(_col("#e9a698"), ellipse(0, 1.627, 0.009, 0.0065), 0.35, blur=m_to_px(0.003))  # bout du nez
    comp(_col("#b97d78"), ellipse(0, 1.559, 0.016, 0.005), 0.20, blur=m_to_px(0.004))  # menton

    # ---- yeux
    for s in (1, -1):
        xc, zc = s * 0.0365, 1.6575
        half = 0.0195
        inner = (xc - s * half, zc - 0.0020)
        outer = (xc + s * half, zc + 0.0040)
        Hu, Hl = 0.0172, 0.0095

        def upper(t):
            b = inter(inner, outer, t)
            return (b[0], b[1] + Hu * (math.sin(math.pi * t**0.78) ** 0.85))

        def lower(t):
            b = inter(inner, outer, t)
            return (b[0], b[1] - Hl * (math.sin(math.pi * t**1.15) ** 0.9))

        N = 36
        up = [upper(i / N) for i in range(N + 1)]
        lo = [lower(i / N) for i in range(N + 1)]
        eye_poly = up + lo[::-1]
        eye = poly(eye_poly)
        # contour sombre sous l'œil (ombre portée de la paupière) + sclère
        comp(_col("#f4f1f2"), eye)
        shadow = eye.copy()
        shifted = Image.new("L", (W, W), 0)
        shifted.paste(eye, (0, int(m_to_px(0.0062))))
        from PIL import ImageChops

        band = ImageChops.subtract(eye, shifted)
        comp(_col("#a79db6"), band, 0.75, blur=m_to_px(0.0012))
        # iris (gradient vertical + anneau limbique), masqué par l'œil
        irx, irz = 0.0124, 0.0138
        ix, iz = xc + s * 0.0010, zc + 0.0003
        iris = ellipse(ix, iz, irx, irz)
        arr = np.zeros((W, W, 3), dtype=np.float32)
        top = np.array(_col("#143b57"), dtype=np.float32)
        mid = np.array(_col("#1fa3b8"), dtype=np.float32)
        bot = np.array(_col("#9ff3e6"), dtype=np.float32)
        x0, z0 = px(ix - irx, iz + irz)
        x1, z1 = px(ix + irx, iz - irz)
        y0, y1 = int(z0), int(z1)
        gx0, gx1 = int(x0), int(x1)
        ys = np.linspace(0, 1, y1 - y0)[:, None, None]
        grad = np.where(ys < 0.55, top + (mid - top) * (ys / 0.55), mid + (bot - mid) * ((ys - 0.55) / 0.45))
        patch = np.broadcast_to(grad, (y1 - y0, gx1 - gx0, 3))
        arr[y0:y1, gx0:gx1] = patch
        grad_img = Image.fromarray(arr.astype(np.uint8), "RGB")
        from PIL import ImageChops as IC

        mask_iris = IC.multiply(iris, eye)
        img.paste(grad_img, mask=mask_iris)
        # anneau limbique sombre
        ring = IC.subtract(iris, ellipse(ix, iz, irx * 0.86, irz * 0.88))
        comp(_col("#0b2233"), IC.multiply(ring, eye), 0.85, blur=m_to_px(0.0004))
        # reflet de l'iris inférieur (lueur)
        glow = IC.subtract(ellipse(ix, iz - 0.0035, irx * 0.72, irz * 0.42), ellipse(ix, iz + 0.0005, irx * 0.9, irz * 0.7))
        comp(_col("#d8fff6"), IC.multiply(glow, eye), 0.55, blur=m_to_px(0.0015))
        # pupille
        comp(_col("#07101c"), IC.multiply(ellipse(ix, iz, 0.0046, 0.0066), eye), 1.0, blur=m_to_px(0.0003))
        # reflets
        hx = ix - 0.0042
        comp((255, 255, 255), IC.multiply(ellipse(hx, iz + 0.0050, 0.0033, 0.0036), eye), 1.0, blur=m_to_px(0.0002))
        comp((255, 255, 255), IC.multiply(ellipse(ix + 0.0050, iz - 0.0058, 0.0016, 0.0017), eye), 0.9, blur=m_to_px(0.0002))
        # ombre de la paupière sur le haut de l'œil
        lid_shadow = IC.subtract(eye, Image.new("L", (W, W), 0))
        top_shadow = IC.subtract(eye, shifted)  # même bande, appliquée en sombre sur l'iris
        comp(_col("#10213a"), IC.multiply(top_shadow, iris), 0.55, blur=m_to_px(0.0010))

        # cils supérieurs (épais, avec « aile » extérieure)
        lash_pts = up[3:] + []
        wing_dir = (outer[0] - inner[0], outer[1] - inner[1])
        L = math.hypot(*wing_dir)
        wing_dir = (wing_dir[0] / L, wing_dir[1] / L)
        wing_tip = (outer[0] + wing_dir[0] * 0.0050, outer[1] + wing_dir[1] * 0.0050 + 0.0026)
        wing_mid = (outer[0] + wing_dir[0] * 0.0024, outer[1] + 0.0014)
        pts = [up[i] for i in range(0, N + 1)] + [wing_mid, wing_tip]
        # épaisseur : fine à l'angle interne, épaisse au centre / extérieur
        m = new_mask()
        d = ImageDraw.Draw(m)
        n = len(pts)
        for i in range(n - 1):
            t = i / (n - 2)
            if t < 0.9:
                w = 0.0011 + 0.0034 * math.sin(min(1, t / 0.85) * math.pi * 0.62) ** 1.2
            else:
                w = 0.0024 * (1 - (t - 0.9) / 0.1) + 0.0007
            wpx = m_to_px(w)
            p0, p1 = px(*pts[i]), px(*pts[i + 1])
            d.line([p0, p1], fill=255, width=max(1, int(wpx)))
            r = wpx / 2
            d.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=255)
        comp(_col("#150f1c"), m, 1.0, blur=m_to_px(0.00025))
        # cils inférieurs fins
        comp(_col("#4a3040"), stroke(lo[5:-3], 0.0007, 0.0010), 0.75, blur=m_to_px(0.0002))
        # pli de la paupière
        crease = [(upper(t)[0], upper(t)[1] + 0.0068 + 0.0014 * math.sin(math.pi * t)) for t in np.linspace(0.18, 0.88, 14)]
        comp(_col("#b9867c"), stroke(crease, 0.0005, 0.0006), 0.6, blur=m_to_px(0.0003))
        # sourcil argenté
        brow = [(s * 0.0155, 1.6935), (s * 0.026, 1.7018), (s * 0.038, 1.7062), (s * 0.050, 1.7040), (s * 0.061, 1.6958)]
        pts_b = []
        for i in range(24):
            t = i / 23
            seg = min(int(t * 4), 3)
            lt = t * 4 - seg
            pts_b.append(inter(brow[seg], brow[seg + 1], lt))
        comp(_col("#7f869b"), stroke(pts_b, 0.0030, 0.0010), 1.0, blur=m_to_px(0.0004))

    # ---- narines
    for s in (1, -1):
        comp(_col("#b5726c"), ellipse(s * 0.0072, 1.6212, 0.0032, 0.0018), 0.55, blur=m_to_px(0.0010))

    # ---- bouche (ligne sombre légèrement relevée + lèvres)
    mpts = [(x, 1.5975 + 0.0020 * (abs(x) / 0.0125) ** 2) for x in np.linspace(-0.0125, 0.0125, 20)]
    comp(_col("#e3948d"), ellipse(0, 1.5945, 0.0085, 0.0028), 0.55, blur=m_to_px(0.0012))   # lèvre inférieure
    comp(_col("#d58581"), ellipse(0, 1.6008, 0.0090, 0.0018), 0.45, blur=m_to_px(0.0010))   # lèvre supérieure
    m = stroke(mpts, 0.0005, 0.0006)
    comp(_col("#7d3944"), m, 0.95, blur=m_to_px(0.00022))
    comp(_col("#6a2f3c"), stroke(mpts[6:14], 0.0010, 0.0010), 0.9, blur=m_to_px(0.0003))
    comp(_col("#c98a82"), ellipse(0, 1.5855, 0.010, 0.0030), 0.28, blur=m_to_px(0.0022))   # ombre sous la lèvre

    out = img.resize((size, size), Image.LANCZOS)
    out.save(path, optimize=True)
    return path


if __name__ == "__main__":
    import sys

    paint_face(sys.argv[1] if len(sys.argv) > 1 else "face.png", 2048)
