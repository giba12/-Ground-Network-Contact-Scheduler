"""Elevation tiles to terrain horizon profiles (offline preprocessing). Notional system · self-directed practice.

Used by tools/make_horizons.py and the tests; the scheduler itself only reads the resulting
config/horizons.json (see terrain.py), so nothing here runs at schedule time.

Tile format: AWS Terrain Tiles "terrarium" PNG, 8-bit RGB(A), elevation m = R*256 + G + B/256 - 32768, Web
Mercator tiles of 256 x 256 pixels. The PNG decoder is deliberately small and dependency-free (zlib + numpy).
"""
import math
import struct
import zlib

import numpy as np

TILE = 256
EARTH_R_M = 6_371_000.0


# ---- PNG decoding -------------------------------------------------------------------------------------
def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def decode_png(data):
    """Return an (h, w, channels) uint8 array. Supports 8-bit RGB / RGBA, non-interlaced."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    pos, idat, ihdr = 8, [], None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
        pos += 12 + n
    if ihdr is None:
        raise ValueError("PNG has no IHDR")
    w, h, depth, ctype, _comp, _filt, interlace = ihdr
    if depth != 8 or ctype not in (2, 6) or interlace != 0:
        raise ValueError(f"unsupported PNG (depth {depth}, colour type {ctype}, interlace {interlace})")
    bpp = 3 if ctype == 2 else 4
    raw = zlib.decompress(b"".join(idat))
    stride = w * bpp
    out = np.zeros((h, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.int32)
    for y in range(h):
        ft = raw[y * (stride + 1)]
        line = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=y * (stride + 1) + 1).astype(np.int32)
        if ft == 0:
            cur = line
        elif ft == 1:                                           # Sub: running sum per channel
            cur = np.cumsum(line.reshape(w, bpp), axis=0).reshape(-1) % 256
        elif ft == 2:                                           # Up
            cur = (line + prev) % 256
        elif ft in (3, 4):                                      # Average / Paeth need the left neighbour
            cur = np.zeros(stride, dtype=np.int32)
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                if ft == 3:
                    cur[i] = (line[i] + (a + b) // 2) % 256
                else:
                    c = prev[i - bpp] if i >= bpp else 0
                    cur[i] = (line[i] + _paeth(int(a), int(b), int(c))) % 256
        else:
            raise ValueError(f"bad PNG filter type {ft}")
        out[y] = cur
        prev = cur.astype(np.int32)
    return out.reshape(h, w, bpp)


def terrarium_elevation(rgb):
    """Metres above sea level from a decoded terrarium tile."""
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    return r * 256.0 + g + b / 256.0 - 32768.0


# ---- Web Mercator mosaic ------------------------------------------------------------------------------
def world_pixel(lat, lon, z):
    """Global pixel coordinates (x east, y south) of lat/lon at zoom z; vectorized."""
    scale = TILE * (2 ** z)
    lat = np.asarray(lat, dtype=np.float64)
    lon = np.asarray(lon, dtype=np.float64)
    x = (lon + 180.0) / 360.0 * scale
    y = (1.0 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2.0 * scale
    return x, y


class Mosaic:
    """Elevation tiles of one zoom level stitched into one array, sampled bilinearly by lat/lon."""

    def __init__(self, tiles, z):
        """tiles: {(x, y): 256x256 elevation array}. Missing tiles inside the box are NaN."""
        self.z = z
        xs, ys = [k[0] for k in tiles], [k[1] for k in tiles]
        self.x0, self.y0 = min(xs), min(ys)
        nx, ny = max(xs) - self.x0 + 1, max(ys) - self.y0 + 1
        self.grid = np.full((ny * TILE, nx * TILE), np.nan, dtype=np.float64)
        for (x, y), arr in tiles.items():
            r, c = (y - self.y0) * TILE, (x - self.x0) * TILE
            self.grid[r:r + TILE, c:c + TILE] = arr

    def sample(self, lat, lon):
        """Bilinear elevation (m); NaN outside the tiles. Pixel centres sit at half-integer pixel coordinates."""
        px, py = world_pixel(lat, lon, self.z)
        fx, fy = px - self.x0 * TILE - 0.5, py - self.y0 * TILE - 0.5
        ny, nx = self.grid.shape
        ix, iy = np.floor(fx).astype(int), np.floor(fy).astype(int)
        ok = (ix >= 0) & (iy >= 0) & (ix + 1 < nx) & (iy + 1 < ny)
        ixc, iyc = np.clip(ix, 0, nx - 2), np.clip(iy, 0, ny - 2)
        tx, ty = fx - ixc, fy - iyc
        g = self.grid
        v = (g[iyc, ixc] * (1 - tx) * (1 - ty) + g[iyc, ixc + 1] * tx * (1 - ty)
             + g[iyc + 1, ixc] * (1 - tx) * ty + g[iyc + 1, ixc + 1] * tx * ty)
        return np.where(ok, v, np.nan)


# ---- horizon ------------------------------------------------------------------------------------------
def destination(lat, lon, bearing_deg, dist_m):
    """Point reached from lat/lon along a great circle (spherical Earth); arrays broadcast."""
    d = np.asarray(dist_m) / EARTH_R_M
    phi, lam, brg = math.radians(lat), math.radians(lon), np.radians(bearing_deg)
    lat2 = np.arcsin(math.sin(phi) * np.cos(d) + math.cos(phi) * np.sin(d) * np.cos(brg))
    lon2 = lam + np.arctan2(np.sin(brg) * np.sin(d) * math.cos(phi), np.cos(d) - math.sin(phi) * np.sin(lat2))
    return np.degrees(lat2), (np.degrees(lon2) + 540.0) % 360.0 - 180.0


def horizon_profile(sample, lat, lon, h0_m, radius_km=20.0, az_step_deg=1.0, d_min_m=50.0, d_step_m=30.0):
    """Terrain horizon angle (deg above the local horizontal) for each azimuth, clockwise from north.

    sample(lat, lon) gives the terrain height in metres (NaN where there is no data). A point at distance d and
    height h is seen at atan2(h - h0 - d^2 / (2 R), d): the d^2/2R term is the Earth's curvature, refraction is
    ignored (as in the pass computation). Returns (azimuths, horizon_deg).
    """
    az = np.arange(0.0, 360.0, az_step_deg)
    d = np.arange(d_min_m, radius_km * 1000.0 + d_step_m, d_step_m)
    lat2, lon2 = destination(lat, lon, az[:, None], d[None, :])
    h = np.maximum(sample(lat2, lon2), 0.0)      # the sea surface, not the sea bed, is what blocks the view (NaN stays NaN)
    ang = np.degrees(np.arctan2(h - h0_m - d[None, :] ** 2 / (2.0 * EARTH_R_M), d[None, :]))
    with np.errstate(all="ignore"):
        hor = np.nanmax(np.where(np.isnan(ang), -90.0, ang), axis=1)
    return az, hor
