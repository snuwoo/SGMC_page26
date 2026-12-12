import json
from base64 import b64encode
from io import BytesIO
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import sleep
from urllib.parse import urljoin, urlparse, parse_qs

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageOps


# 파일 경로와 공통 데이터
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DATA_DIR = ASSETS / "data"
RECAP_IMAGES = ASSETS / "recap"
CLASS_GROUP_IMAGE = ASSETS / "class_group.png"
IMAGE_BASE_URL = "https://raw.githubusercontent.com/snuwoo/SGMC_page26/c3af606770fc4fa96cdd9112876e509cc10fd09b/"


def load_data(filename):
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))
def load_events():
    """타임라인과 추억 여행이 사용하는 공통 행사 데이터를 읽는다."""
    return load_data("events.json")
def show_image(path, width="stretch"):
    if path is not None and path.is_file():
        # 브라우저가 공개 GitHub 주소에서 그림을 직접 읽는다.
        image_url = IMAGE_BASE_URL + path.relative_to(ROOT).as_posix()
        st.image(image_url, width=width)
    else:
        st.info("이미지를 준비 중입니다.")
def asset_path(relative):
    if relative:
        return RECAP_IMAGES / relative
    return None
def available_photos(event):
    """화면에 표시할 이미지 경로만 반환하고 출처는 행사 데이터에 둔다."""
    photos = []
    for entry in event["photos"]:
        if isinstance(entry, str):
            path = asset_path(entry)
        else:
            path = asset_path(entry["path"])
        if path is not None and path.is_file():
            photos.append(path)
    return photos
# 홈과 추억 여행
def set_scene(number):
    st.session_state["recap_scene"] = number
    st.session_state["recap_slider"] = number
def sync_scene_from_slider():
    st.session_state["recap_scene"] = st.session_state["recap_slider"]
def start_recap():
    set_scene(1)
    st.session_state["recap_collected"] = []
def collect_memory(event_id):
    collected = st.session_state["recap_collected"]
    if event_id not in collected:
        collected.append(event_id)
def render_home():
    st.title("2026 대학생활 회고")
    st.write("사고뭉치반과 보낸 첫 대학생활을 돌아보고, 다음 학기를 준비해요.")
    with st.container(horizontal=True):
        if st.button("추억 여행 시작", key="home_start", type="primary"):
            start_recap()
            st.switch_page(PAGES["recap"])
        if st.button("둘러보기", key="home_skip"):
            st.switch_page(PAGES["guide"])
    show_image(CLASS_GROUP_IMAGE)

    st.page_link(PAGES["platformer"], label="횡스크롤 게임 도전")

    st.subheader("바로가기")
    st.write("추억 여행을 건너뛰어도 아래 카드나 사이드바에서 모든 기능을 이용할 수 있어요.")

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.page_link(PAGES["class_intro"], label="사고뭉치반", width="stretch")
        st.caption("우리 반 이야기와 활동 기록, 사진첩을 둘러보세요.")
    with right, st.container(border=True):
        st.page_link(PAGES["plans"], label="2027년 계획", width="stretch")
        st.caption("새해 목표를 정리하고 진행률을 살펴보는 공간입니다.")

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.page_link(PAGES["guide"], label="신입생 가이드", width="stretch")
        st.caption("대학생활 정보와 입학 준비 항목을 찾아보는 공간입니다.")
    with right, st.container(border=True):
        st.page_link(PAGES["notices"], label="인문대학 공지사항", width="stretch")
        st.caption("인문대학 공지를 검색하고 분류별로 살펴보는 공간입니다.")
def render_event_photo(event, key):
    photos = available_photos(event)
    if not photos:
        st.info("이미지 준비 중")
        return
    selected = 1
    if len(photos) > 1:
        selected = st.selectbox("이미지 선택", range(1, len(photos) + 1), key=key)
    show_image(photos[selected - 1])
def render_recap():
    scenes = load_data("recap_scenes.json")
    events = {}
    for event in load_events():
        events[event["id"]] = event
    memory_ids = []
    for scene in scenes:
        memory_ids.extend(scene["events"])
    if "recap_scene" not in st.session_state:
        start_recap()
    collected = st.session_state["recap_collected"]
    number = st.session_state["recap_scene"]

    st.title("2026 추억 여행")
    st.write("화살표 버튼이나 슬라이더로 장면을 옮기고, 각 장면에서 추억을 모아 보세요.")
    st.progress(len(collected) / len(memory_ids), text=f"추억 {len(collected)} / {len(memory_ids)}")

    left, right = st.columns(2)
    left.button("← 이전 장면", disabled=number == 1, on_click=set_scene, args=(number - 1,), width="stretch")
    right.button("다음 장면 →", disabled=number == len(scenes), on_click=set_scene, args=(number + 1,), width="stretch")
    # 페이지를 떠났다가 돌아와도 마지막 장면을 복원한다.
    if "recap_slider" not in st.session_state:
        st.session_state["recap_slider"] = number
    st.slider("장면 이동", 1, len(scenes), key="recap_slider", on_change=sync_scene_from_slider)
    scene = scenes[number - 1]
    st.subheader(f"{number} / {len(scenes)} · {scene['title']}")
    show_image(asset_path(scene["background"]))

    for event_id in scene["events"]:
        event = events[event_id]
        item = event["item"]
        with st.container(border=True):
            show_image(asset_path(item["image"]), width=56)
            if event_id in collected:
                st.caption(event["date"])
                st.markdown(f"**{event['title']}**")
                if event["description"]:
                    st.write(event["description"])
                render_event_photo(event, f"recap_photo_{event_id}")
            else:
                st.button(
                    f"{item['name']} 발견하기", key=f"collect_{event_id}",
                    on_click=collect_memory, args=(event_id,),
                )
    if number == len(scenes):
        st.subheader("2026년 추억 결산")
        st.write(f"전체 {len(memory_ids)}개 중 {len(collected)}개를 모았어요. 이전 장면에서 놓친 추억도 다시 찾을 수 있어요.")
        found_titles = []
        missed_titles = []
        for event_id in memory_ids:
            title = events[event_id]["title"]
            if event_id in collected:
                found_titles.append("- " + title)
            else:
                missed_titles.append("- " + title)
        found, missed = st.columns(2)
        with found, st.container(border=True):
            st.markdown("**모은 추억**")
            if found_titles:
                st.markdown("\n".join(found_titles))
            else:
                st.write("아직 없어요.")
        with missed, st.container(border=True):
            st.markdown("**놓친 추억**")
            if missed_titles:
                st.markdown("\n".join(missed_titles))
            else:
                st.write("모두 모았어요!")

    with st.container(horizontal=True):
        st.button("다시 시작", on_click=start_recap)
        skip_label = "건너뛰기"
        if number == len(scenes):
            skip_label = "신입생 가이드로 이동"
        if st.button(skip_label, key="recap_skip"):
            st.switch_page(PAGES["guide"])
    st.page_link(PAGES["album"], label="사진첩")
    st.page_link(PAGES["platformer"], label="횡스크롤 게임 도전")


# 횡스크롤 게임

PLAYER_WIDTH = 16
PLAYER_HEIGHT = 25
GAME_FRAME = 1 / 120
GAME_WIDTH = 400
GAME_HEIGHT = 154


def respawn_player(game, level):
    point = level["checkpoints"][game["checkpoint"]]
    game["x"] = point["x"]
    game["y"] = point["y"] - PLAYER_HEIGHT
    game["vy"] = 0
    game["grounded"] = True


def new_platform_game(level):
    game = {"checkpoint": 0, "collected": [], "event": None,
            "finished": False, "direction": 1, "fell": False}
    respawn_player(game, level)
    return game


def touches_ground(game, left, right, top):
    return (game["x"] < right and game["x"] + PLAYER_WIDTH > left
            and game["y"] < GAME_HEIGHT + 18 and game["y"] + PLAYER_HEIGHT > top)


def move_player(game, level, direction, jump=False):
    if game["event"] or game["finished"]:
        return
    game["fell"] = False
    if direction:
        game["direction"] = direction
    if jump and game["grounded"]:
        game["vy"] = -187

    # 좌우 이동을 먼저 계산하고, 지형 옆면을 만나면 멈춘다.
    game["x"] += direction * level["move_speed"] * GAME_FRAME
    for left, right, top in level["ground"]:
        if direction and touches_ground(game, left, right, top):
            if direction > 0:
                game["x"] = left - PLAYER_WIDTH
            else:
                game["x"] = right
    game["x"] = max(0, min(game["x"], level["width"] - PLAYER_WIDTH))

    # 중력으로 아래쪽 속도가 늘어난다. 발판의 윗면은 떨어질 때만 막는다.
    previous_bottom = game["y"] + PLAYER_HEIGHT
    game["vy"] = min(330, game["vy"] + 590 * GAME_FRAME)
    game["y"] += game["vy"] * GAME_FRAME
    game["grounded"] = False
    for left, right, top in level["ground"]:
        if touches_ground(game, left, right, top):
            if game["vy"] > 0:
                game["y"] = top - PLAYER_HEIGHT
                game["grounded"] = True
            else:
                game["y"] = GAME_HEIGHT + 18
            game["vy"] = 0
            break
    for platform in level["platforms"]:
        if (game["vy"] >= 0 and previous_bottom <= platform["y"] <= game["y"] + PLAYER_HEIGHT
                and game["x"] < platform["x"] + platform["width"]
                and game["x"] + PLAYER_WIDTH > platform["x"]):
            game["y"] = platform["y"] - PLAYER_HEIGHT
            game["vy"] = 0
            game["grounded"] = True
            break

    if game["y"] >= GAME_HEIGHT:
        respawn_player(game, level)
        game["fell"] = True
        return
    if game["grounded"]:
        for index, point in enumerate(level["checkpoints"]):
            if game["x"] >= point["x"]:
                game["checkpoint"] = index
        if game["x"] >= level["finish"]:
            game["finished"] = True

    # 가까워진 아이템은 한 번만 모으고, 사진을 볼 동안 이동을 멈춘다.
    for memory in level["memories"]:
        event_id = memory["event_id"]
        if (event_id not in game["collected"]
                and abs(memory["x"] - (game["x"] + PLAYER_WIDTH / 2)) <= 22
                and abs(memory["y"] - (game["y"] + PLAYER_HEIGHT / 2)) <= 10):
            game["collected"].append(event_id)
            game["event"] = event_id
            break


def platform_action(game, level, direction, jump=False):
    frames = 100 if jump else 85
    for frame in range(frames):
        x_before = game["x"]
        move_player(game, level, direction, jump and frame == 0)
        if game["fell"] or game["event"] or game["finished"]:
            break
        if game["grounded"] and (jump or game["x"] == x_before):
            break


@st.cache_data
def platform_art(path, size):
    with Image.open(path) as source:
        image = source.convert("RGBA")
    if size:
        return ImageOps.fit(image, size, Image.Resampling.NEAREST)
    return image


def draw_platform_game(game, level, events):
    # 카메라는 플레이어를 따라가되, 맵의 양 끝 밖으로 나가지 않는다.
    camera = max(0, min(level["width"] - GAME_WIDTH, round(game["x"] - 120)))
    season = level["seasons"][0]
    for stage in level["seasons"]:
        if game["x"] >= stage["start"]:
            season = stage

    image = Image.new("RGBA", (GAME_WIDTH, GAME_HEIGHT), season["sky"])
    background = asset_path(season["background"])
    if background and background.is_file():
        image.alpha_composite(platform_art(background, image.size))
    drawing = ImageDraw.Draw(image)
    for left, right, top in level["ground"]:
        if right > camera and left < camera + GAME_WIDTH:
            drawing.rectangle((left - camera, top, right - camera - 1, GAME_HEIGHT), fill=season["land"])
            drawing.line((left - camera, top, right - camera - 1, top), fill=season["trim"], width=2)
    for platform in level["platforms"]:
        x = platform["x"] - camera
        y = platform["y"]
        drawing.rectangle((x, y, x + platform["width"], y + platform["height"]), fill=season["land"])
        drawing.line((x, y, x + platform["width"], y), fill=season["trim"], width=2)

    for memory in level["memories"]:
        event_id = memory["event_id"]
        x = memory["x"] - camera
        if event_id in game["collected"] or not -14 < x < GAME_WIDTH + 14:
            continue
        item = asset_path(events[event_id]["item"]["image"])
        if item and item.is_file():
            image.alpha_composite(platform_art(item, (14, 14)), (x - 7, memory["y"] - 7))

    flag = level["finish"] - camera
    if 0 <= flag < GAME_WIDTH:
        drawing.line((flag, 99, flag, 132), fill="#40325e", width=2)
        drawing.rectangle((flag + 2, 99, flag + 17, 109), fill="#8752ad")
    player = platform_art(RECAP_IMAGES / "game_player.png", (PLAYER_WIDTH, PLAYER_HEIGHT))
    if game["direction"] < 0:
        player = ImageOps.mirror(player)
    image.alpha_composite(player, (round(game["x"]) - camera, round(game["y"])))

    # 게임 화면은 매번 새로 그린 PNG이므로 브라우저에 그 결과를 직접 전달한다.
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    image_url = "data:image/png;base64," + b64encode(buffer.getvalue()).decode("ascii")
    return season["name"], image_url


def render_platformer():
    st.title("2026 횡스크롤 게임")
    st.write("버튼을 한 번 누를 때마다 캐릭터가 걷거나 점프해요. 아이템에 닿으면 사진과 이야기를 볼 수 있어요.")
    st.caption("낭떠러지와 높은 지형 앞에서는 점프하세요. 아래로 떨어지면 최근 안전 지점으로 돌아갑니다.")
    st.link_button("Pygame 웹 버전 열기", "/app/static/pygame/index.html")
    st.caption("Pygame 웹 버전은 새 탭에서 열립니다. 화면을 한 번 클릭한 뒤 방향키나 터치 버튼을 사용하세요.")
    st.caption("아래에서는 Streamlit 버튼으로 같은 맵을 플레이할 수 있습니다.")
    level = load_data("platform_level.json")
    events = {}
    for event in load_events():
        events[event["id"]] = event
    if "platform_game" not in st.session_state:
        st.session_state["platform_game"] = new_platform_game(level)
    game = st.session_state["platform_game"]
    total = len(level["memories"])
    st.progress(len(game["collected"]) / total, text=f"추억 {len(game['collected'])} / {total}")
    season, image_url = draw_platform_game(game, level, events)
    st.subheader(season)
    st.image(image_url, width="stretch")
    if game["fell"]:
        st.info("안전 지점으로 돌아왔어요. 다음에는 점프로 건너보세요.")
    if game["event"]:
        event = events[game["event"]]
        st.subheader(event["title"])
        st.caption(event["date"])
        st.write(event["description"])
        render_event_photo(event, "platform_photo_" + event["id"])
        if st.button("탐험 계속", type="primary"):
            game["event"] = None
            st.rerun()
    elif game["finished"]:
        st.subheader("2026년 추억 결산")
        st.write(f"추억 {total}개 중 {len(game['collected'])}개를 모았어요.")
        found, missed = st.columns(2)
        with found, st.container(border=True):
            st.markdown("**모은 추억**")
            for event_id in game["collected"]:
                st.write(events[event_id]["title"])
        with missed, st.container(border=True):
            st.markdown("**놓친 추억**")
            for memory in level["memories"]:
                event_id = memory["event_id"]
                if event_id not in game["collected"]:
                    st.write(events[event_id]["title"])
    else:
        left, right = st.columns(2)
        left.button("← 걷기", on_click=platform_action, args=(game, level, -1), width="stretch")
        right.button("걷기 →", on_click=platform_action, args=(game, level, 1), width="stretch")
        left, middle, right = st.columns(3)
        left.button("↖ 점프", on_click=platform_action, args=(game, level, -1, True), width="stretch")
        middle.button("↑ 점프", on_click=platform_action, args=(game, level, 0, True), width="stretch")
        right.button("점프 ↗", on_click=platform_action, args=(game, level, 1, True), width="stretch")
    if st.button("다시 시작", key="platform_restart"):
        st.session_state["platform_game"] = new_platform_game(level)
        st.rerun()
    st.page_link(PAGES["recap"], label="추억 여행으로 돌아가기")
    st.page_link(PAGES["guide"], label="건너뛰고 신입생 가이드 열기")


# 사고뭉치반 소개와 사진첩


def activity_card(key, activity):
    with st.container(border=True):
        show_image(asset_path(activity["icon"]), width=42)
        st.page_link(
            PAGES["album"],
            label=activity["title"],
            query_params={"activity": key},
        )
        st.write(activity["description"])


def render_class_intro():
    activities = load_data("class_activities.json")

    st.title("사고뭉치반")
    show_image(CLASS_GROUP_IMAGE)
    with st.container(border=True, key="class_intro_card"):
        st.markdown(
            "예전 철학과 과방에는 **사고뭉치라는 방명록**이 있었다고 해요. "
            "그 이름이 지금 우리 반의 이름으로 이어졌어요."
        )
        st.write("사고뭉치반은 철학과 반이고, 반원의 절반 정도는 인문계열 신입생이에요. 함께 행복한 1년을 만들어가 보아요!")

    st.subheader("사고뭉치반은 이렇게 놀아요")
    left, right = st.columns(2)
    with left:
        activity_card("parties", activities["parties"])
    with right:
        activity_card("retreats", activities["retreats"])
    left, right = st.columns(2)
    with left:
        activity_card("snacks", activities["snacks"])
    with right:
        activity_card("planned", activities["planned"])

    st.subheader("밴드 소모임")
    activity_card("band", activities["band"])

    st.success("**사고뭉치가 된 것을 축하합니다!**\n\n사고할 준비, 되었나요?")


def render_album():
    st.title("사고뭉치반 타임라인과 사진첩")
    st.write("사고뭉치반의 2026년을 돌아보세요. 월을 고르거나 행사 이름을 검색하면 기록을 좁힐 수 있어요.")
    st.page_link(PAGES["class_intro"], label="사고뭉치반 소개")
    st.page_link(PAGES["recap"], label="추억 여행 열기")

    events = load_events()
    activity = load_data("class_activities.json").get(st.query_params.get("activity"))
    if activity:
        # 활동 카드에서 넘어온 경우에도 기존 필터와 사진첩을 같은 행사들에 적용한다.
        st.subheader(f"{activity['title']} · 관련 기록")
        st.button("전체 행사 보기", on_click=st.query_params.pop, args=("activity", None))
        activity_events = []
        for event in events:
            if event["id"] in activity["events"]:
                activity_events.append(event)
        events = activity_events

    months = []
    for event in events:
        month = event["month"]
        if month is not None and month not in months:
            months.append(month)
    month_options = {"전체 기간": "all"}
    for month in sorted(months):
        month_options[f"{month}월"] = month
    month_options["월 미정"] = None
    month_label = st.selectbox("월별 필터", list(month_options), key="album_month")
    selected_month = month_options[month_label]
    keyword = st.text_input("행사 검색", placeholder="예: 새터, 공연", key="album_search")
    term = keyword.strip().casefold()

    matching = []
    for event in events:
        if selected_month != "all" and event["month"] != selected_month:
            continue
        text = event["title"] + " " + event["description"]
        if term in text.casefold():
            matching.append(event)

    if not matching:
        st.info("조건에 맞는 행사가 없습니다.")
        st.stop()

    timeline, album = st.tabs(["한 해 돌아보기", "사진첩"])
    with timeline:
        st.caption(f"행사 {len(matching)}건 · 날짜가 확정되지 않은 행사는 월이나 기간만 표시합니다.")
        for event in matching:
            with st.container(border=True, key=f"timeline_{event['id']}"):
                st.caption(event["date"])
                st.markdown(f"**{event['title']}**")
                if event["description"]:
                    st.write(event["description"])
                if "item" in event:
                    st.caption(f"추억 여행 아이템 · {event['item']['name']}")

    with album:
        st.caption("보고 싶은 행사를 고르세요. 이미지가 여러 장이면 아래에서 다른 이미지로 바꿀 수 있어요.")
        options = {}
        for event in matching:
            options[event["title"]] = event
        selected = st.selectbox("이미지를 볼 행사", list(options), key="album_event")
        event = options[selected]
        st.subheader(event["title"])
        st.caption(event["date"])
        render_event_photo(event, f"album_photo_{event['id']}")


# 2027년 계획과 JSON 내보내기·복원


MAX_GOALS = 200
SIZE_LIMIT = 256 * 1024
YEAR_START = date(2027, 1, 1)
YEAR_END = date(2027, 12, 31)


def goal_record(title, category, due, goal_id, done=False):
    title = title.strip()
    category = category.strip()
    if not 1 <= len(title) <= 80 or not 1 <= len(category) <= 24:
        raise ValueError("목표는 1~80자, 카테고리는 1~24자로 입력해 주세요.")
    if due is not None:
        if not YEAR_START <= due <= YEAR_END:
            raise ValueError("기한은 2027년 날짜로 입력해 주세요.")
        due = due.isoformat()
    return {"id": goal_id, "title": title, "category": category, "due": due, "done": done}


def export_goals(goals):
    return json.dumps(goals, ensure_ascii=False, indent=2).encode("utf-8")


def import_goals(raw):
    if len(raw) > SIZE_LIMIT:
        raise ValueError("256KB 이하의 계획 JSON 파일을 선택해 주세요.")
    try:
        goals = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError("계획 JSON 형식을 읽을 수 없습니다.")

    # 이전에 내려받은 파일은 목표 목록을 goals 안에 저장했다.
    if isinstance(goals, dict):
        goals = goals.get("goals")
    if not isinstance(goals, list) or len(goals) > MAX_GOALS:
        raise ValueError(f"목표 목록에는 최대 {MAX_GOALS}개를 담을 수 있습니다.")

    # 모든 목표를 읽은 뒤에만 화면의 기존 목록을 교체한다.
    imported = []
    for item in goals:
        if not isinstance(item, dict):
            raise ValueError("목표 항목의 형식이 올바르지 않습니다.")
        title = item.get("title")
        category = item.get("category")
        done = item.get("done")
        due = item.get("due")
        if not isinstance(title, str) or not isinstance(category, str) or not isinstance(done, bool):
            raise ValueError("목표 이름, 카테고리 또는 달성 상태를 확인해 주세요.")
        if due is not None:
            if not isinstance(due, str):
                raise ValueError("기한을 날짜 형식으로 입력해 주세요.")
            due = date.fromisoformat(due)
        imported.append(goal_record(title, category, due, len(imported) + 1, done))
    return imported


GOALS_KEY = "plans_2027_goals"


def set_done(goal_id, widget_key):
    for goal in st.session_state[GOALS_KEY]:
        if goal["id"] == goal_id:
            goal["done"] = st.session_state[widget_key]
            return


def add_goal():
    # 폼이 제출되면 위젯 값이 세션 상태에 들어온 뒤 이 함수가 실행된다.
    goals = st.session_state[GOALS_KEY]
    try:
        if len(goals) >= MAX_GOALS:
            raise ValueError(f"목표는 최대 {MAX_GOALS}개까지 추가할 수 있습니다.")
        goals.append(goal_record(
            st.session_state["goal_new_title"],
            st.session_state["goal_new_category"],
            st.session_state["goal_new_due"],
            st.session_state.get("next_goal_id", 1),
        ))
    except ValueError as exc:
        st.session_state["plans_message"] = (False, str(exc))
    else:
        st.session_state["next_goal_id"] = goals[-1]["id"] + 1
        st.session_state["plans_message"] = (True, "목표를 추가했습니다.")
        st.session_state["goal_new_title"] = ""
        st.session_state["goal_new_due"] = None


def show_progress(label, goals):
    completed = 0
    for goal in goals:
        if goal["done"]:
            completed += 1
    progress = 0.0
    if goals:
        progress = completed / len(goals)
    st.progress(progress, text=f"{label} · {completed}/{len(goals)} 달성")


def render_plans():
    st.title("2027년 계획")
    st.write("2027년에 해 보고 싶은 일을 목표로 적고, 기한을 정해 하나씩 달성해 보세요.")
    st.caption("탭을 닫거나 세션이 끝나면 목표가 사라질 수 있어요. 보관하려면 계획 JSON을 내려받으세요.")
    goals = st.session_state.setdefault(GOALS_KEY, [])

    message = st.session_state.pop("plans_message", None)
    if message:
        success, text = message
        if success:
            st.success(text)
        else:
            st.error(text)

    with st.expander("계획 백업 및 복원"):
        st.download_button(
            "계획 JSON 다운로드", data=export_goals(goals), file_name="plans-2027.json",
            mime="application/json", on_click="ignore", width="stretch",
        )
        upload = st.file_uploader("백업 JSON 파일", type="json", max_upload_size=1, key="plans_upload")
        st.caption("내려받은 JSON을 올리고 ‘이 파일로 현재 목록 교체’를 누르면 파일에 담긴 목표를 불러옵니다.")
        if st.button("이 파일로 현재 목록 교체", disabled=upload is None, key="plans_restore"):
            try:
                imported = import_goals(upload.getvalue())
            except ValueError as exc:
                st.error(str(exc))
            else:
                for goal in goals:
                    st.session_state.pop(f"goal_done_{goal['id']}", None)
                st.session_state.pop("goal_edit_target", None)
                st.session_state[GOALS_KEY] = imported
                st.session_state["next_goal_id"] = len(imported) + 1
                st.session_state["plans_message"] = (True, f"목표 {len(imported)}개를 복원했습니다.")
                st.rerun()

    st.subheader("목표 추가")
    with st.form("goal_add"):
        st.text_input("목표", max_chars=80, key="goal_new_title")
        st.text_input("카테고리", value="학업", max_chars=24, key="goal_new_category")
        st.date_input("기한", value=None, min_value=YEAR_START, max_value=YEAR_END, key="goal_new_due")
        st.form_submit_button("목표 추가", type="primary", width="stretch", on_click=add_goal)

    st.subheader("진행률")
    st.caption("전체 목표 또는 해당 카테고리의 목표 중에서 달성으로 체크한 비율이에요.")
    show_progress("전체", goals)
    categories = {}
    for goal in goals:
        categories.setdefault(goal["category"], []).append(goal)
    for category in sorted(categories):
        show_progress(category, categories[category])

    if not goals:
        st.info("첫 목표를 추가하면 목록과 카테고리별 진행률이 표시됩니다.")
        st.stop()

    st.subheader("내 목표")
    st.caption("이룬 목표는 체크하세요. 내용을 바꾸거나 지우려면 목록 아래에서 해당 목표를 고르세요.")
    for goal in goals:
        with st.container(border=True, key=f"goal_card_{goal['id']}"):
            st.caption(f"{goal['category']} · 기한 {goal['due'] or '미설정'}")
            key = f"goal_done_{goal['id']}"
            # 목표 데이터는 체크박스가 사라졌다 다시 만들어져도 세션에 남는다.
            st.checkbox(goal["title"], value=goal["done"], key=key, on_change=set_done,
                        args=(goal["id"], key))

    options = {}
    for goal in goals:
        label = f"{goal['title']} (번호 {goal['id']})"
        options[label] = goal
    selected = st.selectbox("수정하거나 삭제할 목표", list(options), key="goal_edit_target")
    goal = options[selected]
    goal_id = goal["id"]
    due = None
    if goal["due"]:
        due = date.fromisoformat(goal["due"])
    with st.form(f"goal_edit_{goal_id}"):
        title = st.text_input("목표 이름", value=goal["title"], max_chars=80)
        category = st.text_input("목표 카테고리", value=goal["category"], max_chars=24)
        due = st.date_input("목표 기한", value=due, min_value=YEAR_START, max_value=YEAR_END)
        save = st.form_submit_button("변경 저장", width="stretch")
        delete = st.form_submit_button("선택한 목표 삭제", width="stretch")
    if save:
        try:
            updated = goal_record(title, category, due, goal_id, goal["done"])
        except ValueError as exc:
            st.error(str(exc))
        else:
            goal.update(updated)
            st.session_state["plans_message"] = (True, "목표를 수정했습니다.")
            st.rerun()
    if delete:
        goals.remove(goal)
        st.session_state["plans_message"] = (True, "목표를 삭제했습니다.")
        st.rerun()
# 신입생 가이드와 준비 체크리스트
CHECKLIST_KEY = "guide_preparation"
def save_check(item_id, widget_key):
    # 위젯과 별도로 체크 결과를 저장해 페이지를 옮긴 후에도 복원한다.
    st.session_state[CHECKLIST_KEY][item_id] = st.session_state[widget_key]
def render_guide():
    guide = load_data("freshman_guide.json")

    st.title("신입생 가이드")
    st.write("수강신청부터 학교생활까지, 새내기 때 궁금했던 일을 모았어요. 카테고리를 고르거나 키워드로 찾아보세요.")

    categories = ["전체"]
    for group in guide["categories"]:
        categories.append(group["name"])
    category = st.selectbox("가이드 카테고리", categories, key="guide_category")
    keyword = st.text_input("가이드 검색", placeholder="예: 시간표, 건물, 장학금", key="guide_search")
    term = keyword.strip().casefold()
    matching = []
    for group in guide["categories"]:
        if category != "전체" and category != group["name"]:
            continue
        for entry in group["entries"]:
            text = group["name"] + " " + entry["title"] + " " + entry["body"]
            text += " " + " ".join(entry["keywords"])
            if term in text.casefold():
                matching.append((group["name"], entry))
    if not matching:
        st.info("조건에 맞는 안내가 없습니다.")
    else:
        for category_name, entry in matching:
            with st.container(border=True):
                st.caption(category_name)
                st.markdown(f"**{entry['title']}**")
                if entry["body"]:
                    st.write(entry["body"])
                if entry.get("notices_link"):
                    st.page_link(PAGES["notices"], label="서울대 인문대학 공지 검색")

    st.subheader("신입생 준비 체크리스트")
    st.caption("준비한 항목에 체크하면 남은 일을 한눈에 확인할 수 있어요.")
    progress = st.session_state.setdefault(CHECKLIST_KEY, {})
    items = guide["checklist"]
    checked = 0
    for item in items:
        if progress.get(item["id"]):
            checked += 1
    if items:
        st.progress(checked / len(items), text=f"{checked}/{len(items)} 완료")
    for item in items:
        item_id = item["id"]
        key = f"guide_check_{item_id}"
        # 페이지를 옮겨도 체크 상태는 기존 세션에서 복원한다.
        st.checkbox(item["label"], value=progress.get(item_id, False), key=key,
                    on_change=save_check, args=(item_id, key))

    st.page_link(PAGES["home"], label="홈으로")
    st.caption(guide["footer"])
# 인문대학 공지 수집, 캐시와 조회 화면
NOTICE_URL = "https://humanities.snu.ac.kr/community/notice"
PAGE_COUNT = 3
KST = timezone(timedelta(hours=9))
def parse_notices(html):
    """원본 목록 표에서 제목 링크와 데스크톱용 메타데이터 열을 읽는다."""
    # 응답 HTML을 BeautifulSoup 객체로 만들고 공지 목록 표를 찾는다.
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="table-rows")
    if table is None:
        raise ValueError("원본 페이지에서 공지 목록 표를 찾지 못했습니다.")

    notices = []
    skipped = 0
    body = table.find("tbody")
    if body is None:
        raise ValueError("공지 표에서 본문을 찾지 못했습니다.")
    # 게시판의 각 행을 하나씩 읽는다.
    for row in body.find_all("tr"):
        cells = row.find_all("td", recursive=False)
        title_cell = row.find("td", class_="title")
        if len(cells) != 5 or title_cell is None:
            skipped += 1
            continue
        link = title_cell.find("a", href=True)
        if link is None or not link.get_text(strip=True):
            skipped += 1
            continue
        target = urlparse(urljoin(NOTICE_URL, link["href"]))
        if target.scheme != "https" or target.netloc != "humanities.snu.ac.kr" or target.path != "/community/notice":
            skipped += 1
            continue
        query = parse_qs(target.query)
        post_id = query.get("bbsidx", [""])[0]
        if not post_id.isascii() or not post_id.isdecimal():
            skipped += 1
            continue
        try:
            published = date.fromisoformat(cells[3].get_text(strip=True))
        except ValueError:
            published = None
        count = cells[4].get_text(strip=True).replace(",", "")
        views = None
        if count.isascii() and count.isdecimal():
            views = int(count)
        # 공지 한 건을 딕셔너리로 만들어 목록에 추가한다.
        notices.append({
            "category": cells[1].get_text(strip=True) or None,
            "title": link.get_text(" ", strip=True),
            "published": published,
            "views": views,
            "url": f"{NOTICE_URL}?md=v&bbsidx={post_id}",
        })
    if not notices:
        raise ValueError("원본 공지 표에서 읽을 수 있는 게시물을 찾지 못했습니다.")
    return notices, skipped
@st.cache_data(ttl=900, show_spinner=False)
def collect_notices():
    # 결과를 15분 동안 기억해 검색이나 페이지 이동마다 다시 요청하지 않는다.
    notices = []
    seen_urls = []
    pages = 0
    skipped = 0
    error = None
    for page in range(1, PAGE_COUNT + 1):
        if page > 1:
            sleep(0.75)
        try:
            response = requests.get(NOTICE_URL, params={"page": page}, timeout=8)
            response.raise_for_status()
            rows, dropped = parse_notices(response.content)
        except requests.RequestException:
            error = f"{page}페이지에 연결하지 못했습니다."
            break
        except ValueError as exc:
            error = f"{page}페이지: {exc}"
            break
        for notice in rows:
            if notice["url"] not in seen_urls:
                seen_urls.append(notice["url"])
                notices.append(notice)
        pages += 1
        skipped += dropped
    collected_at = None
    if pages:
        collected_at = datetime.now(KST)
    return {
        "notices": notices, "collected_at": collected_at,
        "pages": pages, "skipped_rows": skipped, "error": error,
    }
RESULTS_PER_SCREEN = 8
PAGE_KEY = "humanities_notice_result_page"
def reset_result_page():
    st.session_state[PAGE_KEY] = 1
def notices_to_frame(notices):
    """수집한 공지를 표로 바꾸고 날짜·조회수를 정렬할 수 있게 변환한다."""
    # 공지 딕셔너리 목록을 DataFrame으로 바꿔 검색과 정렬에 사용한다.
    frame = pd.DataFrame(notices)
    frame["category"] = frame["category"].fillna("분류 미표기")
    frame["published"] = pd.to_datetime(frame["published"], errors="coerce")
    # Int64는 숫자가 없는 행도 유지할 수 있는 Pandas 정수 자료형이다.
    frame["views"] = frame["views"].astype("Int64")
    return frame
def filter_notices(notices, keyword, category, sort,):
    """사용자가 고른 조건으로 표의 행을 걸러서 정렬한다."""
    # 사용자가 입력한 검색어가 제목에 들어 있는 행을 고른다.
    matches_title = notices["title"].str.contains(keyword.strip(), case=False, regex=False)
    results = notices[matches_title]
    if category is not None:
        results = results[results["category"] == category]
    if sort == "최신순":
        sort_fields = ["published", "views"]
    else:
        sort_fields = ["views", "published"]
    return results.sort_values(sort_fields, ascending=False, na_position="last")
def show_charts(results):
    # 화면과 CSV에서 쓰는 것과 같은 검색 결과를 집계한다.
    categories = results["category"].value_counts()
    st.markdown("**공지 유형별 게시물 수**")
    st.bar_chart(categories.rename("게시물 수"), horizontal=True)

    dated = results.dropna(subset=["published"])
    st.markdown("**월별 게시물 추이**")
    if dated.empty:
        st.caption("작성일이 있는 공지가 없어 월별 추이를 표시할 수 없습니다.")
        return
    # 작성일을 기준으로 한 달씩 묶고, 각 달의 게시물 수를 센다.
    dated = dated.set_index("published")
    monthly = dated.resample("MS").size()
    monthly.index.name = "작성 월"
    st.line_chart(monthly.rename("게시물 수"))
def csv_bytes(results):
    # 스프레드시트가 외부 제목이나 분류를 수식으로 해석하지 않도록 한다.
    exported = results.copy()
    for col in ("category", "title"):
        safe_values = []
        for value in exported[col]:
            if value[:1] in ("=", "+", "-", "@"):
                value = "'" + value
            safe_values.append(value)
        exported[col] = safe_values
    exported["published"] = exported["published"].dt.strftime("%Y-%m-%d")
    exported = exported.rename(columns={
        "category": "분류", "title": "제목", "published": "작성일",
        "views": "조회수", "url": "원문 링크",
    })
    return exported.to_csv(index=False).encode("utf-8-sig")
def render_notices():
    st.title("인문대학 공지사항")
    st.write(f"서울대학교 인문대학 공지 게시판의 첫 {PAGE_COUNT}페이지를 읽어 분류, 제목, 작성일, 조회수를 모아요.")
    st.link_button("서울대학교 인문대학 공지 원본", NOTICE_URL)
    st.caption("공지 수집 결과는 15분 동안 재사용합니다. 수집 시각은 표시 중인 목록을 읽은 때입니다.")
    with st.spinner("인문대학 공지를 불러오는 중입니다."):
        result = collect_notices()
    snapshot = result
    if result["error"]:
        previous = st.session_state.get("last_notice_result")
        if previous and previous["pages"] > result["pages"]:
            snapshot = previous
        if snapshot["pages"]:
            st.warning(result["error"] + " 확보된 공지를 표시합니다.")
        else:
            st.warning(result["error"] + " 잠시 후 다시 시도해 주세요.")
    if not snapshot["pages"]:
        st.stop()
    st.session_state["last_notice_result"] = snapshot
    st.caption(
        f"수집 시각 {snapshot['collected_at']:%Y-%m-%d %H:%M:%S} (한국시간)"
        f" · 원본 목록 {snapshot['pages']}/{PAGE_COUNT}페이지 · 중복 제거 후 {len(snapshot['notices']):,}건"
    )
    if snapshot["skipped_rows"]:
        st.caption(f"제목이나 원문 링크를 확인할 수 없는 행 {snapshot['skipped_rows']}개를 제외했습니다.")
    notices = notices_to_frame(snapshot["notices"])
    with st.container(key="notice_filters"):
        keyword = st.text_input("제목 검색", placeholder="예: 장학금, 휴학, 행사", on_change=reset_result_page)
        categories = ["전체 분류"]
        categories.extend(sorted(notices["category"].unique()))
        category = st.selectbox("원본 분류", categories, on_change=reset_result_page)
        if category == "전체 분류":
            category = None
        sort = st.selectbox("정렬", ["최신순", "조회수순"], on_change=reset_result_page)
    st.caption("제목이나 게시판의 원본 분류로 찾고, 최신순 또는 조회수순으로 볼 수 있어요.")
    results = filter_notices(notices, keyword, category, sort)
    st.subheader(f"검색 결과 {len(results):,}건")
    if results.empty:
        st.info("조건에 맞는 공지가 없습니다. 검색어나 분류를 바꿔 보세요.")
        st.stop()

    st.download_button("검색 결과 CSV 다운로드", data=csv_bytes(results), file_name="snu-humanities-notices.csv", mime="text/csv", on_click="ignore",)
    st.caption(
        "첨부파일과 자세한 내용은 각 공지의 ‘원문 열기’에서 확인하세요. "
        "CSV에는 검색·분류 조건에 맞는 공지가 모두 담깁니다."
    )
    with st.expander("검색 결과 통계"):
        st.write(
            "분류별 그래프는 현재 검색 결과의 공지 수를 비교합니다. "
            "월별 그래프는 작성일이 있는 글만 집계합니다. "
            "두 그래프 모두 전체 게시판이 아닌 수집 범위의 검색 결과를 보여줍니다."
        )
        show_charts(results)
    page_count = (len(results) + RESULTS_PER_SCREEN - 1) // RESULTS_PER_SCREEN
    if st.session_state.get(PAGE_KEY, 1) > page_count:
        reset_result_page()
    page = st.selectbox("결과 페이지", range(1, page_count + 1), key=PAGE_KEY)
    start = (page - 1) * RESULTS_PER_SCREEN
    for notice in results.iloc[start:start + RESULTS_PER_SCREEN].itertuples(index=False):
        published = "미표기"
        if pd.notna(notice.published):
            published = notice.published.strftime("%Y-%m-%d")
        views = "미표기"
        if pd.notna(notice.views):
            views = f"{notice.views:,}"
        with st.container(border=True, key=f"notice_card_{notice.url.rsplit('=', 1)[-1]}"):
            st.caption(f"{notice.category} · 작성일 {published} · 조회수 {views}")
            st.text(notice.title)
            st.link_button("원문 열기", notice.url, width="stretch")
# 앱 시작과 사이드바 메뉴
if __name__ == "__main__":
    st.set_page_config(page_title="2026 대학생활 회고", layout="wide", initial_sidebar_state="auto",)
    # 한 파일의 화면 함수들을 메뉴에 묶어 기존 페이지 주소를 유지한다.
    PAGES = {
        "home": st.Page(render_home, title="홈", default=True),
        "platformer": st.Page(render_platformer, title="2026 횡스크롤 게임", url_path="platformer"),
        "recap": st.Page(render_recap, title="2026 추억 여행", url_path="game"),
        "class_intro": st.Page(render_class_intro, title="사고뭉치반 소개", url_path="class_intro"),
        "album": st.Page(render_album, title="타임라인과 사진첩", url_path="album"),
        "plans": st.Page(render_plans, title="2027년 계획", url_path="plans"),
        "guide": st.Page(render_guide, title="신입생 가이드", url_path="guide"),
        "notices": st.Page(render_notices, title="인문대학 공지사항", url_path="notices"),
    }
    current_page = st.navigation({
        "대학생활 회고": [PAGES["home"], PAGES["recap"], PAGES["platformer"], PAGES["class_intro"], PAGES["album"]],
        "계획과 안내": [PAGES["plans"], PAGES["guide"], PAGES["notices"]],
    })
    current_page.run()
