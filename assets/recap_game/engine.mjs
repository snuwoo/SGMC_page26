const PLAYER = { width: 16, height: 25 };
const GRAVITY = 590;
const JUMP_SPEED = 187;
export const FRAME = 1 / 120;

function overlaps(a, b) {
  return a.x < b.x + b.width && a.x + a.width > b.x
    && a.y < b.y + b.height && a.y + a.height > b.y;
}

export function createEngine(level, progress) {
  const solids = level.ground.map(([left, right, y = level.floor]) => ({
    x: left, y, width: right - left, height: level.floor + 40 - y,
  }));
  const collected = new Set(progress.collected);
  let checkpoint = progress.checkpoint;
  let event = progress.event;
  let finished = progress.finished;
  let heading = 1;
  const player = { ...PLAYER, x: 0, y: 0, vy: 0, grounded: true };

  function respawn() {
    const { x, y } = level.checkpoints[checkpoint];
    Object.assign(player, {
      x,
      y: y - PLAYER.height,
      vy: 0,
      grounded: true,
    });
  }
  respawn();
  if (finished) {
    player.x = level.finish;
    player.y = level.floor - PLAYER.height;
  }

  function nearbyMemory() {
    return level.memories.find((item) => !collected.has(item.id)
      && Math.abs(item.x - (player.x + PLAYER.width / 2)) <= 22
      && Math.abs(item.y - (player.y + PLAYER.height / 2)) <= 10);
  }

  function snapshot() {
    return { checkpoint, collected: [...collected], event, finished };
  }

  function interact() {
    if (finished) return false;
    if (event) {
      event = null;
      return true;
    }
    const item = nearbyMemory();
    if (!item) return false;
    collected.add(item.id);
    event = item.id;
    return true;
  }

  function seasonIndex() {
    return level.seasons.findLastIndex(({ start }) => player.x >= start);
  }

  function step(direction, jump) {
    if (event || finished) return null;
    if (direction) heading = direction;
    if (jump && player.grounded) player.vy = -JUMP_SPEED;

    // 좌우 이동과 수직 이동을 나눠 발판의 옆면, 윗면, 아랫면을 각각 판정한다.
    player.x += direction * level.move_speed * FRAME;
    for (const solid of solids) {
      if (!direction || !overlaps(player, solid)) continue;
      player.x = direction > 0 ? solid.x - PLAYER.width : solid.x + solid.width;
    }
    player.x = Math.max(0, Math.min(level.width - PLAYER.width, player.x));

    const previousBottom = player.y + PLAYER.height;
    player.vy = Math.min(330, player.vy + GRAVITY * FRAME);
    player.y += player.vy * FRAME;
    player.grounded = false;
    for (const solid of solids) {
      if (!overlaps(player, solid)) continue;
      if (player.vy > 0) {
        player.y = solid.y - PLAYER.height;
        player.grounded = true;
      } else {
        player.y = solid.y + solid.height;
      }
      player.vy = 0;
      break;
    }

    // 얇은 발판은 아래에서 통과하고, 떨어지면서 윗면을 지날 때만 착지한다.
    for (const platform of level.platforms) {
      if (player.vy >= 0 && previousBottom <= platform.y && player.y + PLAYER.height >= platform.y
          && player.x + PLAYER.width > platform.x && player.x < platform.x + platform.width) {
        player.y = platform.y - PLAYER.height;
        player.vy = 0;
        player.grounded = true;
        break;
      }
    }

    if (player.y >= 154) {
      respawn();
      return "respawn";
    }
    if (player.grounded && player.x >= level.finish) {
      finished = true;
      return "finished";
    }
    // 착지할 때 가장 최근에 지난 안전 지점을 기억한다.
    const safe = level.checkpoints.findLastIndex(({ x }) => player.x >= x);
    if (player.grounded && safe >= 0 && safe !== checkpoint) {
      checkpoint = safe;
      return "checkpoint";
    }
    return null;
  }

  return {
    player, step, interact, snapshot, nearbyMemory, seasonIndex,
    get heading() { return heading; },
  };
}

export function cameraX(playerX, viewWidth, worldWidth) {
  return Math.max(0, Math.min(worldWidth - viewWidth, Math.round(playerX - viewWidth * 0.38)));
}
