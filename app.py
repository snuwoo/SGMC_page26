import json
from mimetypes import guess_type
from base64 import b64encode
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from urllib.parse import parse_qs, urljoin, urlsplit
from uuid import UUID, uuid4

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from bs4 import BeautifulSoup
from PIL import Image
from streamlit.components.v1 import declare_component


# 파일 경로와 공통 데이터


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DATA_DIR = ASSETS / "data"
GAME_DIR = ASSETS / "recap_game"
GAME_IMAGE_DIR = ROOT / "static" / "recap_game"
CLASS_GROUP_IMAGE = ASSETS / "class_group.png"


def load_data(filename: str) -> dict | list:
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))


def load_events() -> list[dict]:
    """타임라인과 게임이 사용하는 공통 행사 데이터를 읽는다."""
    return load_data("events.json")


def asset_path(relative: str | None) -> Path | None:
    """게임 폴더 안의 실제 이미지 파일만 제공한다."""
    if not relative:
        return None
    path = (GAME_IMAGE_DIR / relative).resolve()
    if not path.is_relative_to(GAME_IMAGE_DIR) or path.suffix.lower() not in {
        ".png", ".jpg", ".jpeg", ".webp"
    }:
        return None
    return path if path.is_file() else None


@st.cache_data
def image_data_url(path: Path) -> str:
    mime = guess_type(path.name)[0]
    data = b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def game_image(relative: str | None) -> str | None:
    path = asset_path(relative)
    return image_data_url(path) if path else None


def available_photos(event: dict) -> list[str]:
    """화면에 표시할 이미지 경로만 반환하고 출처는 행사 데이터에 둔다."""
    photos = []
    for entry in event["photos"]:
        path = entry if isinstance(entry, str) else entry["path"]
        if asset_path(path):
            photos.append(path)
    return photos


def load_level() -> dict:
    level = json.loads((GAME_DIR / "level.json").read_text(encoding="utf-8"))
    events = {event["id"]: event for event in load_events()}
    memories = []
    for placement in level["memories"]:
        event = events[placement["event_id"]]
        item = event["item"]
        # 게임 배치에는 좌표만 두고, 제목·날짜·사진은 타임라인과 같은 데이터에서 가져온다.
        memories.append({
            "id": event["id"], "x": placement["x"], "y": placement["y"],
            "date": event["date"], "title": event["title"],
            "description": event["description"], "photos": [game_image(photo) for photo in available_photos(event)],
            "item": {
                **item,
                "image": game_image(item["image"]),
            },
        })
    level["memories"] = memories
    level["sprites"] = {
        slot: game_image(relative)
        for slot, relative in level["sprites"].items()
    }
    for stage in level["seasons"]:
        stage["background"] = game_image(stage["background"])
    return level


# 회고 게임의 진행 상태


GAME_VERSION = 3
canvas_game = declare_component("recap_canvas", path=str(GAME_DIR))


def start_game() -> None:
    """새 게임에 고유 ID를 부여해 이전 화면의 메시지와 분리한다."""
    st.session_state["recap_game"] = {
        "version": GAME_VERSION,
        "run_id": uuid4().hex,
        "progress": {"seq": 0, "checkpoint": 0, "collected": [], "event": None, "finished": False},
    }


def accept_game_message(game: dict, message: object, level: dict) -> bool:
    """검증된 진행 상태를 저장하고, 엔딩에서 이동을 요청한 경우 True를 반환한다."""
    if not isinstance(message, dict) or message.get("run_id") != game["run_id"]:
        return False
    seq = message.get("seq")
    progress = message.get("progress")
    action = message.get("action")
    if type(seq) is not int or seq <= game["progress"]["seq"] or not isinstance(progress, dict):
        return False
    if action not in ("save", "guide"):
        return False
    checkpoint = progress.get("checkpoint")
    collected = progress.get("collected")
    event = progress.get("event")
    finished = progress.get("finished")
    memory_ids = {item["id"] for item in level["memories"]}
    if type(checkpoint) is not int or not 0 <= checkpoint < len(level["checkpoints"]):
        return False
    if not isinstance(collected, list) or any(
        not isinstance(item, str) or item not in memory_ids for item in collected
    ):
        return False
    if type(finished) is not bool or (event is not None and (event not in collected or finished)):
        return False
    if action == "guide" and not finished:
        return False

    # rerun마다 위젯에 남아 있는 마지막 응답도 한 번만 반영한다.
    game["progress"] = {
        "seq": seq,
        "checkpoint": checkpoint,
        "collected": list(dict.fromkeys(collected)),
        "event": event,
        "finished": finished,
    }
    return action == "guide"


def show_game() -> bool:
    if st.session_state["recap_game"].get("version") != GAME_VERSION:
        start_game()
    game = st.session_state["recap_game"]
    level = load_level()
    message = canvas_game(
        level=level,
        run_id=game["run_id"],
        progress=game["progress"],
        key=f"recap_canvas_{game['run_id']}",
        default=None,
    )
    return accept_game_message(game, message, level)


# 홈과 회고 게임 화면


def render_class_group_photo() -> None:
    # ?? ???? ?? ??? ?? ?? ????? ????.
    photo = b64encode(CLASS_GROUP_IMAGE.read_bytes()).decode("ascii")
    st.html(
        f'<img src="data:image/png;base64,{photo}" width="1699" height="926" '
        'alt="????? ???? ????">'
    )


def render_home() -> None:
    with st.container(key="home_title_screen", gap=None):
        # 넓은 화면의 밤하늘에 겹치고, 좁은 화면에서는 이미지 위에 놓는다.
        with st.container(key="home_title_content", gap="xxsmall"):
            st.html(
                """
                <header class="home-title">
                  <h1><span class="home-title-year">2026</span> 대학생활 회고</h1>
                  <p>사고뭉치반과 보낸 첫 대학생활을 돌아보고, 다음 학기를 준비해요.</p>
                </header>
                """
            )
            with st.container(key="home_actions", horizontal=True, horizontal_alignment="center"):
            # 버튼을 누른 실행에서만 게임을 초기화하고 해당 화면으로 이동한다.
                if st.button("게임 시작", key="home_start", type="primary"):
                    start_game()
                    st.switch_page(PAGES["game"])
                if st.button("둘러보기", key="home_skip", help="신입생 가이드로 이동"):
                    st.switch_page(PAGES["guide"])
        if CLASS_GROUP_IMAGE.is_file():
            with st.container(key="home_title_photo"):
                render_class_group_photo()

    st.subheader("바로가기")
    st.write("게임을 건너뛰어도 아래 카드나 사이드바에서 모든 기능을 이용할 수 있어요.")

    shortcuts = (
        (
            (PAGES["class_intro"], "사고뭉치반", "우리 반 이야기와 활동 기록, 사진첩을 둘러보세요."),
            (PAGES["plans"], "2027년 계획", "새해 목표를 정리하고 진행률을 살펴보는 공간입니다."),
        ),
        (
            (PAGES["guide"], "신입생 가이드", "대학생활 정보와 입학 준비 항목을 찾아보는 공간입니다."),
            (PAGES["notices"], "인문대학 공지사항", "인문대학 공지를 검색하고 분류별로 살펴보는 공간입니다."),
        ),
    )

    # 화면이 좁으면 행마다 왼쪽 카드, 오른쪽 카드 순으로 쌓인다.
    with st.container(key="home_shortcuts"):
        for row in shortcuts:
            for column, (path, label, description) in zip(st.columns(2), row):
                with column, st.container(border=True):
                    st.page_link(path, label=label, width="stretch")
                    st.caption(description)


def render_game() -> None:
    st.title("2026 회고 게임")

    st.caption(
        "사고뭉치반의 한 해를 탐험하며 추억을 모아 보세요. "
        "게임 화면을 클릭한 뒤 ← →로 이동하고 ↑로 점프합니다. "
        "아이템 가까이에서 Enter로 확인하고 계속하세요. 스마트폰에서는 게임 아래 버튼을 사용하세요."
    )

    started = "recap_game" in st.session_state
    if started and show_game():
        st.switch_page(PAGES["guide"])

    # 플레이 중에는 Canvas를 먼저 보여 주고, 보조 동작은 아래에 모은다.
    with st.container(key="game_actions", horizontal=True, horizontal_alignment="center"):
        if started:
            st.button("다시 시작", key="game_restart", on_click=start_game)
        else:
            st.button(
                "게임 시작", key="game_start", type="primary", on_click=start_game
            )
        if st.button("건너뛰기", key="game_skip"):
            st.switch_page(PAGES["guide"])
        st.page_link(PAGES["album"], label="사진첩")
        st.page_link(PAGES["home"], label="홈")

    with st.expander("추억 수집률과 엔딩"):
        st.write(
            "수집률은 전체 추억 중 모은 비율이에요. 마지막 지점에 도착하면 "
            "모은 추억과 놓친 추억을 나누어 볼 수 있어요. 모두 모으지 않아도 엔딩을 볼 수 있습니다."
        )


# 사고뭉치반 소개와 사진첩


def activity_card(key: str, activity: dict) -> None:
    with st.container(key=f"activity_card_{key}"):
        if icon := asset_path(activity["icon"]):
            st.html(f'<img src="{image_data_url(icon)}" width="42" alt="">')
        st.page_link(
            PAGES["album"],
            label=activity["title"],
            query_params={"activity": key},
        )
        st.write(activity["description"])


def render_class_intro() -> None:
    activities = load_data("class_activities.json")

    st.title("사고뭉치반")
    if CLASS_GROUP_IMAGE.is_file():
        with st.container(key="class_group_photo"):
            render_class_group_photo()

    st.html(
        """
        <header class="class-hero">
          <p>예전 철학과 과방에는 <strong>‘사고뭉치’</strong>라는 방명록이 있었다고 해요.
          그 이름이 지금 우리 반의 이름으로 이어졌어요.</p>
          <p>사고뭉치반은 철학과 반이고, 반원의 절반 정도는 인문계열 신입생이에요.
          함께 행복한 1년을 만들어가 보아요!</p>
        </header>
        """
    )

    st.subheader("사고뭉치반은 이렇게 놀아요")
    with st.container(key="class_activities"):
        for row in (("parties", "retreats"), ("snacks", "planned")):
            for column, key in zip(st.columns(2), row):
                with column:
                    activity_card(key, activities[key])

    st.subheader("밴드 소모임")
    activity_card("band", activities["band"])

    st.html(
        """
        <div class="class-welcome">
          <h2>사고뭉치가 된 것을 축하합니다!</h2>
          <p>사고할 준비, 되었나요?</p>
        </div>
        """
    )


def render_album() -> None:
    st.title("사고뭉치반 타임라인과 사진첩")
    st.write("사고뭉치반의 2026년을 돌아보세요. 월을 고르거나 행사 이름을 검색하면 기록을 좁힐 수 있어요.")
    st.page_link(PAGES["class_intro"], label="사고뭉치반 소개")
    st.page_link(PAGES["game"], label="회고 게임 열기")

    events = load_events()
    activity = load_data("class_activities.json").get(st.query_params.get("activity"))
    if activity:
        # 활동 카드에서 넘어온 경우에도 기존 필터와 사진첩을 같은 행사들에 적용한다.
        st.subheader(f"{activity['title']} · 관련 기록")
        st.button("전체 행사 보기", on_click=st.query_params.pop, args=("activity", None))
        events = [event for event in events if event["id"] in activity["events"]]

    months = sorted({event["month"] for event in events if event["month"] is not None})
    month = st.selectbox(
        "월별 필터",
        ["all", *months, "unknown"],
        format_func=lambda value: (
            "전체 기간" if value == "all" else "월 미정" if value == "unknown" else f"{value}월"
        ),
        key="album_month",
    )
    keyword = st.text_input("행사 검색", placeholder="예: 새터, 공연", key="album_search")
    term = keyword.strip().casefold()
    # 월을 먼저 거른 뒤, 남은 행사에 제목·설명 검색 조건을 적용한다.
    if month != "all":
        selected_month = None if month == "unknown" else month
        events = [event for event in events if event["month"] == selected_month]
    matching = [event for event in events if term in f"{event['title']} {event['description']}".casefold()]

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
                    st.caption(f"게임 속 추억 아이템 · {event['item']['name']}")

    with album:
        st.caption("보고 싶은 행사를 고르세요. 이미지가 여러 장이면 아래에서 다른 이미지로 바꿀 수 있어요.")
        options = {event["id"]: event for event in matching}
        selected = st.selectbox(
            "이미지를 볼 행사", list(options),
            format_func=lambda event_id: options[event_id]["title"],
            key="album_event",
        )
        event = options[selected]
        st.subheader(event["title"])
        st.caption(event["date"])
        photos = available_photos(event)
        if not photos:
            st.html('<div class="campus-photo-placeholder">이미지 준비 중</div>')
        else:
            photo_number = st.selectbox(
                "이미지 선택", range(1, len(photos) + 1),
                format_func=lambda number: f"{number} / {len(photos)}",
                key=f"album_photo_{selected}",
            ) if len(photos) > 1 else 1
            image_path = asset_path(photos[photo_number - 1])
            try:
                if image_path is None:
                    raise FileNotFoundError
                # 깨진 이미지도 해당 사진의 안내 메시지로 처리한다.
                with Image.open(image_path) as image:
                    image.verify()
                with st.container(key="album_image"):
                    st.html(f'<img src="{image_data_url(image_path)}" alt="">')
            except (OSError, Image.DecompressionBombError):
                st.info("이 이미지를 불러올 수 없습니다.")


# 2027년 계획과 JSON 내보내기·복원


MAX_GOALS = 200
SIZE_LIMIT = 256 * 1024
YEAR_START = date(2027, 1, 1)
YEAR_END = date(2027, 12, 31)


def goal_record(title: str, category: str, due: date | None, *, done: bool = False,
                goal_id: str | None = None) -> dict:
    title, category = title.strip(), category.strip()
    if not 1 <= len(title) <= 80 or not 1 <= len(category) <= 24:
        raise ValueError("목표는 1~80자, 카테고리는 1~24자로 입력해 주세요.")
    if due is not None and not YEAR_START <= due <= YEAR_END:
        raise ValueError("기한은 2027년 날짜로 입력해 주세요.")
    return {
        "id": goal_id or uuid4().hex, "title": title, "category": category,
        "due": due.isoformat() if due else None, "done": done,
    }


def export_goals(goals: list[dict]) -> bytes:
    """세션의 목표 목록을 다운로드할 수 있는 UTF-8 JSON으로 바꾼다."""
    return json.dumps({"version": 1, "goals": goals}, ensure_ascii=False, indent=2).encode("utf-8")


def import_goals(raw: bytes) -> list[dict]:
    # 전체를 검증한 뒤 반환하므로 일부 레코드만 반영되는 일이 없다.
    if len(raw) > SIZE_LIMIT:
        raise ValueError("256KB 이하의 계획 JSON 파일을 선택해 주세요.")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("계획 JSON 형식을 읽을 수 없습니다.") from exc
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("이 앱에서 내보낸 버전 1 계획 JSON을 선택해 주세요.")
    goals = data.get("goals")
    if not isinstance(goals, list) or len(goals) > MAX_GOALS:
        raise ValueError(f"목표 목록에는 최대 {MAX_GOALS}개를 담을 수 있습니다.")
    imported = []
    seen = set()
    for index, item in enumerate(goals, 1):
        try:
            if (
                not isinstance(item, dict) or not isinstance(item.get("id"), str)
                or not isinstance(item.get("title"), str) or not isinstance(item.get("category"), str)
                or type(item.get("done")) is not bool
                or (item.get("due") is not None and not isinstance(item["due"], str))
            ):
                raise ValueError("필수 항목의 형식을 확인해 주세요.")
            goal_id = UUID(item["id"]).hex
            if goal_id in seen:
                raise ValueError("같은 목표 ID가 두 번 들어 있습니다.")
            due = date.fromisoformat(item["due"]) if item.get("due") is not None else None
            imported.append(goal_record(item["title"], item["category"], due,
                                        done=item["done"], goal_id=goal_id))
            seen.add(goal_id)
        except ValueError as exc:
            raise ValueError(f"{index}번째 목표를 불러올 수 없습니다. {exc}") from exc
    return imported


GOALS_KEY = "plans_2027_goals"


def set_done(goal_id: str, widget_key: str) -> None:
    for goal in st.session_state[GOALS_KEY]:
        if goal["id"] == goal_id:
            goal["done"] = st.session_state[widget_key]
            return


def add_goal() -> None:
    # 폼이 제출되면 위젯 값이 세션 상태에 들어온 뒤 이 함수가 실행된다.
    goals = st.session_state[GOALS_KEY]
    try:
        if len(goals) >= MAX_GOALS:
            raise ValueError(f"목표는 최대 {MAX_GOALS}개까지 추가할 수 있습니다.")
        goals.append(goal_record(
            st.session_state["goal_new_title"],
            st.session_state["goal_new_category"],
            st.session_state["goal_new_due"],
        ))
    except ValueError as exc:
        st.session_state["plans_message"] = (False, str(exc))
    else:
        st.session_state["plans_message"] = (True, "목표를 추가했습니다.")
        st.session_state["goal_new_title"] = ""
        st.session_state["goal_new_due"] = None


def show_progress(label: str, goals: list[dict]) -> None:
    completed = sum(goal["done"] for goal in goals)
    st.progress(completed / len(goals) if goals else 0.0, text=f"{label} · {completed}/{len(goals)} 달성")


def render_plans() -> None:
    st.title("2027년 계획")
    st.write("2027년에 해 보고 싶은 일을 목표로 적고, 기한을 정해 하나씩 달성해 보세요.")
    st.caption("탭을 닫거나 세션이 끝나면 목표가 사라질 수 있어요. 보관하려면 계획 JSON을 내려받으세요.")
    goals = st.session_state.setdefault(GOALS_KEY, [])

    if message := st.session_state.pop("plans_message", None):
        (st.success if message[0] else st.error)(message[1])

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

    options = {goal["id"]: goal for goal in goals}
    selected = st.selectbox("수정하거나 삭제할 목표", list(options),
                            format_func=lambda goal_id: options[goal_id]["title"], key="goal_edit_target")
    goal = options[selected]
    with st.form(f"goal_edit_{selected}"):
        title = st.text_input("목표 이름", value=goal["title"], max_chars=80)
        category = st.text_input("목표 카테고리", value=goal["category"], max_chars=24)
        due = st.date_input("목표 기한", value=date.fromisoformat(goal["due"]) if goal["due"] else None,
                            min_value=YEAR_START, max_value=YEAR_END)
        save = st.form_submit_button("변경 저장", width="stretch")
        delete = st.form_submit_button("선택한 목표 삭제", width="stretch")
    if save:
        try:
            updated = goal_record(title, category, due, done=goal["done"], goal_id=selected)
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


def save_check(item_id: str, widget_key: str) -> None:
    # 위젯과 별도로 체크 결과를 저장해 페이지를 옮긴 후에도 복원한다.
    st.session_state[CHECKLIST_KEY][item_id] = st.session_state[widget_key]


def render_guide() -> None:
    guide = load_data("freshman_guide.json")

    st.title("신입생 가이드")
    st.write("수강신청부터 학교생활까지, 새내기 때 궁금했던 일을 모았어요. 카테고리를 고르거나 키워드로 찾아보세요.")

    categories = {entry["id"]: entry for entry in guide["categories"]}
    category = st.selectbox(
        "가이드 카테고리", ["all", *categories],
        format_func=lambda value: "전체" if value == "all" else categories[value]["name"],
        key="guide_category",
    )
    keyword = st.text_input("가이드 검색", placeholder="예: 시간표, 건물, 장학금", key="guide_search")
    term = keyword.strip().casefold()
    matching = [
        (group["name"], entry)
        for group in categories.values() if category == "all" or category == group["id"]
        for entry in group["entries"]
        if term in " ".join([group["name"], entry["title"], entry["body"], *entry["keywords"]]).casefold()
    ]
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
    checked = sum(bool(progress.get(item["id"])) for item in items)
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
CACHE_TTL = 15 * 60
REFRESH_COOLDOWN = 60
KST = timezone(timedelta(hours=9))


@dataclass(frozen=True)
class Notice:
    category: str | None
    title: str
    published: date | None
    views: int | None
    url: str


@dataclass(frozen=True)
class Snapshot:
    notices: tuple[Notice, ...]
    collected_at: datetime | None
    pages: int
    skipped_rows: int = 0
    error: str | None = None


def parse_notices(html: bytes) -> tuple[list[Notice], int]:
    """원본 목록 표에서 제목 링크와 데스크톱용 메타데이터 열을 읽는다."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.table-rows")
    if table is None:
        raise ValueError("원본 페이지에서 공지 목록 표를 찾지 못했습니다.")
    headers = [cell.get_text(strip=True) for cell in table.select("thead th")]
    if headers != ["No.", "분류", "제목", "날짜", "조회수"]:
        raise ValueError("원본 공지 표의 열 구조가 변경되었습니다.")

    notices = []
    skipped = 0
    for row in table.select("tbody tr"):
        cells = row.find_all("td", recursive=False)
        link = row.select_one("td.title a[href]")
        if len(cells) != 5 or link is None or not link.get_text(strip=True):
            skipped += 1
            continue
        target = urlsplit(urljoin(NOTICE_URL, link["href"]))
        query = parse_qs(target.query)
        post_id = query.get("bbsidx", [""])[0]
        if (
            target.scheme != "https"
            or target.netloc != "humanities.snu.ac.kr"
            or target.path != "/community/notice"
            or query.get("md") != ["v"]
            or not post_id.isascii()
            or not post_id.isdecimal()
        ):
            skipped += 1
            continue
        try:
            published = date.fromisoformat(cells[3].get_text(strip=True))
        except ValueError:
            published = None
        count = cells[4].get_text(strip=True).replace(",", "")
        notices.append(
            Notice(
                category=cells[1].get_text(strip=True) or None,
                title=link.get_text(" ", strip=True),
                published=published,
                views=int(count) if count.isascii() and count.isdecimal() else None,
                url=f"{NOTICE_URL}?md=v&bbsidx={post_id}",
            )
        )
    if not notices:
        raise ValueError("원본 공지 표에서 읽을 수 있는 게시물을 찾지 못했습니다.")
    return notices, skipped


def collect_notices() -> Snapshot:
    # Requests로 목록을 받아 페이지 사이에 쉬고, 오류가 나면 추가 요청을 중단한다.
    notices: dict[str, Notice] = {}
    pages = skipped = 0
    error = None
    with requests.Session() as session:
        for page in range(1, PAGE_COUNT + 1):
            if page > 1:
                sleep(0.75)
            try:
                response = session.get(
                    NOTICE_URL, params={"page": page}, timeout=(4, 8)
                )
                response.raise_for_status()
                rows, dropped = parse_notices(response.content)
            except requests.HTTPError as exc:
                error = f"{page}페이지가 HTTP {exc.response.status_code}로 응답했습니다."
                break
            except requests.RequestException:
                error = f"{page}페이지에 연결하지 못했습니다."
                break
            except ValueError as exc:
                error = f"{page}페이지: {exc}"
                break
            for notice in rows:
                # 상단 고정 공지가 반복되어도 게시물 번호별로 한 건만 보관한다.
                notices.setdefault(notice.url, notice)
            pages += 1
            skipped += dropped
    return Snapshot(
        tuple(notices.values()), datetime.now(KST) if pages else None, pages, skipped, error
    )


class NoticeCache:
    """같은 서버의 방문자들이 캐시와 원본 재요청 간격을 공유한다."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._snapshot: Snapshot | None = None
        self._updated_at = float("-inf")
        self._last_attempt = float("-inf")
        self._error: str | None = None

    def read(self, refresh: bool = False) -> tuple[Snapshot | None, str | None, bool]:
        with self._lock:
            now = monotonic()
            if now - self._last_attempt < REFRESH_COOLDOWN:
                return self._snapshot, self._error, refresh
            if not refresh and self._error is None and now - self._updated_at < CACHE_TTL:
                return self._snapshot, None, False
            result = collect_notices()
            self._last_attempt = monotonic()
            self._error = result.error
            # 실패 시 기존 데이터가 더 완전하면 새 결과로 덮어쓰지 않는다.
            if result.pages and (
                self._snapshot is None or result.pages >= self._snapshot.pages
            ):
                self._snapshot = result
                self._updated_at = self._last_attempt
            return self._snapshot, self._error, False


RESULTS_PER_SCREEN = 8
BOOKMARKS_KEY = "humanities_notice_bookmarks"
PAGE_KEY = "humanities_notice_result_page"


@st.cache_resource
def get_notice_cache() -> NoticeCache:
    return NoticeCache()


def toggle_bookmark(url: str) -> None:
    bookmarks = st.session_state.setdefault(BOOKMARKS_KEY, set())
    if url in bookmarks:
        bookmarks.remove(url)
    else:
        bookmarks.add(url)
    if st.session_state.get("notice_bookmarks_only"):
        reset_result_page()


def reset_result_page() -> None:
    st.session_state[PAGE_KEY] = 1


def notices_to_frame(notices: tuple[Notice, ...]) -> pd.DataFrame:
    """수집한 공지를 표로 바꾸고 날짜·조회수를 정렬할 수 있게 변환한다."""
    frame = pd.DataFrame(asdict(notice) for notice in notices)
    frame["category"] = frame["category"].fillna("분류 미표기")
    frame["published"] = pd.to_datetime(frame["published"], errors="coerce")
    # Int64는 숫자가 없는 행도 유지할 수 있는 Pandas 정수 자료형이다.
    frame["views"] = frame["views"].astype("Int64")
    return frame


def filter_notices(
    notices: pd.DataFrame, keyword: str, category: str | None,
    sort: str, saved_only: bool, bookmarks: set[str],
) -> pd.DataFrame:
    """사용자가 고른 조건으로 표의 행을 걸러서 정렬한다."""
    matches_title = notices["title"].str.contains(keyword.strip(), case=False, regex=False)
    results = notices[matches_title]
    if category is not None:
        results = results[results["category"] == category]
    if saved_only:
        results = results[results["url"].isin(bookmarks)]
    sort_fields = ["published", "views"] if sort == "최신순" else ["views", "published"]
    return results.sort_values(sort_fields, ascending=False, na_position="last")


def show_charts(results: pd.DataFrame) -> None:
    # 화면과 CSV에서 쓰는 것과 같은 검색 결과를 집계한다.
    categories = (
        results["category"].value_counts().rename_axis("분류").reset_index(name="게시물 수")
    )
    category_chart = px.bar(categories, x="게시물 수", y="분류", orientation="h")
    category_chart.update_yaxes(autorange="reversed")
    category_chart.update_layout(margin=dict(l=8, r=12, t=12, b=8))
    st.markdown("**공지 유형별 게시물 수**")
    st.plotly_chart(category_chart, key="notice_category_chart", width="stretch")

    dated = results.dropna(subset=["published"])
    st.markdown("**월별 게시물 추이**")
    if dated.empty:
        st.caption("작성일이 있는 공지가 없어 월별 추이를 표시할 수 없습니다.")
        return
    # 게시물이 없는 달도 0으로 표시해 작성 시점 사이의 간격을 보여준다.
    monthly = (
        dated.set_index("published").resample("MS").size()
        .rename("게시물 수").rename_axis("작성 월").reset_index()
    )
    monthly_chart = px.line(monthly, x="작성 월", y="게시물 수", markers=True)
    monthly_chart.update_xaxes(tickformat="%y.%m", nticks=6)
    monthly_chart.update_yaxes(rangemode="tozero")
    monthly_chart.update_layout(margin=dict(l=8, r=12, t=12, b=8))
    st.plotly_chart(monthly_chart, key="notice_monthly_chart", width="stretch")


def csv_bytes(results: pd.DataFrame) -> bytes:
    # 스프레드시트가 외부 제목이나 분류를 수식으로 해석하지 않도록 한다.
    exported = results.copy()
    for col in ("category", "title"):
        exported[col] = exported[col].map(
            lambda value: "'" + value if value[:1] in ("=", "+", "-", "@") else value
        )
    exported["published"] = exported["published"].dt.strftime("%Y-%m-%d")
    exported = exported.rename(columns={
        "category": "분류", "title": "제목", "published": "작성일",
        "views": "조회수", "url": "원문 링크",
    })
    return exported.to_csv(index=False).encode("utf-8-sig")


def render_notices() -> None:
    st.title("인문대학 공지사항")
    st.write(f"서울대학교 인문대학 공지 게시판의 첫 {PAGE_COUNT}페이지를 읽어 분류, 제목, 작성일, 조회수를 모아요.")
    st.link_button("서울대학교 인문대학 공지 원본", NOTICE_URL)

    refresh = st.button("새로고침", key="notice_refresh")
    st.caption("새로고침을 누르면 게시판을 다시 읽습니다. 수집 시각은 지금 보고 있는 목록을 가져온 때입니다.")
    with st.spinner("인문대학 공지를 불러오는 중입니다."):
        snapshot, error, throttled = get_notice_cache().read(refresh=refresh)
    if throttled:
        st.info("최근에 원본 접속을 시도했습니다. 새로고침은 마지막 시도 후 1분부터 가능합니다.")
    if error:
        st.warning(error + (" 확보된 공지를 표시합니다." if snapshot else " 잠시 후 다시 시도해 주세요."))
    if snapshot is None:
        st.stop()
    st.caption(
        f"수집 시각 {snapshot.collected_at:%Y-%m-%d %H:%M:%S} (한국시간)"
        f" · 원본 목록 {snapshot.pages}/{PAGE_COUNT}페이지 · 중복 제거 후 {len(snapshot.notices):,}건"
    )
    if snapshot.skipped_rows:
        st.caption(f"제목이나 원문 링크를 확인할 수 없는 행 {snapshot.skipped_rows}개를 제외했습니다.")

    notices = notices_to_frame(snapshot.notices)
    bookmarks = st.session_state.setdefault(BOOKMARKS_KEY, set())

    with st.container(key="notice_filters"):
        keyword = st.text_input(
            "제목 검색", placeholder="예: 장학금, 휴학, 행사", on_change=reset_result_page
        )
        category = st.selectbox(
            "원본 분류", [None, *sorted(notices["category"].unique())],
            format_func=lambda value: "전체 분류" if value is None else value,
            on_change=reset_result_page,
        )
        sort = st.selectbox("정렬", ["최신순", "조회수순"], on_change=reset_result_page)
        saved_only = st.checkbox(
            "북마크만 보기", key="notice_bookmarks_only", on_change=reset_result_page
        )
    st.caption(
        "제목이나 게시판의 원본 분류로 찾고, 최신순 또는 조회수순으로 볼 수 있어요. "
        "관심 글은 북마크로 모아 보세요. 북마크는 현재 탭의 세션에 저장됩니다."
    )

    results = filter_notices(notices, keyword, category, sort, saved_only, bookmarks)

    st.subheader(f"검색 결과 {len(results):,}건")
    if results.empty:
        st.info("조건에 맞는 공지가 없습니다. 검색어나 분류를 바꿔 보세요.")
        st.stop()

    st.download_button(
        "검색 결과 CSV 다운로드",
        data=csv_bytes(results),
        file_name="snu-humanities-notices.csv",
        mime="text/csv",
        on_click="ignore",
    )
    st.caption(
        "첨부파일과 자세한 내용은 각 공지의 ‘원문 열기’에서 확인하세요. "
        "CSV에는 검색·분류·북마크 조건에 맞는 공지가 모두 담깁니다."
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
        published = notice.published.strftime("%Y-%m-%d") if pd.notna(notice.published) else "미표기"
        views = f"{notice.views:,}" if pd.notna(notice.views) else "미표기"
        with st.container(border=True, key=f"notice_card_{notice.url.rsplit('=', 1)[-1]}"):
            st.caption(f"{notice.category} · 작성일 {published} · 조회수 {views}")
            st.text(notice.title)
            st.link_button("원문 열기", notice.url, width="stretch")
            st.button(
                "북마크 해제" if notice.url in bookmarks else "북마크 추가",
                key=f"bookmark_{notice.url}",
                on_click=toggle_bookmark,
                args=(notice.url,),
                width="stretch",
            )


# 앱 시작과 사이드바 메뉴


if __name__ == "__main__":
    st.set_page_config(
        page_title="2026 대학생활 회고",
        layout="wide",
        initial_sidebar_state="auto",
    )
    # 한 파일의 화면 함수들을 메뉴에 묶어 기존 페이지 주소를 유지한다.
    PAGES = {
        "home": st.Page(render_home, title="홈", default=True),
        "game": st.Page(render_game, title="2026 회고 게임", url_path="game"),
        "class_intro": st.Page(render_class_intro, title="사고뭉치반 소개", url_path="class_intro"),
        "album": st.Page(render_album, title="타임라인과 사진첩", url_path="album"),
        "plans": st.Page(render_plans, title="2027년 계획", url_path="plans"),
        "guide": st.Page(render_guide, title="신입생 가이드", url_path="guide"),
        "notices": st.Page(render_notices, title="인문대학 공지사항", url_path="notices"),
    }
    current_page = st.navigation({
        "대학생활 회고": [PAGES[key] for key in ("home", "game", "class_intro", "album")],
        "계획과 안내": [PAGES[key] for key in ("plans", "guide", "notices")],
    })
    st.html(ASSETS / "style.css")
    current_page.run()
