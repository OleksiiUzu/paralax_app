"""Parallax View для Android (Kivy).
Екран = «вікно» в 3D-кімнату. Перспектива залежить від нахилу телефона (акселерометр)
або від пальця (режим «Дотик»). Усе офлайн, без бекенду.
"""
import math
import random
import colorsys

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Ellipse, Quad, Rectangle
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

try:
    from plyer import accelerometer
except Exception:  # на ПК без плагіна
    accelerometer = None

DEPTH = 7.0
BASE_Z = 5.0
STEP = 0.5


def clamp(v, a, b):
    return max(a, min(b, v))


def hsv(h, s=0.8, v=0.9, a=1.0):
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, s, v)
    return (r, g, b, a)


class Scene(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.mode = 'tilt'
        self.invx = False
        self.invy = False
        self.ex = self.ey = 0.0
        self.ez = BASE_Z
        self.tx = self.ty = 0.0
        self.ref = None
        self.sensor_ok = False
        self.sensor_on = False
        self.t0 = 0.0
        self.stars = [(random.uniform(-1, 1), random.uniform(-1, 1),
                       -random.uniform(0.2, DEPTH - 0.2), random.uniform(170, 320))
                      for _ in range(90)]
        # t, fx, fy, z, size, hue, speed
        self.objs = [
            ('cube', -.55, .25, -2.2, .9, 190, .7),
            ('sphere', .5, -.15, -3.6, .5, 315, 0),
            ('cube', .25, .6, -5.0, 1.1, 50, -.5),
            ('sphere', -.35, -.5, .9, .22, 110, 0),
            ('cube', -.1, -.2, -.3, .35, 280, 1.2),
            ('sphere', .7, .55, -1.2, .28, 25, 0),
        ]
        self.enable_sensor()
        Clock.schedule_interval(self.update, 1 / 60.0)

    # ---------- сенсор ----------
    def enable_sensor(self):
        if accelerometer is None:
            return
        try:
            accelerometer.enable()
            self.sensor_on = True
        except Exception:
            self.sensor_on = False

    def read_sensor(self):
        if not self.sensor_on:
            return
        try:
            a = accelerometer.acceleration
        except Exception:
            return
        if not a or any(v is None for v in a):
            return
        self.sensor_ok = True
        ax, ay, az = a
        ang_x = math.atan2(ax, math.hypot(ay, az))
        ang_y = math.atan2(az, ay)
        if self.ref is None:
            self.ref = (ang_x, ang_y)
        dx = ang_x - self.ref[0]
        dy = ang_y - self.ref[1]
        dy = (dy + math.pi) % (2 * math.pi) - math.pi
        self.tx = clamp(math.tan(clamp(dx, -.8, .8)) * BASE_Z, -3, 3)
        self.ty = clamp(-math.tan(clamp(dy, -.8, .8)) * BASE_Z, -3, 3)

    def calibrate(self):
        self.ref = None
        self.tx = self.ty = 0.0

    # ---------- дотик ----------
    def _touch(self, touch):
        if self.mode != 'touch':
            return
        self.tx = (touch.x / self.width - .5) * 5
        self.ty = (touch.y / self.height - .5) * 5

    def on_touch_down(self, touch):
        self._touch(touch)
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        self._touch(touch)
        return super().on_touch_move(touch)

    # ---------- оновлення ----------
    def update(self, dt):
        self.t0 += dt
        if self.mode == 'tilt':
            self.read_sensor()
        sx = -1 if self.invx else 1
        sy = -1 if self.invy else 1
        self.ex += (self.tx * sx - self.ex) * .22
        self.ey += (self.ty * sy - self.ey) * .22
        self.ez = BASE_Z
        self.redraw()

    # ---------- проєкція ----------
    def P(self, x, y, z):
        t = self.ez / (self.ez - z)
        return (self.W / 2 + (self.ex + (x - self.ex) * t) * self.U,
                self.H / 2 + (self.ey + (y - self.ey) * t) * self.U, t)

    def line(self, a, b, col, w=1.0):
        p = self.P(*a)
        q = self.P(*b)
        Color(*col)
        Line(points=[p[0], p[1], q[0], q[1]], width=w)

    def depth_col(self, z, a):
        return hsv(200 - z * 6, .65, 1.0, clamp(a * (1 + z / (DEPTH * 1.15)), .05, 1))

    # ---------- малювання ----------
    def redraw(self):
        self.W, self.H = float(self.width), float(self.height)
        if self.W < 2 or self.H < 2:
            return
        self.U = min(self.W, self.H) / 2
        HW, HH = self.W / 2 / self.U, self.H / 2 / self.U
        self.canvas.clear()
        with self.canvas:
            Color(0, 0, 0, 1)
            Rectangle(pos=self.pos, size=self.size)
            self.draw_room(HW, HH)
            self.draw_stars()
            items = []
            for (t, fx, fy, z, s, h, sp) in self.objs:
                bob = math.sin(self.t0 * 1.3 + h) * .12 if t == 'sphere' else 0
                items.append((z, t, fx * HW, fy * HH + bob, s, h, sp))
            items.sort(key=lambda i: i[0])
            for (z, t, cx, cy, s, h, sp) in items:
                if z < 0:
                    self.draw_stick(cx, cy, z, HH, h)
                if t == 'cube':
                    self.draw_cube(cx, cy, z, s, h, sp)
                else:
                    self.draw_sphere(cx, cy, z, s, h)

    def draw_room(self, HW, HH):
        # задня стінка
        a = self.P(-HW, -HH, -DEPTH)
        b = self.P(HW, HH, -DEPTH)
        Color(.04, .08, .18, 1)
        Rectangle(pos=(a[0], a[1]), size=(b[0] - a[0], b[1] - a[1]))
        # рамки по глибині
        z = 0.0
        while z >= -DEPTH - 1e-6:
            c = self.depth_col(z, .55)
            pts = []
            for (x, y) in ((-HW, -HH), (HW, -HH), (HW, HH), (-HW, HH)):
                p = self.P(x, y, z)
                pts += [p[0], p[1]]
            Color(*c)
            Line(points=pts, width=1.2, close=True)
            z -= STEP
        # поздовжні лінії
        nx = max(1, round(HW * 2 / STEP))
        ny = max(1, round(HH * 2 / STEP))
        lc = (.31, .67, 1.0, .35)
        for i in range(nx + 1):
            x = -HW + i * (HW * 2 / nx)
            self.line((x, -HH, 0), (x, -HH, -DEPTH), lc)
            self.line((x, HH, 0), (x, HH, -DEPTH), lc)
        for i in range(ny + 1):
            y = -HH + i * (HH * 2 / ny)
            self.line((-HW, y, 0), (-HW, y, -DEPTH), lc)
            self.line((HW, y, 0), (HW, y, -DEPTH), lc)
        # сітка на задній стінці
        gc = (.47, .78, 1.0, .25)
        for i in range(nx + 1):
            x = -HW + i * (HW * 2 / nx)
            self.line((x, -HH, -DEPTH), (x, HH, -DEPTH), gc)
        for i in range(ny + 1):
            y = -HH + i * (HH * 2 / ny)
            self.line((-HW, y, -DEPTH), (HW, y, -DEPTH), gc)

    def draw_stars(self):
        HW, HH = self.W / 2 / self.U, self.H / 2 / self.U
        for (x, y, z, h) in self.stars:
            px, py, t = self.P(x * HW, y * HH, z)
            r = max(.6, 2.2 * t) * 1.6
            Color(*hsv(h, .5, 1.0, .35 + .5 * t))
            Ellipse(pos=(px - r, py - r), size=(2 * r, 2 * r))

    def draw_stick(self, cx, cy, z, HH, h):
        col = hsv(h, .6, .9, .35)
        self.line((cx, cy, z), (cx, -HH, z), col)
        px, py, t = self.P(cx, -HH, z)
        Color(*col)
        Line(ellipse=(px - 10 * t, py - 4 * t, 20 * t, 8 * t), width=1.3)

    def draw_cube(self, cx, cy, z, s, h, sp):
        a = self.t0 * (sp or .6)
        b = self.t0 * .37
        ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
        half = s / 2
        verts = []
        for (x, y, zz) in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                           (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)):
            x *= half
            y *= half
            zz *= half
            x1 = x * ca + zz * sa
            z1 = -x * sa + zz * ca
            y1 = y * cb - z1 * sb
            z2 = y * sb + z1 * cb
            verts.append((cx + x1, cy + y1, z + z2))
        faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (0, 3, 7, 4), (1, 2, 6, 5)]
        scored = sorted(faces, key=lambda f: sum(verts[i][2] for i in f) / 4)
        for k, f in enumerate(scored):
            pts = []
            for i in f:
                p = self.P(*verts[i])
                pts += [p[0], p[1]]
            Color(*hsv(h, .8, .35 + k * .08, .6))
            Quad(points=pts)
            Color(*hsv(h, .5, 1.0, .95))
            Line(points=pts, width=1.5, close=True)

    def draw_sphere(self, cx, cy, z, s, h):
        px, py, t = self.P(cx, cy, z)
        r = s * self.U * t
        Color(*hsv(h, .85, .3, 1))
        Ellipse(pos=(px - r, py - r), size=(2 * r, 2 * r))
        r2 = r * .8
        Color(*hsv(h, .85, .85, 1))
        Ellipse(pos=(px - r2 - r * .08, py - r2 + r * .08), size=(2 * r2, 2 * r2))
        r3 = r * .28
        Color(*hsv(h, .25, 1.0, .9))
        Ellipse(pos=(px - r * .4 - r3 / 2, py + r * .25 - r3 / 2), size=(r3, r3))


class ParallaxApp(App):
    def build(self):
        Window.clearcolor = (0, 0, 0, 1)
        root = FloatLayout()
        self.scene = Scene()
        root.add_widget(self.scene)

        self.status = Button(text='', size_hint=(1, None), height=34, pos_hint={'top': 1},
                             background_color=(0, 0, 0, 0), color=(.6, 1, .85, 1), font_size='12sp')
        root.add_widget(self.status)

        bar = FloatLayout(size_hint=(1, None), height=56, pos_hint={'x': 0, 'y': 0})
        names = [('Нахил/Дотик', self.toggle_mode), ('Калібр.', self.calib),
                 ('Інв. X', self.inv_x), ('Інв. Y', self.inv_y)]
        for i, (txt, cb) in enumerate(names):
            b = Button(text=txt, size_hint=(.24, 1), pos_hint={'x': .02 + i * .245, 'y': 0},
                       background_color=(.05, .1, .2, .8), font_size='13sp')
            b.bind(on_release=lambda _b, cb=cb: cb())
            bar.add_widget(b)
        root.add_widget(bar)
        Clock.schedule_interval(self.refresh_status, .5)
        return root

    def toggle_mode(self):
        s = self.scene
        s.mode = 'touch' if s.mode == 'tilt' else 'tilt'
        s.calibrate()

    def calib(self):
        self.scene.calibrate()

    def inv_x(self):
        self.scene.invx = not self.scene.invx

    def inv_y(self):
        self.scene.invy = not self.scene.invy

    def refresh_status(self, dt):
        s = self.scene
        if s.mode == 'tilt' and not s.sensor_ok:
            txt = 'Датчик нахилу не відповідає — спробуй режим «Дотик»'
        else:
            txt = 'Режим: %s | X%s Y%s' % ('нахил' if s.mode == 'tilt' else 'дотик',
                                          ' інв' if s.invx else '', ' інв' if s.invy else '')
        self.status.text = txt

    def on_pause(self):
        return True


if __name__ == '__main__':
    ParallaxApp().run()
