import sys, os, math
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QSlider, QLabel
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtGui import QSurfaceFormat
from OpenGL.GL import *
from OpenGL.GLU import *

class SimpleOBJ:
    def __init__(self, path):
        self.path = path
        self.vertices = []
        self.texcoords = []
        self.normals = []
        self.tris = []
        self.draw_vertices = []
        self.draw_normals = []
        self.draw_texcoords = []
        self.minv = (0,0,0)
        self.maxv = (0,0,0)
        self.center = (0,0,0)
        self._load()
        self._finalize()

    def _load(self):
        v, vt, vn = [], [], []
        faces = []
        if not os.path.exists(self.path):
            raise FileNotFoundError(self.path)
        with open(self.path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"): continue
                parts = s.split()
                tag = parts[0].lower()

                if tag == "v" and len(parts) >= 4:
                    v.append((float(parts[1]), float(parts[2]), float(parts[3])))
                elif tag == "vt" and len(parts) >= 3:
                    vt.append((float(parts[1]), float(parts[2])))
                elif tag == "vn" and len(parts) >= 4:
                    vn.append((float(parts[1]), float(parts[2]), float(parts[3])))
                elif tag == "f" and len(parts) >= 4:
                    face = []
                    for tok in parts[1:]:
                        vi = ti = ni = None
                        toks = tok.split("/")
                        if len(toks) == 1:
                            vi = int(toks[0]) - 1
                        elif len(toks) == 2:
                            vi = int(toks[0]) - 1
                            if toks[1]: ti = int(toks[1]) - 1
                        else:
                            vi = int(toks[0]) - 1
                            if toks[1]: ti = int(toks[1]) - 1
                            if toks[2]: ni = int(toks[2]) - 1
                        face.append((vi, ti, ni))
                    faces.append(face)

        tris = []
        for f in faces:
            if len(f) < 3: continue
            for k in range(1, len(f)-1):
                tris.append((f[0], f[k], f[k+1]))

        self.vertices = v
        self.texcoords = vt
        self.normals = vn
        self.tris = tris

    @staticmethod
    def _sub(a,b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
    @staticmethod
    def _cross(a,b):
        return (a[1]*b[2]-a[2]*b[1],
                a[2]*b[0]-a[0]*b[2],
                a[0]*b[1]-a[1]*b[0])
    @staticmethod
    def _normalize(v):
        L = math.sqrt(v[0]**2+v[1]**2+v[2]**2)
        return (0,0,1) if L == 0 else (v[0]/L, v[1]/L, v[2]/L)

    def _face_normal(self,a,b,c):
        ab = self._sub(b,a)
        ac = self._sub(c,a)
        return self._normalize(self._cross(ab,ac))

    def _finalize(self):
        if not self.vertices:
            self.minv = (0,0,0); self.maxv = (0,0,0); self.center = (0,0,0)
            return
        xs = [p[0] for p in self.vertices]
        ys = [p[1] for p in self.vertices]
        zs = [p[2] for p in self.vertices]
        self.minv = (min(xs), min(ys), min(zs))
        self.maxv = (max(xs), max(ys), max(zs))
        self.center = ((self.minv[0]+self.maxv[0])*0.5,
                       (self.minv[1]+self.maxv[1])*0.5,
                       (self.minv[2]+self.maxv[2])*0.5)

        has_vn = len(self.normals) > 0
        has_vt = len(self.texcoords) > 0

        for tri in self.tris:
            p = []
            n = []
            t = []
            for (vi, ti, ni) in tri:
                p.append(self.vertices[vi] if vi is not None else (0,0,0))
                if has_vt and ti is not None:
                    t.append(self.texcoords[ti])
                else:
                    t.append((0.0,0.0))
                if has_vn and ni is not None:
                    n.append(self.normals[ni])
                else:
                    n.append(None)
            if any(x is None for x in n):
                fn = self._face_normal(p[0], p[1], p[2])
                n = [fn,fn,fn]
            for i in range(3):
                self.draw_vertices.append(p[i])
                self.draw_normals.append(self._normalize(n[i]))
                self.draw_texcoords.append(t[i])

    def height(self):
        return self.maxv[1] - self.minv[1]

    def scaled_height(self, scale):
        return self.height() * scale


class Arm7Viewer(QOpenGLWidget):
    def __init__(self, paths):
        super().__init__()

        self.ang_base   = 0.0
        self.ang_chasis = 0.0
        self.ang_brazo  = 0.0
        self.ang_muneca = 0.0
        self.ang_garra  = 0.0
        self.ang_codo   = 0.0

        self.rot_x = 20.0
        self.rot_y = -30.0
        self.zoom = 6.0
        self.pan_x = 0.0
        self.pan_y = 0.0

        self._last = QPoint()
        self._mode = None

        def load_ok(path):
            if path and os.path.exists(path):
                try:
                    m = SimpleOBJ(path)
                    print(f"Loaded: {path} (verts={len(m.vertices)}, tris={len(m.tris)})")
                    return m
                except Exception as e:
                    print(f"ERROR loading {path}: {e}")
                    return None
            else:
                print(f"WARNING: not found -> {path}")
                return None

        self.base   = load_ok(paths.get("base"))
        self.chasis = load_ok(paths.get("chasis"))
        self.carro  = load_ok(paths.get("carro"))
        self.brazo  = load_ok(paths.get("brazo1"))
        self.muneca = load_ok(paths.get("brazo2"))
        self.garra  = load_ok(paths.get("garra"))

        # Escala uniforme: todos los modelos se normalizan a 1 unidad de altura
        # y luego se escalan con global_scale
        self.global_scale = 0.32

        def norm_scale(obj):
            """Escala para que la pieza tenga 1 unidad de altura en espacio local."""
            if not obj: return 1.0
            h = obj.height()
            return 1.0 / h if h > 1e-6 else 1.0

        self.ns_base   = norm_scale(self.base)
        self.ns_chasis = norm_scale(self.chasis)
        self.ns_carro  = norm_scale(self.carro)
        self.ns_brazo  = norm_scale(self.brazo)
        self.ns_muneca = norm_scale(self.muneca)
        self.ns_garra  = norm_scale(self.garra)

    def initializeGL(self):
        glClearColor(0.07, 0.08, 0.12, 1)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_POSITION, [4, 8, 10, 1])
        glLightfv(GL_LIGHT0, GL_DIFFUSE,  [1,1,1,1])
        glEnable(GL_NORMALIZE)
        glShadeModel(GL_SMOOTH)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)

    def resizeGL(self, w, h):
        glViewport(0,0,w,max(1,h))
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(45.0, w/max(1,h), 0.1, 100.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glLoadIdentity()

        gluLookAt(0, 0, self.zoom,  0, 0, 0,  0, 1, 0)
        glTranslatef(self.pan_x, -self.pan_y, 0.0)
        glRotatef(self.rot_x, 1, 0, 0)
        glRotatef(self.rot_y, 0, 1, 0)

        # Escala global aplicada una sola vez
        glScalef(self.global_scale, self.global_scale, self.global_scale)

        # Grilla
        glDisable(GL_LIGHTING)
        glBegin(GL_LINES)
        glColor3f(0.28, 0.30, 0.32)
        for i in range(-4,5):
            glVertex3f(i, 0, -4); glVertex3f(i, 0, 4)
            glVertex3f(-4, 0, i); glVertex3f(4, 0, i)
        glEnd()
        glEnable(GL_LIGHTING)

        if not self.base:
            return

        # ── ESTRATEGIA DE ENSAMBLAJE ──────────────────────────────────────────
        # Cada pieza se normaliza a 1 unidad de altura (ns_*).
        # El origen de cada pieza se lleva a (0,0,0) con glTranslate(-center_x, -minv_y, -center_z).
        # Así la pieza queda: base en Y=0, tope en Y=1 (espacio normalizado).
        # Para apilar la siguiente pieza basta mover 1 unidad en Y desde el tope anterior.
        # Las rotaciones articulares se aplican ANTES de centrar, girando en torno al origen local.
        # ─────────────────────────────────────────────────────────────────────

        glPushMatrix()

        # ── 1. BASE (rojo) ────────────────────────────────────────────────────
        glColor3f(0.8, 0.2, 0.2)
        glRotatef(self.ang_base, 0, 1, 0)          # giro articular base
        glPushMatrix()
            # Centrar y normalizar
        glScalef(self.ns_base, self.ns_base, self.ns_base)
        glTranslatef(-self.base.center[0], -self.base.minv[1], -self.base.center[2])
        self._draw_model_immediate(self.base)
        glPopMatrix()
        # Después de dibujar la base, su tope normalizado está en Y=1.
        # Subimos 1 unidad para que la siguiente pieza empiece ahí.
        glTranslatef(0, 1.0, 0)

        if self.chasis:
            # ── 2. CHASIS (azul) ──────────────────────────────────────────────
            glColor3f(0.2, 0.4, 0.8)
            glRotatef(self.ang_chasis, 0, 1, 0)    # giro articular chasis
            glPushMatrix()
            glScalef(self.ns_chasis, self.ns_chasis, self.ns_chasis)
            glTranslatef(-self.chasis.center[0], -self.chasis.minv[1], -self.chasis.center[2])
            self._draw_model_immediate(self.chasis)
            glPopMatrix()
            glTranslatef(0, 1.0, 0)

            if self.carro:
                # ── 3. CARRO (naranja) ────────────────────────────────────────
                glColor3f(1.0, 0.5, 0.0)
                glPushMatrix()
                glScalef(self.ns_carro, self.ns_carro, self.ns_carro)
                glTranslatef(-self.carro.center[0], -self.carro.minv[1], -self.carro.center[2])
                self._draw_model_immediate(self.carro)
                glPopMatrix()
                glTranslatef(0, 1.0, 0)

                if self.brazo:
                    # ── 4. BRAZO 1 (gris) ─────────────────────────────────────
                    glColor3f(0.7, 0.7, 0.7)
                    glRotatef(self.ang_brazo, 0, 0, 1)   # giro articular brazo (pitch)
                    glPushMatrix()
                    glScalef(self.ns_brazo, self.ns_brazo, self.ns_brazo)
                    glTranslatef(-self.brazo.center[0], -self.brazo.minv[1], -self.brazo.center[2])
                    self._draw_model_immediate(self.brazo)
                    glPopMatrix()
                    glTranslatef(0, 1.0, 0)

                    if self.muneca:
                        # ── 5. MUÑECA / BRAZO 2 (morado) ──────────────────────
                        glColor3f(0.6, 0.2, 0.8)
                        glRotatef(self.ang_muneca, 0, 1, 0)
                        glPushMatrix()
                        glScalef(self.ns_muneca, self.ns_muneca, self.ns_muneca)
                        glTranslatef(-self.muneca.center[0], -self.muneca.minv[1], -self.muneca.center[2])
                        self._draw_model_immediate(self.muneca)
                        glPopMatrix()
                        glTranslatef(0, 1.0, 0)

                        if self.garra:
                            # ── 6. GARRA (cian) ───────────────────────────────
                            glColor3f(0.0, 0.8, 1.0)
                            glRotatef(self.ang_garra, 0, 1, 0)
                            glPushMatrix()
                            glScalef(self.ns_garra, self.ns_garra, self.ns_garra)
                            glTranslatef(-self.garra.center[0], -self.garra.minv[1], -self.garra.center[2])
                            self._draw_model_immediate(self.garra)
                            glPopMatrix()

        glPopMatrix()

    def _draw_model_immediate(self, model):
        if not model:
            return
        glBegin(GL_TRIANGLES)
        for i in range(len(model.draw_vertices)):
            nx, ny, nz = model.draw_normals[i]
            vx, vy, vz = model.draw_vertices[i]
            glNormal3f(nx, ny, nz)
            glVertex3f(vx, vy, vz)
        glEnd()

    def mousePressEvent(self, e):
        self._last = e.position().toPoint()
        if e.button() == Qt.MouseButton.LeftButton and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self._mode = 'rotate'
        else:
            self._mode = 'pan'

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        dx = pos.x() - self._last.x()
        dy = pos.y() - self._last.y()
        self._last = pos

        if self._mode == 'rotate':
            self.rot_y += dx * 0.5
            self.rot_x += dy * 0.5
            self.rot_x = max(-89.9, min(89.9, self.rot_x))
        else:
            s = self.zoom * 0.002
            self.pan_x += dx * s
            self.pan_y += dy * s

        self.update()

    def wheelEvent(self, e):
        delta = e.angleDelta().y() / 120.0
        self.zoom -= delta * 0.25
        self.zoom = max(2.0, min(18.0, self.zoom))
        self.update()


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Garra 7 piezas - Unión corregida")

        base_dir = os.path.dirname(os.path.abspath(__file__))

        paths = {
            "base":   os.path.join(base_dir, "base.obj"),
            "chasis": os.path.join(base_dir, "Chasis.obj"),
            "carro":  os.path.join(base_dir, "carro.obj"),
            "brazo1": os.path.join(base_dir, "Brazo1.obj"),
            "brazo2": os.path.join(base_dir, "Brazo2.obj"),
            "garra":  os.path.join(base_dir, "Garra.obj")
        }

        self.viewer = Arm7Viewer(paths)

        layout = QVBoxLayout(self)
        layout.addWidget(self.viewer, stretch=1)

        def make_slider(text, mn, mx, attr):
            row = QHBoxLayout()
            lbl = QLabel(text)
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(mn, mx)
            s.setValue(0)
            s.valueChanged.connect(lambda v, a=attr: setattr(self.viewer, a, float(v)) or self.viewer.update())
            row.addWidget(lbl)
            row.addWidget(s)
            return row

        layout.addLayout(make_slider("Base (Y)    ", -180, 180, "ang_base"))
        layout.addLayout(make_slider("Chasis (Y)  ", -180, 180, "ang_chasis"))
        layout.addLayout(make_slider("Brazo (Z)   ", -120, 120, "ang_brazo"))
        layout.addLayout(make_slider("Muñeca (Y)  ", -120, 120, "ang_muneca"))
        layout.addLayout(make_slider("Garra (ap)  ",    0,  60, "ang_garra"))
        layout.addLayout(make_slider("Codo (brazo2)", -180, 180, "ang_codo"))

        hint = QLabel("Left-drag: rotar | Shift+drag: pan | Rueda: zoom | Sliders: articulaciones")
        layout.addWidget(hint)

        self.resize(1100, 800)


def main():
    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setVersion(2,1)
    QSurfaceFormat.setDefaultFormat(fmt)

    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()