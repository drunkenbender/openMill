# Die PySide6-Typangaben kennen viele OpenGL-Aufrufe nur mit bytes-Namen bzw. ohne
# Puffer-Argumente; zur Laufzeit funktionieren sie (geprüft mit Mesa/llvmpipe, OpenGL 4.5).
# mypy: disable-error-code="call-overload"
"""Volumen-Simulation in 3D mit OpenGL (Erik, Video 22.12.2026: „wie alphaCAM“).

Das Rohteil wird als geschlossener Körper gezeichnet: Oberfläche aus dem
Höhenbild der Simulation in voller Auflösung, dazu die vier Seitenwände.
Gefräste Flächen bekommen die Farbe des Werkzeugs (T1 cyan, T2 orange …),
das Werkzeug selbst ist mit Schneide, Schaft und Halter zu sehen und fährt
beim Abspielen mit. Die Fräsbahnen lassen sich einblenden.

Technik: Das Höhenbild liegt als Textur (R32F) auf der Grafikkarte; ein
Gitter aus Dreiecken holt sich im Vertex-Shader seine Höhe daraus, Normalen
und Licht rechnet der Fragment-Shader pro Pixel. Beim Abspielen wird nur der
geänderte Ausschnitt nachgeladen – so bleibt es auch bei 0,1 mm flüssig.

Bedienung: linke Maustaste ziehen = drehen, rechte oder mittlere = schieben,
Mausrad = zoomen, Doppelklick = Ausgangsansicht.

Ohne OpenGL 3.3 (sehr alte Grafik, Testumgebung) nimmt die Simulationsseite
die einfache QPainter-Ansicht aus :mod:`openmill.ui.view3d`.
"""

from __future__ import annotations

import itertools
import math
import os

import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QGuiApplication,
    QMatrix4x4,
    QMouseEvent,
    QOffscreenSurface,
    QOpenGLContext,
    QSurfaceFormat,
    QVector3D,
    QWheelEvent,
)
from PySide6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLTexture,
    QOpenGLVertexArrayObject,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from openmill.cam.toolpath import ArcXY, Linear, Move, Rapid, ToolChange
from openmill.cam.tools import Tool
from openmill.sim.heightmap import Heightmap, arc_points

MAX_TEX = 8192
"""Größte Texturseite; feinere Höhenbilder werden für die Anzeige verkleinert."""
MAX_GRID = 2048
"""Höchstens so viele Gitterfelder je Seite (die Textur bleibt fein)."""

TOOL_COLORS = [
    (0.10, 0.80, 0.90),  # T1 cyan
    (0.98, 0.55, 0.10),  # T2 orange
    (0.85, 0.25, 0.80),  # T3 magenta
    (0.95, 0.85, 0.15),  # T4 gelb
    (0.30, 0.80, 0.30),  # T5 grün
    (0.35, 0.50, 0.95),  # T6 blau
    (0.90, 0.30, 0.30),  # T7 rot
    (0.70, 0.70, 0.70),  # T8 grau
]
"""Farben je Werkzeugnummer (wie die Werkzeugfarben in alphaCAM)."""
WOOD = (0.87, 0.77, 0.59)
BACKGROUND = (0.17, 0.18, 0.23)

GL_TRIANGLES = 0x0004
GL_LINES = 0x0001
GL_DEPTH_TEST = 0x0B71
GL_BLEND = 0x0BE2
GL_CULL_FACE = 0x0B44
GL_SRC_ALPHA = 0x0302
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_COLOR_BUFFER_BIT = 0x4000
GL_DEPTH_BUFFER_BIT = 0x0100
GL_FLOAT = 0x1406


def tool_color(number: int) -> tuple[float, float, float]:
    """Farbe des Werkzeugs ``number`` (1-basiert)."""
    return TOOL_COLORS[(max(number, 1) - 1) % len(TOOL_COLORS)]


def gl_available() -> bool:
    """Kann diese Grafik OpenGL 3.3? (einmal beim Start geprüft)."""
    global _GL_OK
    if QGuiApplication.instance() is None:
        return False  # ohne Anwendung kein OpenGL-Kontext (nicht merken)
    if _GL_OK is None:
        _GL_OK = False
        if os.environ.get("OPENMILL_NO_GL"):
            return False
        try:
            ctx = QOpenGLContext()
            ctx.setFormat(surface_format())
            if ctx.create():
                fmt = ctx.format()
                surface = QOffscreenSurface()
                surface.setFormat(fmt)
                surface.create()
                if surface.isValid() and ctx.makeCurrent(surface):
                    _GL_OK = (fmt.majorVersion(), fmt.minorVersion()) >= (3, 3)
                    ctx.doneCurrent()
        except Exception:  # pragma: no cover - je nach Treiber
            _GL_OK = False
    return _GL_OK


_GL_OK: bool | None = None


def surface_format() -> QSurfaceFormat:
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    return fmt


def display_arrays(hm: Heightmap, factor: int) -> tuple[np.ndarray, np.ndarray]:
    """Höhen und Werkzeugnummern für die Anzeige (bei ``factor`` > 1 verkleinert)."""
    owner = hm.owner if hm.owner is not None else np.zeros(hm.z.shape, np.uint8)
    if factor <= 1:
        return np.ascontiguousarray(hm.z, np.float32), np.ascontiguousarray(owner)
    return _block(hm.z, owner, factor)


def _block(z: np.ndarray, owner: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    rows, cols = z.shape
    r, c = math.ceil(rows / k), math.ceil(cols / k)
    pz = np.full((r * k, c * k), np.inf, np.float32)
    pz[:rows, :cols] = z
    po = np.zeros((r * k, c * k), np.uint8)
    po[:rows, :cols] = owner
    zz = pz.reshape(r, k, c, k).min(axis=(1, 3))
    oo = po.reshape(r, k, c, k).max(axis=(1, 3))
    return np.ascontiguousarray(zz), np.ascontiguousarray(oo)


def tool_mesh(tool: Tool) -> tuple[np.ndarray, list[tuple[int, int, tuple[float, float, float]]]]:
    """Werkzeug (Spitze bei 0,0,0) als Dreiecke: Schneide, Schaft, Halter.

    Liefert Ecken (x, y, z, nx, ny, nz) und Teile (erste Ecke, Anzahl, Farbe).
    """
    r = max(tool.diameter / 2.0, 0.2)
    flute = max(min(tool.flute_length, tool.length), r)
    length = max(tool.length, flute + 5.0)
    holder_r = max(r * 2.2, 14.0)
    parts: list[tuple[float, float, float, float]] = [
        (r, r, 0.0, flute),                       # Schneide
        (r, r, flute, length),                    # Schaft
        (r * 1.2, holder_r, length, length + 18),  # Spannzange (Kegel)
        (holder_r, holder_r, length + 18, length + 55),  # Halter
    ]
    colors = [tool_color(tool.number), (0.78, 0.80, 0.84), (0.45, 0.47, 0.52),
              (0.30, 0.32, 0.36)]
    n = 32
    verts: list[list[float]] = []
    ranges: list[tuple[int, int, tuple[float, float, float]]] = []
    for (r0, r1, z0, z1), color in zip(parts, colors, strict=True):
        start = len(verts)
        slope = (r0 - r1) / max(z1 - z0, 1e-6)
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
            n0 = [c0, s0, slope]
            n1 = [c1, s1, slope]
            quad = [
                [r0 * c0, r0 * s0, z0, *n0], [r0 * c1, r0 * s1, z0, *n1],
                [r1 * c1, r1 * s1, z1, *n1],
                [r0 * c0, r0 * s0, z0, *n0], [r1 * c1, r1 * s1, z1, *n1],
                [r1 * c0, r1 * s0, z1, *n0],
            ]
            verts += quad
            # Deckel unten und oben
            verts += [[0, 0, z0, 0, 0, -1], [r0 * c1, r0 * s1, z0, 0, 0, -1],
                      [r0 * c0, r0 * s0, z0, 0, 0, -1]]
            verts += [[0, 0, z1, 0, 0, 1], [r1 * c0, r1 * s0, z1, 0, 0, 1],
                      [r1 * c1, r1 * s1, z1, 0, 0, 1]]
        ranges.append((start, len(verts) - start, color))
    return np.array(verts, dtype=np.float32), ranges


def path_lines(moves: list[Move], cell: float = 0.5) -> np.ndarray:
    """Fräsbahnen als Linienstücke (x, y, z, r, g, b): Eilgang rot, Vorschub in Werkzeugfarbe."""
    out: list[list[float]] = []
    pos: tuple[float, float, float] | None = None
    color = tool_color(1)
    for m in moves:
        if isinstance(m, ToolChange):
            color = tool_color(m.tool)
            continue
        if not isinstance(m, (Rapid, Linear, ArcXY)):
            continue
        end = (m.x, m.y, m.z)
        if pos is not None:
            c = (0.95, 0.25, 0.25) if isinstance(m, Rapid) else color
            pts = arc_points(pos, m, cell) if isinstance(m, ArcXY) else [pos, end]
            for a, b in itertools.pairwise(pts):
                out.append([*a, *c])
                out.append([*b, *c])
        pos = end
    return np.array(out, dtype=np.float32).reshape(-1, 6)


SURFACE_VS = """
#version 330 core
uniform sampler2D heightTex;
uniform mat4 mvp;
uniform vec2 gridF;  // als float gesetzt (Qt setzt keine ivec2)
uniform vec2 origin;
uniform vec2 size;
uniform float bottom;
uniform int wall;       // 0 = Oberfläche, 1..4 = Seitenwände
out vec3 worldPos;
out vec2 uv;
out float isWall;
const ivec2 corner[6] = ivec2[6](ivec2(0,0), ivec2(1,0), ivec2(1,1),
                                 ivec2(0,0), ivec2(1,1), ivec2(0,1));
void main() {
    ivec2 grid = ivec2(gridF + 0.5);
    int id = gl_VertexID;
    ivec2 k = corner[id % 6];
    int cellIndex = id / 6;
    vec3 p;
    if (wall == 0) {
        ivec2 c = ivec2(cellIndex % grid.x, cellIndex / grid.x) + k;
        uv = vec2(c) / vec2(grid);
        float z = texture(heightTex, uv).r;
        p = vec3(origin + uv * size, z);
        isWall = 0.0;
    } else {
        int n = (wall <= 2) ? grid.x : grid.y;
        float t = float(cellIndex + k.x) / float(n);
        if (wall == 1) uv = vec2(t, 0.0);
        else if (wall == 2) uv = vec2(1.0 - t, 1.0);
        else if (wall == 3) uv = vec2(1.0, t);
        else uv = vec2(0.0, 1.0 - t);
        float top = texture(heightTex, uv).r;
        float z = (k.y == 1) ? top : bottom;
        p = vec3(origin + uv * size, z);
        isWall = 1.0;
    }
    worldPos = p;
    gl_Position = mvp * vec4(p, 1.0);
}
"""

SURFACE_FS = """
#version 330 core
uniform sampler2D heightTex;
uniform sampler2D ownerTex;
uniform vec2 texel;      // 1/Texturgröße
uniform vec2 cellSize;   // mm je Texel
uniform float top;
uniform float bottom;
uniform vec3 toolColors[8];
uniform vec3 wood;
uniform vec3 eye;
uniform vec3 wallNormal;
uniform float alpha;
in vec3 worldPos;
in vec2 uv;
in float isWall;
out vec4 color;
void main() {
    vec3 n;
    vec3 base;
    if (isWall > 0.5) {
        n = wallNormal;
        base = wood * 0.85;
    } else {
        float hl = texture(heightTex, uv - vec2(texel.x, 0.0)).r;
        float hr = texture(heightTex, uv + vec2(texel.x, 0.0)).r;
        float hd = texture(heightTex, uv - vec2(0.0, texel.y)).r;
        float hu = texture(heightTex, uv + vec2(0.0, texel.y)).r;
        n = normalize(vec3((hl - hr) / (2.0 * cellSize.x), (hd - hu) / (2.0 * cellSize.y), 1.0));
        int owner = int(texture(ownerTex, uv).r * 255.0 + 0.5);
        float z = texture(heightTex, uv).r;
        if (owner == 0 || z > top - 0.001) {
            base = wood;
        } else {
            base = toolColors[(owner - 1) % 8];
            float depth = clamp((top - z) / max(top - bottom, 0.001), 0.0, 1.0);
            base *= 1.0 - 0.35 * depth;
        }
        if (z <= bottom + 0.001) base = vec3(0.18, 0.18, 0.2);
    }
    vec3 l1 = normalize(vec3(-0.4, -0.7, 0.9));
    vec3 v = normalize(eye - worldPos);
    float diff = max(dot(n, l1), 0.0) * 0.65 + max(dot(n, v), 0.0) * 0.30;
    vec3 h = normalize(l1 + v);
    float spec = pow(max(dot(n, h), 0.0), 40.0) * 0.15;
    color = vec4(base * (0.25 + diff) + vec3(spec), alpha);
}
"""

LIT_VS = """
#version 330 core
layout(location = 0) in vec3 pos;
layout(location = 1) in vec3 nrm;
uniform mat4 mvp;
uniform vec3 offset;
out vec3 normal;
void main() {
    normal = normalize(nrm);
    gl_Position = mvp * vec4(pos + offset, 1.0);
}
"""

LIT_FS = """
#version 330 core
uniform vec3 base;
uniform float alpha;
in vec3 normal;
out vec4 color;
void main() {
    vec3 l1 = normalize(vec3(-0.4, -0.7, 0.9));
    vec3 l2 = normalize(vec3(0.6, 0.5, 0.3));
    float d = max(dot(normal, l1), 0.0) * 0.7 + max(dot(normal, l2), 0.0) * 0.3;
    color = vec4(base * (0.3 + d), alpha);
}
"""

LINE_VS = """
#version 330 core
layout(location = 0) in vec3 pos;
layout(location = 1) in vec3 col;
uniform mat4 mvp;
out vec3 c;
void main() { c = col; gl_Position = mvp * vec4(pos, 1.0); }
"""

LINE_FS = """
#version 330 core
uniform float alpha;
in vec3 c;
out vec4 color;
void main() { color = vec4(c, alpha); }
"""


class SolidSimView(QOpenGLWidget):
    """3D-Volumensimulation (OpenGL)."""

    failed = Signal()
    """OpenGL ließ sich doch nicht starten (die Seite nimmt dann die einfache Ansicht)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("solid_view")
        self.setFormat(surface_format())
        self.setMinimumSize(300, 240)
        self.hm: Heightmap | None = None
        self.factor = 1
        self.tool: Tool | None = None
        self.tool_pos: tuple[float, float, float] | None = None
        self.moves: list[Move] = []
        self.alpha = {"stock": 1.0, "paths": 0.3, "tool": 1.0}
        self.ok = False
        """True, sobald OpenGL läuft (sonst bleibt die Fläche leer)."""
        self.reset_view()
        self._drag: QPointF | None = None
        self._button = Qt.MouseButton.NoButton
        self._need_full = True
        self._need_tool = True
        self._need_paths = True
        self._tex_size = (0, 0)
        self._grid = (1, 1)

    # --- Daten -------------------------------------------------------------------
    def set_heightmap(self, hm: Heightmap | None) -> None:
        if hm is not self.hm:
            self._need_full = True
            if hm is not None and (self.hm is None or hm.z.shape != self.hm.z.shape):
                self._fitted = False
        self.hm = hm
        self.update()

    def set_tool(self, tool: Tool | None, pos: tuple[float, float, float] | None) -> None:
        if tool is not self.tool:
            self._need_tool = True
        self.tool = tool
        self.tool_pos = pos
        self.update()

    def set_moves(self, moves: list[Move]) -> None:
        self.moves = moves
        self._need_paths = True
        self.update()

    # --- Ansicht -----------------------------------------------------------------
    def reset_view(self) -> None:
        self.azimuth = -60.0
        self.elevation = 35.0
        self.distance_factor = 1.6
        self.pan = QVector3D(0, 0, 0)
        self._fitted = False
        self.update()

    def set_view(self, azimuth: float, elevation: float) -> None:
        self.azimuth, self.elevation = azimuth, elevation
        self.update()

    def _extent(self) -> tuple[QVector3D, float]:
        hm = self.hm
        if hm is None:
            return QVector3D(0, 0, 0), 100.0
        rows, cols = hm.z.shape
        w, h = cols * hm.cell, rows * hm.cell
        center = QVector3D(hm.x0 + w / 2, hm.y0 + h / 2, (hm.top + hm.bottom) / 2)
        return center, max(w, h, 10.0)

    def matrices(self) -> tuple[QMatrix4x4, QVector3D]:
        center, size = self._extent()
        target = center + self.pan
        dist = size * self.distance_factor
        a, e = math.radians(self.azimuth), math.radians(self.elevation)
        eye = target + QVector3D(dist * math.cos(e) * math.cos(a),
                                 dist * math.cos(e) * math.sin(a), dist * math.sin(e))
        proj = QMatrix4x4()
        proj.perspective(35.0, max(self.width(), 1) / max(self.height(), 1),
                         size * 0.02, size * 20)
        view = QMatrix4x4()
        view.lookAt(eye, target, QVector3D(0, 0, 1))
        return proj * view, eye

    def mousePressEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self._drag = event.position()
        self._button = event.button()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        if self._drag is None:
            return
        d = event.position() - self._drag
        self._drag = event.position()
        if self._button == Qt.MouseButton.LeftButton:
            self.azimuth = (self.azimuth - d.x() * 0.4) % 360
            self.elevation = max(-5.0, min(89.0, self.elevation + d.y() * 0.3))
        else:
            _c, size = self._extent()
            k = size * self.distance_factor / max(self.height(), 1) * 0.8
            a = math.radians(self.azimuth)
            right = QVector3D(-math.sin(a), math.cos(a), 0)
            fwd = QVector3D(-math.cos(a), -math.sin(a), 0)
            self.pan += right * (-d.x() * k) + fwd * (d.y() * k)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self._drag = None

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # Qt-Methodenname
        self.reset_view()

    def wheelEvent(self, event: QWheelEvent) -> None:  # Qt-Methodenname
        steps = event.angleDelta().y() / 120.0
        self.distance_factor = max(0.05, min(10.0, self.distance_factor * 0.87 ** steps))
        self.update()

    # --- OpenGL ------------------------------------------------------------------
    def initializeGL(self) -> None:  # Qt-Methodenname
        ctx = self.context()
        if ctx is None or not ctx.isValid() or ctx.format().majorVersion() < 3:
            QTimer.singleShot(0, self.failed.emit)
            return
        self.gl = ctx.extraFunctions()
        surface = self._program(SURFACE_VS, SURFACE_FS)
        lit = self._program(LIT_VS, LIT_FS)
        lines = self._program(LINE_VS, LINE_FS)
        if surface is None or lit is None or lines is None:
            QTimer.singleShot(0, self.failed.emit)
            return
        self.surface, self.lit, self.lines = surface, lit, lines
        self.vao = QOpenGLVertexArrayObject(self)
        self.vao.create()
        self.tool_vao = QOpenGLVertexArrayObject(self)
        self.tool_vao.create()
        self.tool_vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.tool_vbo.create()
        self.line_vao = QOpenGLVertexArrayObject(self)
        self.line_vao.create()
        self.line_vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.line_vbo.create()
        self.height_tex: QOpenGLTexture | None = None
        self.owner_tex: QOpenGLTexture | None = None
        self.tool_ranges: list[tuple[int, int, tuple[float, float, float]]] = []
        self.line_count = 0
        self.ok = True

    def _program(self, vs: str, fs: str) -> QOpenGLShaderProgram | None:
        p = QOpenGLShaderProgram(self)
        if not (p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vs)
                and p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, fs)
                and p.link()):
            return None
        return p

    def _make_textures(self) -> None:
        hm = self.hm
        assert hm is not None
        for tex in (self.height_tex, self.owner_tex):
            if tex is not None:
                tex.destroy()
        rows, cols = hm.z.shape
        self.factor = max(1, math.ceil(max(rows, cols) / MAX_TEX))
        z, owner = display_arrays(hm, self.factor)
        h, w = z.shape
        self._tex_size = (w, h)
        self.height_tex = self._texture(w, h, QOpenGLTexture.TextureFormat.R32F,
                                        QOpenGLTexture.PixelFormat.Red,
                                        QOpenGLTexture.PixelType.Float32, z)
        self.owner_tex = self._texture(w, h, QOpenGLTexture.TextureFormat.R8_UNorm,
                                       QOpenGLTexture.PixelFormat.Red,
                                       QOpenGLTexture.PixelType.UInt8, owner)
        self._grid = (min(w, MAX_GRID), min(h, MAX_GRID))
        hm.take_dirty()

    def _texture(self, w: int, h: int, fmt: QOpenGLTexture.TextureFormat,
                 pix: QOpenGLTexture.PixelFormat, typ: QOpenGLTexture.PixelType,
                 data: np.ndarray) -> QOpenGLTexture:
        tex = QOpenGLTexture(QOpenGLTexture.Target.Target2D)
        tex.setSize(w, h)
        tex.setFormat(fmt)
        tex.setMipLevels(1)
        tex.allocateStorage(pix, typ)
        tex.setMinMagFilters(QOpenGLTexture.Filter.Nearest, QOpenGLTexture.Filter.Nearest)
        tex.setWrapMode(QOpenGLTexture.WrapMode.ClampToEdge)
        opts = self._unpack()
        tex.setData(pix, typ, data.tobytes(), opts)
        return tex

    @staticmethod
    def _unpack() -> object:
        from PySide6.QtOpenGL import QOpenGLPixelTransferOptions

        opts = QOpenGLPixelTransferOptions()
        opts.setAlignment(1)
        return opts

    def _update_dirty(self) -> None:
        hm = self.hm
        assert hm is not None and self.height_tex is not None and self.owner_tex is not None
        d = hm.take_dirty()
        if d is None:
            return
        k = self.factor
        r0, r1, c0, c1 = d[0] // k * k, d[1], d[2] // k * k, d[3]
        assert hm.owner is not None
        if k > 1:
            z, owner = _block(hm.z[r0:r1, c0:c1], hm.owner[r0:r1, c0:c1], k)
        else:
            z = np.ascontiguousarray(hm.z[r0:r1, c0:c1])
            owner = np.ascontiguousarray(hm.owner[r0:r1, c0:c1])
        h, w = z.shape
        x, y = c0 // k, r0 // k
        w = min(w, self._tex_size[0] - x)
        h = min(h, self._tex_size[1] - y)
        if w <= 0 or h <= 0:
            return
        z = np.ascontiguousarray(z[:h, :w])
        owner = np.ascontiguousarray(owner[:h, :w])
        opts = self._unpack()
        self.height_tex.setData(x, y, 0, w, h, 1, QOpenGLTexture.PixelFormat.Red,
                                QOpenGLTexture.PixelType.Float32, z.tobytes(), opts)
        self.owner_tex.setData(x, y, 0, w, h, 1, QOpenGLTexture.PixelFormat.Red,
                               QOpenGLTexture.PixelType.UInt8, owner.tobytes(), opts)

    def _upload_tool(self) -> None:
        self._need_tool = False
        self.tool_ranges = []
        if self.tool is None:
            return
        verts, self.tool_ranges = tool_mesh(self.tool)
        self._upload(self.tool_vao, self.tool_vbo, self.lit, verts)

    def _upload_paths(self) -> None:
        self._need_paths = False
        data = path_lines(self.moves)
        self.line_count = len(data)
        if self.line_count:
            self._upload(self.line_vao, self.line_vbo, self.lines, data)

    def _upload(self, vao: QOpenGLVertexArrayObject, vbo: QOpenGLBuffer,
                prog: QOpenGLShaderProgram, data: np.ndarray) -> None:
        vao.bind()
        vbo.bind()
        raw = np.ascontiguousarray(data, np.float32).tobytes()
        vbo.allocate(raw, len(raw))
        prog.bind()
        prog.enableAttributeArray(0)
        prog.setAttributeBuffer(0, GL_FLOAT, 0, 3, 24)
        prog.enableAttributeArray(1)
        prog.setAttributeBuffer(1, GL_FLOAT, 12, 3, 24)
        vao.release()
        vbo.release()

    def paintGL(self) -> None:  # Qt-Methodenname
        if not self.ok:
            return
        gl = self.gl
        gl.glClearColor(*BACKGROUND, 1.0)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        hm = self.hm
        if hm is None:
            return
        gl.glEnable(GL_DEPTH_TEST)
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        if self._need_full:
            self._need_full = False
            self._make_textures()
        else:
            self._update_dirty()
        if self._need_tool:
            self._upload_tool()
        if self._need_paths:
            self._upload_paths()
        mvp, eye = self.matrices()
        self._draw_stock(hm, mvp, eye)
        if self.line_count and self.alpha["paths"] > 0.01:
            self.lines.bind()
            self.lines.setUniformValue("mvp", mvp)
            self.lines.setUniformValue1f("alpha", self.alpha["paths"])
            self.line_vao.bind()
            gl.glDrawArrays(GL_LINES, 0, self.line_count)
            self.line_vao.release()
        if self.tool_ranges and self.tool_pos is not None and self.alpha["tool"] > 0.01:
            self.lit.bind()
            self.lit.setUniformValue("mvp", mvp)
            self.lit.setUniformValue("offset", QVector3D(*self.tool_pos))
            self.lit.setUniformValue1f("alpha", self.alpha["tool"])
            self.tool_vao.bind()
            for first, count, color in self.tool_ranges:
                self.lit.setUniformValue("base", QVector3D(*color))
                gl.glDrawArrays(GL_TRIANGLES, first, count)
            self.tool_vao.release()

    def _draw_stock(self, hm: Heightmap, mvp: QMatrix4x4, eye: QVector3D) -> None:
        if self.alpha["stock"] <= 0.01 or self.height_tex is None or self.owner_tex is None:
            return
        gl = self.gl
        p = self.surface
        p.bind()
        rows, cols = hm.z.shape
        w, h = self._tex_size
        p.setUniformValue("mvp", mvp)
        p.setUniformValue("eye", eye)
        p.setUniformValue1i("heightTex", 0)
        p.setUniformValue1i("ownerTex", 1)
        p.setUniformValue("gridF", float(self._grid[0]), float(self._grid[1]))
        p.setUniformValue("origin", float(hm.x0), float(hm.y0))
        p.setUniformValue("size", float(cols * hm.cell), float(rows * hm.cell))
        p.setUniformValue("texel", 1.0 / w, 1.0 / h)
        p.setUniformValue("cellSize", float(cols * hm.cell / w), float(rows * hm.cell / h))
        p.setUniformValue1f("top", float(hm.top))
        p.setUniformValue1f("bottom", float(hm.bottom))
        p.setUniformValue1f("alpha", self.alpha["stock"])
        p.setUniformValue("wood", QVector3D(*WOOD))
        for i, c in enumerate(TOOL_COLORS):
            p.setUniformValue(f"toolColors[{i}]", QVector3D(*c))
        self.height_tex.bind(0)
        self.owner_tex.bind(1)
        self.vao.bind()
        gx, gy = self._grid
        p.setUniformValue1i("wall", 0)
        gl.glDrawArrays(GL_TRIANGLES, 0, gx * gy * 6)
        for wall, normal, n in ((1, (0, -1, 0), gx), (2, (0, 1, 0), gx),
                                (3, (1, 0, 0), gy), (4, (-1, 0, 0), gy)):
            p.setUniformValue1i("wall", wall)
            p.setUniformValue("wallNormal", QVector3D(*normal))
            gl.glDrawArrays(GL_TRIANGLES, 0, n * 6)
        self.vao.release()
