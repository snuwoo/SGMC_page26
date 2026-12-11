import { cameraX } from "./engine.mjs";

export function createRenderer(canvas, level) {
  const ctx = canvas.getContext("2d");
  const images = new Map();
  const paths = [
    level.sprites.player, level.sprites.memory, ...level.seasons.map((stage) => stage.background),
    ...level.memories.map((memory) => memory.item.image),
  ];
  for (const path of new Set(paths.filter(Boolean))) {
    const image = new Image();
    image.src = `/app/static/recap_game/${path}`;
    images.set(path, image);
  }

  function rect(color, x, y, width, height) {
    ctx.fillStyle = color;
    ctx.fillRect(Math.round(x), Math.round(y), width, height);
  }

  function sprite(path, x, y, width, height, flip = false) {
    const image = images.get(path);
    if (!image?.complete || !image.naturalWidth) return false;
    if (flip) {
      ctx.save();
      ctx.translate(Math.round(x) + width, Math.round(y));
      ctx.scale(-1, 1);
      ctx.drawImage(image, 0, 0, width, height);
      ctx.restore();
    } else {
      ctx.drawImage(image, Math.round(x), Math.round(y), width, height);
    }
    return true;
  }

  function backdrop(path, width, height) {
    const image = images.get(path);
    if (!image?.complete || !image.naturalWidth) return false;
    // 좁은 화면에서는 가운데를 잘라 원본 비율을 유지한다.
    const scale = Math.max(width / image.naturalWidth, height / image.naturalHeight);
    const sourceWidth = width / scale;
    const sourceHeight = height / scale;
    ctx.drawImage(image,
      (image.naturalWidth - sourceWidth) / 2, (image.naturalHeight - sourceHeight) / 2,
      sourceWidth, sourceHeight, 0, 0, width, height);
    return true;
  }

  return function draw(engine, collected) {
    ctx.imageSmoothingEnabled = false;
    const { width, height } = canvas;
    const { player } = engine;
    const camera = cameraX(player.x, width, level.width);
    const season = level.seasons[engine.seasonIndex()];
    rect(season.sky, 0, 0, width, height);
    if (!backdrop(season.background, width, height)) {
      rect(season.light, width - 55, 17, 21, 21);
      // 작은 사각형을 계단처럼 쌓아 계절별 픽셀 풍경을 그린다.
      for (let x = -(Math.floor(camera / 4) % 64) - 64; x < width; x += 64) {
        rect("#ffffff80", x + 12, 34, 23, 5);
        rect("#ffffff80", x + 18, 30, 10, 4);
        rect(season.hill, x, 111, 64, height - 111);
        rect(season.hill, x + 8, 101, 48, 10);
        rect(season.hill, x + 16, 92, 32, 9);
        rect(season.hill, x + 24, 84, 16, 8);
      }
    }
    for (const [left, right, y = level.floor] of level.ground) {
      if (right < camera || left > camera + width) continue;
      rect(season.land, left - camera, y, right - left, height - y);
      rect(season.trim, left - camera, y, right - left, 3);
      const firstMark = left + 5;
      const visibleMark = firstMark + Math.max(0, Math.floor((camera - firstMark) / 16)) * 16;
      for (let x = visibleMark; x < Math.min(right - 6, camera + width); x += 16) {
        rect("#ffffff2a", x - camera, y + 10, 5, 3);
      }
    }
    for (const platform of level.platforms) {
      rect(season.land, platform.x - camera, platform.y, platform.width, platform.height);
      rect(season.trim, platform.x - camera, platform.y, platform.width, 2);
    }
    rect("#40325e", level.finish - camera, level.floor - 33, 2, 33);
    rect("#8752ad", level.finish + 2 - camera, level.floor - 33, 17, 10);
    rect("#eaad63", level.finish + 7 - camera, level.floor - 30, 6, 4);

    for (const item of level.memories) {
      if (collected.has(item.id)) continue;
      const x = item.x - camera;
      if (sprite(item.item.image || level.sprites.memory, x - 7, item.y - 7, 14, 14)) continue;
      rect("#8b4b49", x - 5, item.y - 5, 10, 10);
      rect(item.item.color, x - 4, item.y - 6, 8, 12);
      rect(item.item.color, x - 6, item.y - 3, 12, 6);
      rect("#ffefb6", x - 2, item.y - 4, 4, 6);
    }

    const x = player.x - camera;
    if (sprite(level.sprites.player, x, player.y, player.width, player.height, engine.heading < 0)) return;
    rect("#3d305d", x + 1, player.y, 14, 4);
    rect("#ffd5a4", x + 2, player.y + 4, 12, 8);
    rect("#3d305d", x + (engine.heading > 0 ? 11 : 4), player.y + 6, 2, 2);
    rect("#7150a8", x, player.y + 12, 16, 9);
    rect("#392c54", x + 1, player.y + 21, 5, 4);
    rect("#392c54", x + 10, player.y + 21, 5, 4);
  };
}
