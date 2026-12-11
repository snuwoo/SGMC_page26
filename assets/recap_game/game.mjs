import { createEngine, FRAME } from "./engine.mjs";
import { createRenderer } from "./draw.mjs";

const byId = (id) => document.getElementById(id);
const shell = byId("game");
const canvas = byId("map");
const controls = byId("controls");
const recap = byId("recap");
const hint = byId("hint");
const interactButton = byId("interact");
const moveButtons = [...controls.querySelectorAll("[data-move]")];
const movementKeys = new Map([["ArrowLeft", -1], ["ArrowRight", 1]]);
const keys = new Set();
const pointers = new Map();
let engine, draw, level, runId, seq, collected;
let jumpQueued = false;
let shownHeight = 0;
let lastTime = 0;
let accumulated = 0;
let galleryItem = null;
let photoIndex = 0;

function send(type, fields) {
  window.parent.postMessage({ isStreamlitMessage: true, type, ...fields }, window.location.origin);
}

function emit(action = "save") {
  // 이동 프레임은 브라우저에서 처리하고, 수집·안전 지점·엔딩만 Python으로 보낸다.
  seq += 1;
  send("streamlit:setComponentValue", {
    dataType: "json",
    value: { run_id: runId, seq, action, progress: engine.snapshot() },
  });
}

function resize() {
  // 스마트폰에서는 시야를 좁히고 캐릭터가 너무 작아지지 않도록 한다.
  const width = shell.clientWidth < 480 ? 238 : 400;
  if (canvas.width !== width) canvas.width = width;
  const height = Math.ceil(shell.getBoundingClientRect().height);
  if (height !== shownHeight) {
    shownHeight = height;
    send("streamlit:setFrameHeight", { height });
  }
}
new ResizeObserver(resize).observe(shell);

function clearInput() {
  keys.clear();
  pointers.clear();
  jumpQueued = false;
  for (const button of moveButtons) delete button.dataset.active;
}

function showPhoto() {
  const frame = byId("photo-frame");
  const photos = galleryItem.photos;
  frame.textContent = "이미지 준비 중";
  byId("photo-controls").hidden = photos.length < 2;
  byId("photo-count").textContent = `${photoIndex + 1} / ${photos.length}`;
  const photo = photos[photoIndex];
  if (!photo) return;
  const image = document.createElement("img");
  image.alt = `${galleryItem.title} 이미지 ${photoIndex + 1}`;
  image.addEventListener("error", () => {
    if (frame.contains(image)) frame.textContent = "이미지를 불러올 수 없습니다.";
  });
  frame.replaceChildren(image);
  image.src = new URL(photo, import.meta.url).href;
}

function changePhoto(offset) {
  const count = galleryItem?.photos.length ?? 0;
  if (count < 2) return;
  photoIndex = (photoIndex + offset + count) % count;
  showPhoto();
}

function fillRecapList(id, memories) {
  const list = byId(id);
  list.replaceChildren();
  for (const memory of memories) {
    const entry = document.createElement("li");
    entry.textContent = `${memory.date} · ${memory.title}`;
    list.append(entry);
  }
  if (!memories.length) {
    const entry = document.createElement("li");
    entry.textContent = id === "recap-list" ? "아직 수집한 추억이 없습니다." : "모든 추억을 수집했습니다.";
    list.append(entry);
  }
}

function updatePanel({ focus = true } = {}) {
  const progress = engine.snapshot();
  collected = new Set(progress.collected);
  byId("progress").value = collected.size;
  byId("count").textContent = `${collected.size} / ${level.memories.length}`;
  controls.hidden = Boolean(progress.event || progress.finished);
  recap.hidden = !controls.hidden;
  if (recap.hidden) {
    if (focus) canvas.focus({ preventScroll: true });
    return;
  }

  clearInput();
  const item = level.memories.find(({ id }) => id === progress.event);
  byId("recap-date").textContent = item?.date ?? "";
  byId("recap-date").hidden = !item;
  byId("recap-title").textContent = progress.finished ? "2026년 추억 결산" : item.title;
  const description = byId("recap-description");
  description.textContent = progress.finished
    ? `추억 ${level.memories.length}개 중 ${collected.size}개를 모았습니다.`
    : item.description;
  description.hidden = !description.textContent;
  byId("continue").hidden = progress.finished;
  byId("guide").hidden = !progress.finished;
  byId("photo-gallery").hidden = progress.finished;
  byId("ending-lists").hidden = !progress.finished;
  if (progress.finished) {
    fillRecapList("recap-list", level.memories.filter(({ id }) => collected.has(id)));
    fillRecapList("missed-list", level.memories.filter(({ id }) => !collected.has(id)));
  } else {
    galleryItem = item;
    photoIndex = 0;
    showPhoto();
  }
  if (focus) byId(progress.finished ? "guide" : "continue").focus({ preventScroll: true });
}

function interact() {
  if (!engine?.interact()) return;
  updatePanel();
  emit();
}

window.addEventListener("message", (event) => {
  if (event.source !== window.parent || event.origin !== window.location.origin
      || event.data?.type !== "streamlit:render") return;
  const { args } = event.data;
  // 진행 보고에 따른 Streamlit 재실행은 같은 게임을 초기화하지 않는다.
  if (runId === args.run_id) return;
  runId = args.run_id;
  level = args.level;
  seq = args.progress.seq;
  engine = createEngine(level, args.progress);
  draw = createRenderer(canvas, level);
  byId("progress").max = level.memories.length;
  clearInput();
  updatePanel({ focus: false });
  resize();
});

// 누르고 있는 키는 집합에 저장하고, 키를 떼면 집합에서 뺀다.
window.addEventListener("keydown", (event) => {
  if (!engine) return;
  const { key } = event;
  if (key === "ArrowDown" || key === " ") {
    event.preventDefault();
    return;
  }
  if (!movementKeys.has(key) && key !== "ArrowUp" && key !== "Enter") return;
  // 사진 넘기기 버튼에 초점을 둔 경우에는 Enter의 기본 버튼 동작을 유지한다.
  if (key === "Enter" && ["photo-prev", "photo-next"].includes(event.target?.id)) return;
  event.preventDefault();
  if (movementKeys.has(key) && !event.repeat) keys.add(key);
  if (key === "ArrowUp" && !event.repeat) jumpQueued = true;
  if (key === "Enter" && !event.repeat) {
    if (engine.snapshot().finished) emit("guide");
    else interact();
  }
});
window.addEventListener("keyup", (event) => keys.delete(event.key));
window.addEventListener("blur", clearInput);
document.addEventListener("visibilitychange", clearInput);

for (const button of moveButtons) {
  button.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    canvas.focus({ preventScroll: true });
    button.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, Number(button.dataset.move));
    button.dataset.active = "true";
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    button.addEventListener(type, (event) => {
      pointers.delete(event.pointerId);
      if (![...pointers.values()].includes(Number(button.dataset.move))) delete button.dataset.active;
    });
  }
}
byId("jump").addEventListener("pointerdown", (event) => {
  event.preventDefault();
  jumpQueued = true;
  canvas.focus({ preventScroll: true });
});
// 키보드나 보조 기술이 발생시키는 click에도 점프가 동작한다.
byId("jump").addEventListener("click", (event) => {
  if (event.detail === 0) jumpQueued = true;
});
interactButton.addEventListener("click", interact);
byId("continue").addEventListener("click", interact);
byId("guide").addEventListener("click", () => emit("guide"));
byId("photo-prev").addEventListener("click", () => changePhoto(-1));
byId("photo-next").addEventListener("click", () => changePhoto(1));

function animate(time) {
  accumulated += Math.min((time - lastTime) / 1000, 0.05);
  lastTime = time;
  if (engine) {
    const pressed = [...keys].map((key) => movementKeys.get(key)).concat([...pointers.values()]);
    const direction = Number(pressed.includes(1)) - Number(pressed.includes(-1));
    // 화면을 그리는 주기가 달라도 이동과 점프 계산은 고정 간격으로 실행한다.
    while (accumulated >= FRAME) {
      accumulated -= FRAME;
      const reason = engine.step(direction, jumpQueued);
      jumpQueued = false;
      if (reason === "respawn") {
        clearInput();
        break;
      }
      if (reason === "finished") updatePanel();
      if (reason === "checkpoint" || reason === "finished") emit();
    }
    const season = level.seasons[engine.seasonIndex()].name;
    if (byId("season").textContent !== season) byId("season").textContent = season;
    const near = engine.nearbyMemory();
    const message = near
      ? `${near.item.name} 발견! Enter 또는 확인을 누르세요.`
      : "빛나는 아이템을 찾아 이동하세요. 끊어진 길과 높은 발판은 ↑ 또는 점프로 넘으세요.";
    if (hint.textContent !== message) hint.textContent = message;
    interactButton.dataset.near = String(Boolean(near));
    draw(engine, collected);
  }
  requestAnimationFrame(animate);
}

send("streamlit:componentReady", { apiVersion: 1 });
requestAnimationFrame(animate);
