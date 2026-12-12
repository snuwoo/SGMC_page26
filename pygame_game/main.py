import asyncio
import json
import sys
from pathlib import Path

import pygame


SOURCE_DIR = Path(__file__).resolve().parent
# 웹 패키지의 main.py 옆에 자산을 두고, 저장소에서 실행할 때는 기존 자산을 읽는다.
ASSETS = SOURCE_DIR / "assets"
if not ASSETS.is_dir():
    ASSETS = SOURCE_DIR.parent / "assets"
GAME = ASSETS / "recap"
SIZE = (400, 154)
STEP = 1 / 120


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_image(path, size=None):
    image = pygame.image.load(str(GAME / path)).convert_alpha()
    return pygame.transform.scale(image, size) if size else image


class Player(pygame.sprite.Sprite):
    def __init__(self, sprite):
        super().__init__()
        self.image = sprite
        self.rect = pygame.FRect(0, 0, 16, 25)
        self.velocity_y = 0.0
        self.grounded = True
        self.facing = 1

    def place(self, checkpoint):
        self.rect.bottomleft = checkpoint["x"], checkpoint["y"]
        self.velocity_y = 0.0
        self.grounded = True

    def move(self, direction, jump, speed, ground, platforms, world_width):
        if direction:
            self.facing = direction
        if jump and self.grounded:
            self.velocity_y = -187

        # 좌우 이동과 낙하를 따로 처리하면 벽과 바닥을 구분할 수 있다.
        self.rect.x += direction * speed * STEP
        for block in self.rect.collidelistall(ground):
            wall = ground[block]
            if direction > 0:
                self.rect.right = wall.left
            elif direction < 0:
                self.rect.left = wall.right
        self.rect.x = max(0, min(world_width - self.rect.width, self.rect.x))

        previous_bottom = self.rect.bottom
        self.velocity_y = min(330, self.velocity_y + 590 * STEP)
        self.rect.y += self.velocity_y * STEP
        self.grounded = False
        hit = self.rect.collidelist(ground)
        if hit >= 0:
            if self.velocity_y > 0:
                self.rect.bottom = ground[hit].top
                self.grounded = True
            else:
                self.rect.top = ground[hit].bottom
            self.velocity_y = 0

        # 발판은 아래에서 통과하되 위에서 떨어질 때 착지한다.
        for platform in platforms:
            if (self.velocity_y >= 0 and previous_bottom <= platform.top <= self.rect.bottom
                    and self.rect.right > platform.left and self.rect.left < platform.right):
                self.rect.bottom = platform.top
                self.velocity_y = 0
                self.grounded = True
                break


class Memory(pygame.sprite.Sprite):
    def __init__(self, placement, event):
        super().__init__()
        self.event = event
        self.image = load_image(event["item"]["image"], (14, 14))
        self.rect = self.image.get_rect(center=(placement["x"], placement["y"]))
        self.reach = self.rect.inflate(30, 6)


class Game:
    def __init__(self):
        self.level = load_json(ASSETS / "data" / "platform_level.json")
        events = {e["id"]: e for e in load_json(ASSETS / "data" / "events.json")}
        floor = self.level["floor"]
        self.ground = [pygame.Rect(left, y, right - left, floor + 40 - y)
                       for left, right, y in self.level["ground"]]
        self.platforms = [pygame.Rect(p["x"], p["y"], p["width"], p["height"])
                          for p in self.level["platforms"]]
        self.stages = self.level["seasons"]
        self.backgrounds = [load_image(s["background"], SIZE) for s in self.stages]
        self.checkpoints = self.level["checkpoints"]
        self.player = Player(load_image("game_player.png", (16, 25)))
        self.memories = pygame.sprite.Group(
            Memory(p, events[p["event_id"]]) for p in self.level["memories"]
        )
        self.all_events = [memory.event for memory in self.memories]
        self.total = len(self.memories)
        self.collected = []
        self.checkpoint = 0
        self.open_event = None
        self.photo = None
        self.photos = []
        self.photo_index = 0
        self.finished = False
        self.player.place(self.checkpoints[0])

    def nearby(self):
        center = self.player.rect.center
        return next((m for m in self.memories if m.reach.collidepoint(center)), None)

    def interact(self):
        if self.open_event:
            self.open_event = self.photo = None
        elif not self.finished and (memory := self.nearby()):
            self.open_event = memory.event
            self.collected.append(memory.event["id"])
            memory.kill()
            self.photos = memory.event["photos"]
            self.photo_index = 0
            self.change_photo(0)

    def change_photo(self, direction):
        if self.open_event and self.photos:
            self.photo_index = (self.photo_index + direction) % len(self.photos)
            entry = self.photos[self.photo_index]
            path = entry if isinstance(entry, str) else entry["path"]
            photo = load_image(path)
            factor = min(340 / photo.width, 70 / photo.height)
            self.photo = pygame.transform.scale_by(photo, factor)

    def update(self, direction, jump):
        if self.finished or self.open_event:
            return
        self.player.move(direction, jump, self.level["move_speed"], self.ground,
                         self.platforms, self.level["width"])
        if self.player.rect.top >= SIZE[1]:
            self.player.place(self.checkpoints[self.checkpoint])
        elif self.player.grounded:
            for i, point in enumerate(self.checkpoints):
                if point["x"] <= self.player.rect.x:
                    self.checkpoint = i
            self.finished = self.player.rect.x >= self.level["finish"]

    def draw(self, screen, font):
        stage = max(i for i, s in enumerate(self.stages) if s["start"] <= self.player.rect.x)
        camera = round(max(0, min(self.level["width"] - SIZE[0], self.player.rect.x - 152)))
        screen.blit(self.backgrounds[stage], (0, 0))
        for block in self.ground + self.platforms:
            visible = block.move(-camera, 0)
            pygame.draw.rect(screen, self.stages[stage]["land"], visible)
            pygame.draw.rect(screen, self.stages[stage]["trim"], (visible.x, visible.y, visible.w, 2))
        for memory in self.memories:
            screen.blit(memory.image, (memory.rect.x - camera, memory.rect.y))
        sprite = pygame.transform.flip(self.player.image, self.player.facing < 0, False)
        screen.blit(sprite, (self.player.rect.x - camera, self.player.rect.y))
        flag = self.level["finish"] - camera
        pygame.draw.line(screen, "#40325e", (flag, 99), (flag, 132), 2)
        pygame.draw.rect(screen, "#8752ad", (flag + 2, 99, 16, 10))
        pygame.draw.rect(screen, "#29223d", (0, 0, SIZE[0], 17))
        label = f"{stage + 1}/{len(self.stages)} {self.stages[stage]['name']}  ·  추억 {len(self.collected)}/{self.total}"
        screen.blit(font.render(label, True, "#fff5df"), (7, 3))
        if self.open_event:
            self.draw_memory(screen, font)
        elif self.finished:
            self.draw_ending(screen, font)

    def draw_memory(self, screen, font):
        pygame.draw.rect(screen, "#29223d", (15, 19, 370, 131))
        title = f"{self.open_event['date']} · {self.open_event['title']}"
        screen.blit(font.render(title, True, "#fff5df"), (25, 23))
        if self.photo:
            screen.blit(self.photo, self.photo.get_rect(center=(200, 72)))
        description = self.open_event["description"]
        x, y = 25, 110
        line = ""
        for character in description:
            if font.size(line + character)[0] > 345:
                screen.blit(font.render(line, True, "#fff5df"), (x, y))
                line = ""
                y += 11
            if y >= 143:
                break
            line += character
        if line and y < 143:
            screen.blit(font.render(line, True, "#fff5df"), (x, y))

    def draw_ending(self, screen, font):
        pygame.draw.rect(screen, "#29223d", (15, 19, 370, 131))
        title = f"2026년 추억 결산 · {len(self.collected)}/{self.total}"
        screen.blit(font.render(title, True, "#fff5df"), (25, 23))
        screen.blit(font.render("모은 추억", True, "#ffd69e"), (25, 38))
        screen.blit(font.render("놓친 추억", True, "#ffd69e"), (207, 38))
        found_y = missed_y = 51
        for event in self.all_events:
            label = font.render(event["title"], True, "#fff5df")
            if event["id"] in self.collected:
                screen.blit(label, (25, found_y))
                found_y += 10
            else:
                screen.blit(label, (207, missed_y))
                missed_y += 10


VIEW = (400, 190)
CONTROLS = {
    "left": pygame.Rect(6, 157, 55, 29),
    "right": pygame.Rect(66, 157, 55, 29),
    "jump": pygame.Rect(128, 157, 75, 29),
    "enter": pygame.Rect(210, 157, 90, 29),
    "restart": pygame.Rect(307, 157, 87, 29),
}


def draw_controls(view, font, game):
    labels = {"left": "<", "right": ">", "jump": "점프", "enter": "추억 확인", "restart": "다시 시작"}
    if game.open_event:
        labels["enter"] = "계속"
        if len(game.photos) > 1:
            labels["left"] = "이전 사진"
            labels["right"] = "다음 사진"
    for action, rect in CONTROLS.items():
        pygame.draw.rect(view, "#4a3768", rect)
        label = font.render(labels[action], True, "#fff5df")
        view.blit(label, label.get_rect(center=rect.center))


def action_at(point):
    for action, rect in CONTROLS.items():
        if rect.collidepoint(point):
            return action
    return None


async def main():
    pygame.init()
    display = pygame.display.set_mode((800, 380))
    pygame.display.set_caption("2026 Recap - Pygame")
    screen = pygame.Surface(SIZE)
    view = pygame.Surface(VIEW)
    font = pygame.font.Font(str(SOURCE_DIR / "Galmuri11.ttf"), 10)
    clock = pygame.time.Clock()
    game = Game()
    elapsed = 0
    jump = False
    held = {}
    running = True
    while running:
        for event in pygame.event.get():
            action = None
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_UP:
                    action = "jump"
                elif event.key == pygame.K_RETURN:
                    action = "enter"
                elif event.key == pygame.K_r:
                    action = "restart"
                elif event.key == pygame.K_LEFT:
                    action = "left"
                elif event.key == pygame.K_RIGHT:
                    action = "right"
            elif event.type == pygame.FINGERDOWN:
                action = action_at((event.x * VIEW[0], event.y * VIEW[1]))
                held[event.finger_id] = action
            elif event.type == pygame.FINGERUP:
                held.pop(event.finger_id, None)
            elif event.type == pygame.MOUSEBUTTONDOWN and not getattr(event, "touch", False):
                width, height = display.get_size()
                x, y = event.pos
                action = action_at((x * VIEW[0] / width, y * VIEW[1] / height))
                held["mouse"] = action
            elif event.type == pygame.MOUSEBUTTONUP and not getattr(event, "touch", False):
                held.pop("mouse", None)
            elif event.type == pygame.WINDOWFOCUSLOST:
                held.clear()

            if action == "jump":
                jump = True
            elif action == "enter":
                game.interact()
            elif action == "restart":
                game = Game()
            elif game.open_event and action == "left":
                game.change_photo(-1)
            elif game.open_event and action == "right":
                game.change_photo(1)

        keys = pygame.key.get_pressed()
        right = keys[pygame.K_RIGHT] or "right" in held.values()
        left = keys[pygame.K_LEFT] or "left" in held.values()
        direction = int(right) - int(left)
        elapsed += min(clock.tick(0 if sys.platform == "emscripten" else 60) / 1000, .05)
        while elapsed >= STEP:
            game.update(direction, jump)
            jump = False
            elapsed -= STEP
        game.draw(screen, font)
        view.fill("#29223d")
        view.blit(screen, (0, 0))
        draw_controls(view, font, game)
        pygame.transform.scale(view, display.get_size(), display)
        pygame.display.flip()
        # Pygbag에서 브라우저가 입력을 처리하도록 매 화면마다 제어를 넘긴다.
        await asyncio.sleep(0)
    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
