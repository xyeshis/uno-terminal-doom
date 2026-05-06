import math
import os
import queue
import shutil
import sys
import threading
import time

try:
    import msvcrt  # Windows keyboard fallback
except ImportError:
    msvcrt = None

try:
    import serial
except ImportError:
    serial = None


MAP_TEXT = [
    "################",
    "#..............#",
    "#..##..........#",
    "#..##..........#",
    "#.......####...#",
    "#..............#",
    "#...####.......#",
    "#..............#",
    "#......##......#",
    "#......##......#",
    "#..............#",
    "#....#####.....#",
    "#..............#",
    "#..............#",
    "#..............#",
    "################",
]

SYNC_BYTE = 0xA5
BIT_W = 1 << 0
BIT_A = 1 << 1
BIT_S = 1 << 2
BIT_D = 1 << 3
BIT_Q = 1 << 4
BIT_E = 1 << 5
BIT_F = 1 << 6
BIT_X = 1 << 7


def enable_ansi_on_windows():
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


class SerialInput(threading.Thread):
    def __init__(self, port: str, baudrate: int, input_queue: queue.Queue):
        super().__init__(daemon=True)
        self.port = port
        self.baudrate = baudrate
        self.input_queue = input_queue
        self._alive = True
        self._serial = None
        self._waiting_mask = False

    def run(self):
        if serial is None:
            return
        try:
            self._serial = serial.Serial(self.port, self.baudrate, timeout=0.05)
            time.sleep(1.0)
        except Exception:
            return
        while self._alive:
            try:
                data = self._serial.read(64)
            except Exception:
                break
            if not data:
                continue
            for byte in data:
                if self._waiting_mask:
                    self.input_queue.put(("mask", byte))
                    self._waiting_mask = False
                    continue
                if byte == SYNC_BYTE:
                    self._waiting_mask = True
                    continue
                ch = chr(byte).lower()
                if ch in ("w", "a", "s", "d", "q", "e", "f", "x", "r"):
                    self.input_queue.put(("key", ch))
        try:
            self._serial.close()
        except Exception:
            pass

    def stop(self):
        self._alive = False


class DoomLikeTerminal:
    def __init__(self):
        self.width = 100
        self.height = 36
        self.resize_to_terminal()
        self.map_h = len(MAP_TEXT)
        self.map_w = len(MAP_TEXT[0])
        self.fov = math.pi / 3.0
        self.depth = 16.0
        # Start in guaranteed free space (not inside a wall).
        self.px = 1.5
        self.py = 1.5
        self.pa = 0.0
        self.speed_move = 3.5
        self.speed_rot = 2.2
        self.last_frame = time.perf_counter()
        self.last_resize_check = self.last_frame
        self.running = True
        self.ansi_ready = False
        self.input_queue = queue.Queue()
        self.serial_mask = 0
        self.serial_reader = None
        self.hp = 100
        self.score = 0
        self.game_over = False
        self.fire_cooldown = 0.0
        self.hurt_cooldown = 0.0
        self.weapon_flash = 0.0
        self.frame_count = 0
        self.fps = 0
        self.fps_accum = 0.0
        self.fps_timer = 0.0
        self.enemies = [
            {"x": 7.5, "y": 5.5, "hp": 3, "alive": True},
            {"x": 10.5, "y": 12.5, "hp": 3, "alive": True},
            {"x": 13.5, "y": 8.5, "hp": 3, "alive": True},
            {"x": 5.5, "y": 13.5, "hp": 3, "alive": True},
        ]
        self.ensure_valid_spawn()

    def wall(self, x, y):
        if x < 0 or y < 0 or x >= self.map_w or y >= self.map_h:
            return True
        return MAP_TEXT[int(y)][int(x)] == "#"

    def ensure_valid_spawn(self):
        if not self.wall(self.px, self.py):
            return
        for y in range(1, self.map_h - 1):
            for x in range(1, self.map_w - 1):
                if MAP_TEXT[y][x] != "#":
                    self.px = x + 0.5
                    self.py = y + 0.5
                    return

    def resize_to_terminal(self):
        size = shutil.get_terminal_size((120, 40))
        self.width = max(60, size.columns - 1)
        self.height = max(24, size.lines - 2)

    def start_serial(self, port="COM7", baud=250000):
        self.serial_reader = SerialInput(port, baud, self.input_queue)
        self.serial_reader.start()

    def read_keyboard(self):
        if msvcrt is None:
            return []
        keys = []
        while msvcrt.kbhit():
            ch = msvcrt.getwch().lower()
            if ch in ("w", "a", "s", "d", "q", "e", "f", "x", "r"):
                keys.append(ch)
        return keys

    def consume_inputs(self):
        state = {"move": 0, "strafe": 0, "rot": 0, "fire": False, "exit": False, "restart": False}
        for key in self.read_keyboard():
            if key == "w":
                state["move"] += 1
            elif key == "s":
                state["move"] -= 1
            elif key == "a":
                state["strafe"] -= 1
            elif key == "d":
                state["strafe"] += 1
            elif key == "q":
                state["rot"] -= 1
            elif key == "e":
                state["rot"] += 1
            elif key == "f":
                state["fire"] = True
            elif key == "x":
                state["exit"] = True
            elif key == "r":
                state["restart"] = True
        while True:
            try:
                kind, payload = self.input_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "mask":
                self.serial_mask = payload
            elif kind == "key":
                if payload == "w":
                    state["move"] += 1
                elif payload == "s":
                    state["move"] -= 1
                elif payload == "a":
                    state["strafe"] -= 1
                elif payload == "d":
                    state["strafe"] += 1
                elif payload == "q":
                    state["rot"] -= 1
                elif payload == "e":
                    state["rot"] += 1
                elif payload == "f":
                    state["fire"] = True
                elif payload == "x":
                    state["exit"] = True
                elif payload == "r":
                    state["restart"] = True

        if self.serial_mask & BIT_W:
            state["move"] += 1
        if self.serial_mask & BIT_S:
            state["move"] -= 1
        if self.serial_mask & BIT_A:
            state["strafe"] -= 1
        if self.serial_mask & BIT_D:
            state["strafe"] += 1
        if self.serial_mask & BIT_Q:
            state["rot"] -= 1
        if self.serial_mask & BIT_E:
            state["rot"] += 1
        if self.serial_mask & BIT_F:
            state["fire"] = True
        if self.serial_mask & BIT_X:
            state["exit"] = True

        return state

    def update(self, dt, input_state):
        if input_state["restart"] and self.game_over:
            self.reset_game()
            return
        move = input_state["move"]
        strafe = input_state["strafe"]
        rot = input_state["rot"]
        fire = input_state["fire"]
        if input_state["exit"]:
            self.running = False
        if self.game_over:
            return

        self.fire_cooldown = max(0.0, self.fire_cooldown - dt)
        self.hurt_cooldown = max(0.0, self.hurt_cooldown - dt)
        self.weapon_flash = max(0.0, self.weapon_flash - dt * 4.0)

        self.pa += rot * self.speed_rot * dt
        sin_a = math.sin(self.pa)
        cos_a = math.cos(self.pa)

        nx = self.px + (cos_a * move + math.cos(self.pa + math.pi / 2) * strafe) * self.speed_move * dt
        ny = self.py + (sin_a * move + math.sin(self.pa + math.pi / 2) * strafe) * self.speed_move * dt

        if not self.wall(nx, self.py):
            self.px = nx
        if not self.wall(self.px, ny):
            self.py = ny
        self.update_enemies(dt)
        if fire and self.fire_cooldown <= 0.0:
            self.try_shoot()
            self.fire_cooldown = 0.2
            self.weapon_flash = 1.0

    def normalize_angle(self, angle):
        while angle < -math.pi:
            angle += 2 * math.pi
        while angle > math.pi:
            angle -= 2 * math.pi
        return angle

    def update_enemies(self, dt):
        for enemy in self.enemies:
            if not enemy["alive"]:
                continue
            dx = self.px - enemy["x"]
            dy = self.py - enemy["y"]
            dist = math.hypot(dx, dy)
            if dist < 0.7 and self.hurt_cooldown <= 0.0:
                self.hp = max(0, self.hp - 6)
                self.hurt_cooldown = 0.6
                if self.hp <= 0:
                    self.game_over = True
            # Prevent enemy from overlapping the player center.
            if 0.001 < dist < 0.45:
                push = (0.45 - dist) * 0.5
                enemy["x"] -= dx / dist * push
                enemy["y"] -= dy / dist * push
            if dist < 8.5 and dist > 0.01:
                nx = enemy["x"] + dx / dist * dt * 1.0
                ny = enemy["y"] + dy / dist * dt * 1.0
                if not self.wall(nx, enemy["y"]):
                    enemy["x"] = nx
                if not self.wall(enemy["x"], ny):
                    enemy["y"] = ny

    def ray_wall_distance(self, angle, max_depth):
        eye_x = math.cos(angle)
        eye_y = math.sin(angle)
        distance = 0.0
        while distance < max_depth:
            distance += 0.05
            tx = int(self.px + eye_x * distance)
            ty = int(self.py + eye_y * distance)
            if tx < 0 or ty < 0 or tx >= self.map_w or ty >= self.map_h:
                return max_depth
            if MAP_TEXT[ty][tx] == "#":
                return distance
        return max_depth

    def try_shoot(self):
        best_idx = -1
        best_dist = 999.0
        for idx, enemy in enumerate(self.enemies):
            if not enemy["alive"]:
                continue
            dx = enemy["x"] - self.px
            dy = enemy["y"] - self.py
            dist = math.hypot(dx, dy)
            if dist > self.depth:
                continue
            ang = math.atan2(dy, dx)
            da = abs(self.normalize_angle(ang - self.pa))
            if da > 0.12:
                continue
            wall_dist = self.ray_wall_distance(ang, dist)
            if wall_dist + 0.08 < dist:
                continue
            if dist < best_dist:
                best_dist = dist
                best_idx = idx
        if best_idx >= 0:
            target = self.enemies[best_idx]
            target["hp"] -= 1
            if target["hp"] <= 0:
                target["alive"] = False
                self.score += 100

    def cast_column(self, col):
        ray_angle = (self.pa - self.fov / 2.0) + (col / self.width) * self.fov
        eye_x = math.cos(ray_angle)
        eye_y = math.sin(ray_angle)
        distance = 0.0
        hit = False
        while not hit and distance < self.depth:
            distance += 0.05
            tx = int(self.px + eye_x * distance)
            ty = int(self.py + eye_y * distance)
            if tx < 0 or ty < 0 or tx >= self.map_w or ty >= self.map_h:
                hit = True
                distance = self.depth
            elif MAP_TEXT[ty][tx] == "#":
                hit = True
        corrected = distance * math.cos(ray_angle - self.pa)
        return max(0.001, corrected)

    def render(self):
        # Avoid blank-space background; some Windows terminals use light theme.
        buf = [["."] * self.width for _ in range(self.height)]
        zbuffer = [self.depth] * self.width
        for x in range(self.width):
            dist = self.cast_column(x)
            zbuffer[x] = dist
            wall_h = int(self.height / dist)
            ceiling = max(0, self.height // 2 - wall_h // 2)
            floor = min(self.height - 1, self.height // 2 + wall_h // 2)

            if dist <= self.depth / 6:
                shade = "@"
            elif dist <= self.depth / 4:
                shade = "#"
            elif dist <= self.depth / 3:
                shade = "X"
            elif dist <= self.depth / 2:
                shade = "x"
            else:
                shade = "."

            for y in range(ceiling, floor):
                buf[y][x] = shade

            for y in range(floor, self.height):
                b = 1.0 - ((y - self.height / 2) / (self.height / 2))
                if b < 0.25:
                    fs = "_"
                elif b < 0.5:
                    fs = "-"
                elif b < 0.75:
                    fs = "~"
                elif b < 0.9:
                    fs = "."
                else:
                    fs = ","
                buf[y][x] = fs

        self.render_enemies(buf, zbuffer)
        self.render_weapon(buf)

        alive = sum(1 for e in self.enemies if e["alive"])
        info = (
            f"HP:{self.hp:3d} Score:{self.score:4d} Enemies:{alive} "
            f"FPS:{self.fps:2d} Controls:WASD QE + F fire, X exit"
        )
        for i, ch in enumerate(info[: self.width]):
            buf[0][i] = ch
        self.render_minimap(buf, 1, 1, 16, 16)
        if self.game_over:
            self.render_center_text(buf, "YOU DIED - PRESS R TO RESTART")

        lines = ["".join(row) for row in buf]
        if not self.ansi_ready:
            enable_ansi_on_windows()
            sys.stdout.write("\x1b[2J")
            self.ansi_ready = True
        sys.stdout.write("\x1b[H")
        sys.stdout.write("\n".join(lines))
        sys.stdout.flush()

    def render_enemies(self, buf, zbuffer):
        visible = []
        for enemy in self.enemies:
            if not enemy["alive"]:
                continue
            dx = enemy["x"] - self.px
            dy = enemy["y"] - self.py
            dist = math.hypot(dx, dy)
            if dist < 0.2 or dist > self.depth:
                continue
            ang = math.atan2(dy, dx)
            rel = self.normalize_angle(ang - self.pa)
            if abs(rel) > self.fov / 2 + 0.2:
                continue
            visible.append((dist, rel, enemy))
        visible.sort(reverse=True, key=lambda item: item[0])
        for dist, rel, _enemy in visible:
            size = max(1, min(self.height, int(self.height / max(0.25, dist))))
            cx = int((rel + self.fov / 2) / self.fov * self.width)
            top = max(1, self.height // 2 - size // 2)
            bot = min(self.height - 1, self.height // 2 + size // 2)
            for x in range(cx - size // 3, cx + size // 3 + 1):
                if x < 0 or x >= self.width:
                    continue
                if dist >= zbuffer[x]:
                    continue
                for y in range(top, bot):
                    if 0 <= y < self.height:
                        buf[y][x] = "&"

    def render_center_text(self, buf, text):
        y = self.height // 2
        start = max(0, (self.width - len(text)) // 2)
        if 0 <= y < self.height:
            for i, ch in enumerate(text):
                x = start + i
                if 0 <= x < self.width:
                    buf[y][x] = ch

    def render_minimap(self, buf, ox, oy, mw, mh):
        for my in range(min(mh, self.map_h)):
            by = oy + my
            if by >= self.height:
                break
            for mx in range(min(mw, self.map_w)):
                bx = ox + mx
                if bx >= self.width:
                    break
                buf[by][bx] = MAP_TEXT[my][mx]
        px = ox + int(self.px)
        py = oy + int(self.py)
        if 0 <= px < self.width and 0 <= py < self.height:
            buf[py][px] = "P"
        for enemy in self.enemies:
            if not enemy["alive"]:
                continue
            ex = ox + int(enemy["x"])
            ey = oy + int(enemy["y"])
            if 0 <= ex < self.width and 0 <= ey < self.height:
                buf[ey][ex] = "E"

    def render_weapon(self, buf):
        center = self.width // 2
        y = self.height - 2
        sprite = " /====\\ "
        if self.weapon_flash > 0.0:
            sprite = " /****\\ "
        start = center - len(sprite) // 2
        if y < 0 or y >= self.height:
            return
        for i, ch in enumerate(sprite):
            x = start + i
            if 0 <= x < self.width:
                buf[y][x] = ch

    def run(self):
        while self.running:
            now = time.perf_counter()
            dt = now - self.last_frame
            self.last_frame = now
            if now - self.last_resize_check > 0.5:
                self.resize_to_terminal()
                self.last_resize_check = now
            actions = self.consume_inputs()
            self.update(dt, actions)
            self.fps_accum += 1.0
            self.fps_timer += dt
            if self.fps_timer >= 0.5:
                self.fps = int(self.fps_accum / self.fps_timer)
                self.fps_accum = 0.0
                self.fps_timer = 0.0
            self.render()
            time.sleep(0.012)
        if self.serial_reader:
            self.serial_reader.stop()

    def reset_game(self):
        self.hp = 100
        self.score = 0
        self.game_over = False
        self.fire_cooldown = 0.0
        self.hurt_cooldown = 0.0
        self.weapon_flash = 0.0
        self.px = 1.5
        self.py = 1.5
        self.pa = 0.0
        self.enemies = [
            {"x": 7.5, "y": 5.5, "hp": 3, "alive": True},
            {"x": 10.5, "y": 12.5, "hp": 3, "alive": True},
            {"x": 13.5, "y": 8.5, "hp": 3, "alive": True},
            {"x": 5.5, "y": 13.5, "hp": 3, "alive": True},
        ]
        self.ensure_valid_spawn()


def main():
    port = "COM7"
    if len(sys.argv) > 1:
        port = sys.argv[1]
    game = DoomLikeTerminal()
    if serial is not None:
        game.start_serial(port=port, baud=250000)
    game.run()


if __name__ == "__main__":
    main()
