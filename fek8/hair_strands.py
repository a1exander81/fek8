"""Live Cam: grow long hair on the head in the webcam picture.

The strands are made up once, as 3D curves in head space, when the camera starts. For every picture they are turned
with the head, hang straight down below it, swing a little when it moves, and are drawn by the graphics chip
(moderngl) in the hair colour measured by fek8/hair.py. To sit in the picture instead
of on it, they grow out from under the person's own hair, follow its outline, thin out at the tips, and get the
softness, grain and light of the camera picture.

Head space: the origin is between the eyes and one unit is the distance between them; x is right in the picture,
y down, z towards the camera.
"""
import cv2
import numpy as np

from fek8.hair import LEVELS

LENGTHS = {'Shoulder': 5.2, 'Long': 8.5, 'Very long': 11.0}
STYLES = {
    'Straight': dict(wave=0.0, turns=0.5, curl=0.0, volume=0.8, gather=0.55),
    'Wavy': dict(wave=0.17, turns=0.36, curl=0.0, volume=1.1, gather=0.62),
    'Curly': dict(wave=0.2, turns=0.62, curl=1.0, volume=1.5, gather=0.93),
}

STRANDS, STEPS = 14000, 44
ROWS = np.arange(-1.6, 1.61, 0.2)  # heights at which the person's own hair is measured, to fit the strands to it
TEMPLE = 0.95                   # nearer the middle than this the strands are left where they are, beside the face
SKULL, SKULL_SIZE = np.array([0, -0.35, -1.15]), np.array([1.25, 1.45, 1.6])
FACE, FACE_SIZE = np.array([0, 0.45, -1.0]), np.array([0.98, 1.45, 0.95])
MAX_DRAW_HEIGHT = 1440          # strands are drawn at twice the picture's size, up to this, then scaled down
KEEP_WITHOUT_FACE = 4           # pictures to keep the hair up when the face isn't found, so it doesn't blink

# dark brown, for someone with no hair in the photo or on their head
PLAIN_LOOK = dict(levels=np.linspace(3, 38, len(LEVELS)), colour=np.tile([4.0, 9.0], (len(LEVELS), 1)))


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)


def _ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def grow(length, wave, turns, curl, volume, gather, parting=0.12, seed=3):
    """The strands: points (strand, step, xyz), and what the shader needs to know about each strand."""
    rng = np.random.default_rng(seed)
    # roots all over the scalp, down to a hairline that is high at the forehead and low at the back
    root = _unit(rng.normal(size=(STRANDS * 4, 3)))
    hairline = np.interp(root[:, 2], [-0.6, -0.1, 0.25, 0.55], [0.55, 0.25, -0.25, -0.66])
    root = root[root[:, 1] < hairline][:STRANDS]
    n = len(root)
    point = SKULL + root * SKULL_SIZE
    side = np.where(point[:, 0] > parting, 1.0, -1.0)
    outer = rng.random(n)                       # 0 = against the head, 1 = top layer
    lift = 1.02 + volume * (0.02 + 0.13 * outer)

    away = _unit(root / SKULL_SIZE)
    heading = _unit(np.stack([side, np.full(n, -0.05), np.where(root[:, 2] > 0, -0.25, -0.1)], 1) + away * 0.7)
    step = (length * (1 - 0.22 * rng.random(n) ** 2) * (1 + 0.03 * rng.normal(size=n)) / STEPS)[:, None]
    points = np.empty((n, STEPS + 1, 3))
    points[:, 0] = point
    for k in range(STEPS):
        pull = step / 0.18
        heading = _unit(heading * np.array([0.8, 1, 0.8]) ** pull + np.array([0, 0.3, 0]) * pull)
        ahead = point + heading * step
        # lie on the head, never inside it
        out = (ahead - SKULL) / SKULL_SIZE
        far = np.linalg.norm(out, axis=1)
        shell = np.minimum(lift, 1.02 + (0.25 + k) * 0.03)
        ahead = np.where((far < shell)[:, None], SKULL + out / np.maximum(far, 1e-6)[:, None] * shell[:, None] * SKULL_SIZE, ahead)
        # part around the face, then close in along the neck
        beside = np.interp(ahead[:, 1], [-1.5, -1.05, -0.2, 1.2, 2.2, 3.4], [0, 0.7, 1.12, 1.06, 0.86, 0.62]) + 0.3 * outer * volume
        over_face = (ahead[:, 2] > -1.3) & (np.abs(ahead[:, 0]) < beside) & (ahead[:, 1] > -1.45)
        ahead[:, 0] = np.where(over_face, ahead[:, 0] + (side * beside - ahead[:, 0]) * 0.55, ahead[:, 0])
        heading = _unit(ahead - point)
        point = ahead
        points[:, k + 1] = point

    # locks: strands gather round a leader on their side of the parting, and wave together
    locks = 220
    leader = rng.choice(n, locks, replace=False)
    apart = ((points[:, 0, None] - points[None, leader, 0]) ** 2).sum(-1) + (side[:, None] != side[leader][None]) * 9
    lock = apart.argmin(1)
    along = np.linspace(0, 1, STEPS + 1)[None, :, None]
    points += (points[leader][lock] - points) * gather * _ramp(0.15, 0.9, along) * (0.6 + 0.4 * rng.random((n, 1, 1)))
    if wave:
        run = np.arange(STEPS + 1)[None] * step
        phase = (rng.random(locks) * 2 * np.pi)[lock] + rng.normal(size=n) * 0.35 * (1 - curl)
        rate = turns * (1 + 0.15 * rng.normal(size=locks))[lock]
        size = (wave * (0.7 + 0.6 * rng.random(locks)))[lock][:, None] * _ramp(0.8, 2.6, run)
        angle = 2 * np.pi * rate[:, None] * run + phase[:, None]
        points[..., 0] += size * np.sin(angle)
        points[..., 1] += size * np.sin(angle * 2 + 1) * 0.12
        points[..., 2] += size * np.cos(angle) * (0.5 + curl)
    # no two locks fall quite alike, and a few hairs stray
    points[..., 0] += (rng.normal(size=locks) * 0.12)[lock][:, None] * _ramp(0.1, 0.8, along[..., 0])
    stray = np.where(rng.random(n) < 0.07, 0.045, 0.008)[:, None, None] * min(1, length / 8.5) ** 1.5
    bends = rng.normal(size=points.shape)
    bends[:, 1:-1] = (bends[:, :-2] + bends[:, 1:-1] + bends[:, 2:]) / 1.7      # bends, not corners
    drift = np.cumsum(bends * stray, 1) * along
    drift[..., 0] = side[:, None] * np.maximum(drift[..., 0] * side[:, None], -0.06)       # outwards, not across the face
    points += drift
    # and some stand off from the rest, so the outline isn't a clean cut
    points[..., 0] += (side * np.where(rng.random(n) < 0.05, rng.random(n) ** 2 * 0.4, 0))[:, None] * _ramp(0.12, 0.6, along[..., 0])

    tone = rng.normal(size=n) * 0.10 + (rng.normal(size=locks) * 0.12)[lock]
    return points, outer, tone


VERTEX = '''
#version 330
in vec3 point; in vec3 hang; in vec3 along; in vec2 strand; in float loose; in float ending;
uniform mat3 head; uniform mat3 upright; uniform vec2 eyes; uniform float unit; uniform vec2 size; uniform vec2 swing; uniform float own_hair;
uniform mat2 roll; uniform vec2 fit[17]; uniform vec2 widest[17];
out float level; out float solid;
void main() {
    // the part on the head turns with it; the part below hangs down, however the head tilts
    vec3 p = head * hang + upright * (point - hang);
    // move the outer strands in or out to the outline of the person's own hair, less and less further down
    vec2 q = transpose(roll) * p.xy;
    float row = clamp((q.y + 1.6) / .2, 0., 15.999); int i = int(row);
    vec2 moves = mix(fit[i], fit[i + 1], fract(row)), edges = mix(widest[i], widest[i + 1], fract(row));
    float move = q.x < 0. ? moves.x : moves.y, edge = q.x < 0. ? edges.x : edges.y;
    q.x += sign(q.x) * move * clamp((abs(q.x) - .95) / max(edge - .95, .05), 0., 1.) * (1. - .6 * smoothstep(1.6, 5., q.y));
    p.xy = roll * q + swing * loose;
    vec3 t = normalize(mix(head * along, upright * along, step(0.001, length(point - hang))));
    vec3 light = normalize(vec3(-.45, -.30, .84)), half_way = normalize(light + vec3(0, 0, 1));
    float across = sqrt(max(0., 1. - pow(dot(t, light), 2.))), shine = sqrt(max(0., 1. - pow(dot(t, half_way), 2.)));
    float outer = strand.x;
    level = .13 + .40 * across * (.45 + .55 * outer) + .32 * (pow(shine, 14.) * .45 + pow(shine, 70.) * .75) * (.5 + .5 * outer)
          + strand.y + .05 * sin(point.y * 1.7 + strand.y * 40.) - .16 * smoothstep(.6, 2.6, point.y) * (1. - outer) - .12 * smoothstep(-.9, -2.2, point.z);
    // the top layer is thin, tips thin out, and where there is real hair on top the strands only start below it
    solid = (1. - .55 * smoothstep(.7, 1., outer)) * (1. - ending) * mix(1., smoothstep(-.95, -.05, point.y), own_hair);
    gl_Position = vec4((eyes + p.xy * unit) / size * 2. - 1., -p.z / 20., 1);
}'''
FRAGMENT = '''
#version 330
in float level; in float solid; uniform sampler2D colours; out vec4 colour;
void main() { colour = vec4(texture(colours, vec2(clamp(level, .01, .99), .5)).rgb, solid); }'''
SOLID_VERTEX = '''
#version 330
in vec3 point; uniform mat3 head; uniform vec3 centre; uniform vec3 radii; uniform vec2 eyes; uniform float unit; uniform vec2 size;
void main() { vec3 p = head * (centre + point * radii); gl_Position = vec4((eyes + p.xy * unit) / size * 2. - 1., -p.z / 20., 1); }'''
SOLID_FRAGMENT = '#version 330\nout vec4 colour; void main() { colour = vec4(0); }'
SHRINK_VERTEX = '#version 330\nin vec2 point; out vec2 at; void main() { at = point * .5 + .5; gl_Position = vec4(point, 0, 1); }'
SHRINK_FRAGMENT = '''
#version 330
in vec2 at; uniform sampler2D picture; uniform vec2 size; uniform float soft; uniform float grain; uniform float slope; uniform vec2 middle; uniform float seed;
out vec4 colour;
float noise(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031 + seed); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z) - .5; }
void main() {
    // the softness, light and grain of the camera picture
    vec4 sum = vec4(0); float total = 0.;
    for (int y = -3; y <= 3; y++) for (int x = -3; x <= 3; x++) {
        float weight = exp(-float(x * x + y * y) / (2. * soft * soft));
        sum += texture(picture, at + vec2(x, y) / size) * weight; total += weight;
    }
    colour = sum / total;
    vec2 cell = gl_FragCoord.xy;
    float speck = noise(cell) + .5 * (noise(cell + vec2(1, 0)) + noise(cell + vec2(0, 1)) + noise(cell - vec2(1, 0)) + noise(cell - vec2(0, 1)));
    colour.rgb = clamp(colour.rgb * exp(clamp((cell.x - middle.x) / middle.y, -1.8, 1.8) * slope) + speck * 2.45 * grain * colour.a, 0., 1.);
}'''


# OpenGL: how solid a strand is decides how many of a pixel's samples it covers
ALPHA_TO_COVERAGE, ALPHA_TO_ONE = 0x809E, 0x809F


def rotation(pitch, yaw, roll):
    p, y, r = np.radians([pitch, yaw, roll])
    turn = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    nod = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    tilt = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    return tilt @ turn @ nod


def _ball(rows=24, columns=32):
    a, b = np.meshgrid(np.linspace(0, np.pi, rows + 1), np.linspace(0, 2 * np.pi, columns + 1), indexing='ij')
    points = np.stack([np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)], -1).reshape(-1, 3)
    i = (np.arange(rows)[:, None] * (columns + 1) + np.arange(columns)).ravel()
    w = columns + 1
    return points, np.stack([i, i + 1, i + w, i + 1, i + w + 1, i + w], 1)


class LongHair:
    """Draws one hairstyle. Everything here has to be called from the thread that made it (an OpenGL rule)."""

    def __init__(self, length, style, volume=0.5):
        import moderngl     # only needed for long hair, so the rest of fek8 runs without it

        self.gl = moderngl
        self.head = None            # smoothed eyes, unit and pose of the last picture
        self.missed = 0
        self.hang_at = self.hang_speed = self.last_time = None
        self.buffers = None
        self.scene = None           # smoothed softness, grain, light and own-hair cover
        self.fit = None             # smoothed: how far to move the strands to meet the own hair
        self.pictures = 0
        self.volume = volume
        shape = dict(STYLES[style])
        shape['volume'] *= 0.4 + 1.2 * volume
        points, outer, tone = grow(LENGTHS[length], **shape)

        n = len(points)
        self.sample = slice(0, 1200), slice(0, 26)
        along = _unit(np.gradient(points, axis=1))
        # from where a strand leaves the head it hangs from that point; before it, it moves with the head
        leaves = np.argmax(points[..., 1] > 0.3, axis=1)
        leaves[points[:, -1, 1] <= 0.3] = STEPS
        free = np.arange(STEPS + 1)[None] > leaves[:, None]
        hang = np.where(free[..., None], points[np.arange(n), leaves][:, None], points)
        self.some_points, self.some_hang = points[self.sample], hang[self.sample]
        loose = np.clip((points[..., 1] - hang[..., 1]) / 6, 0, 1.6) ** 1.4
        strand = np.broadcast_to(np.stack([outer, tone], -1)[:, None], (n, STEPS + 1, 2))
        tips = 1 - np.random.default_rng(4).random((n, 1)) * 0.5      # where each strand starts to thin out
        ending = 0.9 * _ramp(0, 1, (np.linspace(0, 1, STEPS + 1)[None] - tips) / np.maximum(1 - tips, 0.05))
        data = np.concatenate([points, hang, along, strand, loose[..., None], ending[..., None]], -1).astype('f4')

        start = np.arange(n)[:, None] * (STEPS + 1) + np.arange(STEPS)
        lines = np.stack([start, start + 1], -1).astype('i4')
        behind = points[:, -1, 2] < SKULL[2] - 0.1
        ball, faces = _ball()

        self.ctx = ctx = moderngl.create_context(standalone=True)
        self.program = ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.solid = ctx.program(vertex_shader=SOLID_VERTEX, fragment_shader=SOLID_FRAGMENT)
        self.shrink = ctx.program(vertex_shader=SHRINK_VERTEX, fragment_shader=SHRINK_FRAGMENT)
        vertices = ctx.buffer(data.tobytes())
        layout = [(vertices, '3f 3f 3f 2f 1f 1f', 'point', 'hang', 'along', 'strand', 'loose', 'ending')]
        self.back, self.front = (ctx.vertex_array(self.program, layout, ctx.buffer(lines[mask].tobytes())) for mask in (behind, ~behind))
        self.ball = ctx.vertex_array(self.solid, [(ctx.buffer(ball.astype('f4').tobytes()), '3f', 'point')], ctx.buffer(faces.astype('i4').tobytes()))
        self.screen = ctx.vertex_array(self.shrink, [(ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], 'f4').tobytes()), '2f', 'point')])
        self.colours = ctx.texture((256, 1), 3, alignment=1)
        self.colours.repeat_x = False

    def close(self):
        self.ctx.release()

    def draw(self, frame, camera, face, look, classes, now):
        """The frame with the hair on the head of face (None if it wasn't found in this picture).
        camera: the same picture before anything was changed in it; look: from fek8.hair;
        classes: HairMatcher.classes of the same picture; now: a clock in seconds."""
        if not self._follow(face, now):
            return frame
        eyes, unit, pose = self.head
        h, w = frame.shape[:2]
        self._study(camera, classes, eyes, unit)
        if self.scene is None:
            return frame
        self._fit(classes, (w, h), eyes, unit, pose)
        back, front = self._render(w, h, eyes, unit, pose, look)

        def full(a):
            return cv2.resize(a.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        # behind the person, and below the chin only down to the shoulders: under them there is no gap to see through
        gap = np.clip(classes[..., 0] + classes[..., 1], 0, 1)
        chin = int(np.clip((eyes[1] + 1.8 * unit) / h, 0, 1) * (len(gap) - 1))
        gap[chin:] = np.minimum.accumulate(gap[chin:], axis=0)
        behind_person = full(cv2.dilate(gap, np.ones((3, 3))))      # up to the neck, with no sliver of background left
        in_front = 1 - _hands(classes, eyes, unit, (w, h))
        # at the top of the head the strands only show on the hair that is there, so none of them starts in mid-air
        cells = len(classes)
        x, y = np.meshgrid(((np.arange(cells) + 0.5) * w / cells - eyes[0]) / unit, ((np.arange(cells) + 0.5) * h / cells - eyes[1]) / unit)
        roll = np.radians(pose[2])
        down = y * np.cos(roll) - x * np.sin(roll)
        across = np.abs(x * np.cos(roll) + y * np.sin(roll))
        there = cv2.GaussianBlur(np.clip(classes[..., 1] + classes[..., 3] * _ramp(0.9, 1.1, across), 0, 1).astype(np.float32), (0, 0), 1.0)
        started = 1 - self.scene['own_hair'] * (1 - _ramp(-0.8, -0.3, down)) * (1 - there)
        in_front = full(in_front * started)
        frame = _over(frame, back, behind_person * full(started))

        # a soft shadow of the front hair on the face and clothes, but not on the hair that is already there
        cover = cv2.resize(front[..., 3], (w // 4, h // 4), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        shadow = cv2.GaussianBlur(cover, (0, 0), max(0.5, unit * 0.16 / 4))
        shadow = cv2.warpAffine(shadow, np.float32([[1, 0, 0], [0, 1, unit * 0.05 / 4]]), (w // 4, h // 4))
        shade = 1 - 0.42 * full(shadow) * in_front * (1 - 0.8 * full(classes[..., 1]))
        frame = cv2.blendLinear(frame, np.zeros_like(frame), shade, 1 - shade)
        return _over(frame, front, in_front)

    def _study(self, camera, classes, eyes, unit):
        """What this picture is like, so the hair can be made the same."""
        self.pictures += 1
        if self.scene is not None and self.pictures % 5:       # it changes slowly, so not every picture
            return
        h, w = camera.shape[:2]
        left, right = (int(np.clip(eyes[0] + x * unit, 0, w)) for x in (-2.2, 2.2))
        top, bottom = (int(np.clip(eyes[1] + y * unit, 0, h)) for y in (-2, 2.4))
        grey = cv2.cvtColor(camera[top:bottom, left:right], cv2.COLOR_BGR2GRAY).astype(np.float32)
        if min(grey.shape, default=0) < 32:
            return
        # softness: blurring an edge that is already soft changes it little
        def edges(a):
            return cv2.magnitude(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))
        first, second = edges(cv2.GaussianBlur(grey, (0, 0), 0.7)), edges(cv2.GaussianBlur(grey, (0, 0), 1.7))
        strongest = first > np.percentile(first, 98)
        ratio = float(first[strongest].mean() / max(second[strongest].mean(), 1e-3))
        soft = np.sqrt(max(0.0, (1.7 ** 2 - 0.7 ** 2 * ratio ** 2) / max(ratio ** 2 - 1, 0.05)))
        # grain: what is left in flat places once the picture itself is taken out
        fine = np.abs(grey - cv2.GaussianBlur(grey, (0, 0), 1.2))
        grain = float(np.median(fine[first < np.percentile(first, 60)]) * 1.48)
        # light: how the brightness of the skin changes across the face
        small = cv2.cvtColor(cv2.resize(camera, classes.shape[1::-1], interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        rows, columns = np.nonzero(classes[..., 3] > 0.8)
        slope = 0.0
        if len(rows) > 200:
            across = (columns * w / classes.shape[1] - eyes[0]) / unit
            slope = float(np.clip(np.polyfit(across, np.log(small[rows, columns] + 8.0), 1)[0], -0.35, 0.35))
        # own hair on top of the head, for the strands to come out from under
        crown = classes[..., 1][int(np.clip((eyes[1] - 1.9 * unit) / h, 0, 0.99) * 256):int(np.clip((eyes[1] - 1.1 * unit) / h, 0.01, 1) * 256) + 1,
                                int(np.clip((eyes[0] - 0.7 * unit) / w, 0, 0.99) * 256):int(np.clip((eyes[0] + 0.7 * unit) / w, 0.01, 1) * 256) + 1]
        own = float(_ramp(0.35, 0.7, (crown > 0.5).mean())) if crown.size else 1.0
        new = dict(soft=float(np.clip(soft, 0, 3)), grain=min(grain, 14.0), slope=slope, own_hair=own)
        self.scene = new if self.scene is None else {k: v + (new[k] - v) * 0.5 for k, v in self.scene.items()}

    def _fit(self, classes, size, eyes, unit, pose):
        """Measure how wide the person's own hair is at each height, and how far the strands are from that."""
        cells = len(classes)
        roll = np.radians(pose[2])
        across = np.arange(-2.6, 2.61, 0.05)
        x, y = np.meshgrid(across, ROWS)
        at_x = (eyes[0] + (x * np.cos(roll) - y * np.sin(roll)) * unit) * cells / size[0] - 0.5
        at_y = (eyes[1] + (x * np.sin(roll) + y * np.cos(roll)) * unit) * cells / size[1] - 0.5
        hair, skin = (cv2.remap(classes[..., c], at_x.astype(np.float32), at_y.astype(np.float32), cv2.INTER_LINEAR) > 0.5 for c in (1, 3))

        tilt = rotation(0, 0, pose[2])
        spots = self.some_hang @ (tilt.T @ rotation(*pose)).T + (self.some_points - self.some_hang) @ (tilt.T @ rotation(0, pose[1] * 0.8, 0)).T
        spots = spots[..., :2].reshape(-1, 2)
        rows = np.round((spots[:, 1] - ROWS[0]) / 0.2).astype(int)
        move, widest = np.zeros((len(ROWS), 2)), np.full((len(ROWS), 2), 1.6)
        for s, side in enumerate((-1, 1)):
            reach = 0.0
            for i, height in enumerate(ROWS):
                here = spots[rows == i, 0] * side
                here = here[here > TEMPLE]
                if len(here) > 10:
                    widest[i, s] = np.percentile(here, 96)
                own = across[hair[i] | (skin[i] & (height < 0.5))] * side     # an ear counts too, to be covered
                if len(own) and own.max() > (0.8 if height < 0.5 else 1.1):
                    reach = max(reach, own.max())       # hair falls from its widest point, it doesn't follow the head back in
                if reach:
                    move[i, s] = np.clip(reach + 0.04 + 0.56 * self.volume ** 2 * _ramp(-0.2, 1.6, height) - widest[i, s], TEMPLE + 0.1 - widest[i, s], 0.5)
        move = cv2.blur(move, (1, 3), borderType=cv2.BORDER_REPLICATE) * self.scene['own_hair']
        new = np.stack([move, widest])
        self.fit = new if self.fit is None else self.fit + (new - self.fit) * 0.35

    def _follow(self, face, now):
        if face is None:
            self.missed += 1
            return self.head is not None and self.missed <= KEEP_WITHOUT_FACE
        points, pose = np.asarray(face.kps, float), np.asarray(face.pose, float)
        eyes = (points[0] + points[1]) / 2
        # turned sideways the eyes look closer together, but eyes to mouth stays the same
        unit = max(np.linalg.norm(points[1] - points[0]) / max(0.6, np.cos(np.radians(pose[1]))),
                   np.linalg.norm((points[3] + points[4]) / 2 - eyes) * 0.9)
        if self.head is None or self.missed > KEEP_WITHOUT_FACE:
            self.hang_at, self.hang_speed = eyes / unit, np.zeros(2)
        else:
            # small changes are mostly noise in the measurement; big ones are the head moving
            old_eyes, old_unit, old_pose = self.head
            keep = 0.5 * np.clip(1 - np.linalg.norm(eyes - old_eyes) / (unit * 0.08), 0, 1)
            eyes, unit = eyes + (old_eyes - eyes) * keep, unit + (old_unit - unit) * max(keep, 0.3)
            pose = pose + (old_pose - pose) * 0.5 * np.clip(1 - np.abs(pose - old_pose).max() / 6, 0, 1)
            # the ends follow the head like a weight on a spring
            here, before = eyes / unit, old_eyes / old_unit
            time = min(0.5, max(0.0, now - self.last_time))
            parts = max(1, int(np.ceil(time / 0.01)))
            for i in range(parts):
                target = before + (here - before) * (i + 1) / parts
                self.hang_speed += ((target - self.hang_at) * 60 - self.hang_speed * 9) * time / parts
                self.hang_at = self.hang_at + self.hang_speed * time / parts
        self.head, self.last_time, self.missed = (eyes, unit, pose), now, 0
        return True

    def _render(self, w, h, eyes, unit, pose, look):
        gl, ctx = self.gl, self.ctx
        if self.buffers is None or self.buffers[0] != (w, h):
            scale = min(2.0, max(1.0, MAX_DRAW_HEIGHT / h))
            big = (round(w * scale), round(h * scale))
            smooth = ctx.texture(big, 4)
            smooth.filter = (gl.LINEAR, gl.LINEAR)
            smooth.repeat_x = smooth.repeat_y = False
            self.buffers = ((w, h), ctx.framebuffer([ctx.renderbuffer(big, 4, samples=4)], ctx.depth_renderbuffer(big, samples=4)),
                            ctx.framebuffer([smooth]), smooth, ctx.framebuffer([ctx.renderbuffer((w, h), 4)]))
        _, drawing, resolved, smooth, small = self.buffers

        table = np.interp(np.linspace(0, 1, 256), LEVELS / 100, look['levels'])
        lab = np.stack([table] + [np.interp(np.linspace(0, 1, 256), LEVELS / 100, look['colour'][:, c]) for c in (0, 1)], -1)
        bgr = np.clip(cv2.cvtColor(lab.astype(np.float32)[None], cv2.COLOR_LAB2BGR) * 255, 0, 255).astype(np.uint8)
        self.colours.write(bgr.tobytes())

        head = rotation(*pose)
        offset = np.clip(self.hang_at - eyes / unit, -1.2, 1.2) * [1, 0.35]
        for program in (self.program, self.solid):
            program['head'].write(head.T.astype('f4').tobytes())
            program['eyes'], program['unit'], program['size'] = tuple(eyes), unit, (w, h)
        self.program['upright'].write(rotation(0, pose[1] * 0.8, 0).T.astype('f4').tobytes())
        self.program['swing'] = tuple(offset)
        self.program['own_hair'] = self.scene['own_hair']
        self.program['roll'].write(rotation(0, 0, pose[2])[:2, :2].T.astype('f4').tobytes())
        self.program['fit'].write(self.fit[0].astype('f4').tobytes())
        self.program['widest'].write(self.fit[1].astype('f4').tobytes())
        # the strands are a little soft already
        self.shrink['soft'] = max(0.3, float(np.sqrt(max(0.0, (self.scene['soft'] * 0.65) ** 2 - 0.6 ** 2))))
        self.shrink['grain'], self.shrink['slope'] = self.scene['grain'] / 255, self.scene['slope']
        self.shrink['size'], self.shrink['middle'] = (w, h), (eyes[0], unit)
        self.shrink['seed'] = self.pictures * 0.137 % 1

        layers = []
        for strands in (self.back, self.front):
            drawing.use()
            drawing.clear()
            ctx.enable(gl.DEPTH_TEST)
            # the head itself, invisible: hides the strands on its far side
            drawing.color_mask = (False,) * 4
            for centre, radii in ((SKULL, SKULL_SIZE * 0.97), (FACE, FACE_SIZE)):
                self.solid['centre'], self.solid['radii'] = tuple(centre), tuple(radii)
                self.ball.render()
            drawing.color_mask = (True,) * 4
            self.colours.use()
            ctx.enable_direct(ALPHA_TO_COVERAGE)
            ctx.enable_direct(ALPHA_TO_ONE)
            strands.render(gl.LINES)
            ctx.disable_direct(ALPHA_TO_COVERAGE)
            ctx.disable_direct(ALPHA_TO_ONE)
            ctx.copy_framebuffer(resolved, drawing)
            small.use()
            ctx.disable(gl.DEPTH_TEST)
            smooth.use()
            self.screen.render(gl.TRIANGLE_STRIP)
            layers.append(np.frombuffer(small.read(components=4), np.uint8).reshape(h, w, 4))
        return layers


def _over(frame, layer, mask):
    """Lay a drawn layer over the frame where mask lets it through. Its colours are already times its cover."""
    cover = cv2.extractChannel(layer, 3).astype(np.float32) / 255
    thick = np.minimum(cover * 1.5, 1)
    colour = cv2.merge([np.clip(cv2.extractChannel(layer, c) / np.maximum(cover, 0.02), 0, 255).astype(np.uint8) for c in range(3)])
    alpha = thick * mask
    return cv2.blendLinear(colour, frame, alpha, 1 - alpha)


def _hands(classes, eyes, unit, size):
    """Hands, and what they hold, stay in front of the hair: skin that isn't under the face."""
    cells = classes.shape[0]
    to_cell = np.array([cells / size[0], cells / size[1]])
    count, patches, stats, centres = cv2.connectedComponentsWithStats((classes[..., 2] > 0.5).astype(np.uint8))
    # neck and chest sit under the face, hands come in from the side; pieces too small to be a hand are left alone
    beside = np.abs(centres[:, 0] / to_cell[0] - eyes[0]) > unit * 0.9
    hands = [i for i in range(1, count) if beside[i] and stats[i, cv2.CC_STAT_AREA] > 60]
    mask = np.isin(patches, hands)
    if not hands:
        return np.zeros(mask.shape, np.float32)
    count, things = cv2.connectedComponents((classes[..., 5] > 0.4).astype(np.uint8))
    touching = np.unique(things[cv2.dilate(mask.astype(np.uint8), np.ones((5, 5))) > 0])
    mask |= np.isin(things, touching[touching > 0])
    return cv2.GaussianBlur(cv2.dilate(mask.astype(np.uint8), np.ones((3, 3))).astype(np.float32), (3, 3), 0)
