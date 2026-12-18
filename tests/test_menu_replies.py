"""Validates: REQ-API-001 (식단 뒤 버튼과 시각별 시작 버튼)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from menu_bot import web
from menu_bot.query import WEEK_MENU_PROMPT, looks_like_menu_query, parse_query, query_issue

KST = ZoneInfo("Asia/Seoul")


@pytest.fixture(autouse=True)
def no_link_buttons(monkeypatch):
    # 운영 설정에 원본·제보 주소가 있어도 버튼 순서 비교가 흔들리지 않게 한다.
    monkeypatch.delenv("KAKAO_MENU_SOURCE_URL", raising=False)
    monkeypatch.delenv("KAKAO_MENU_REPORT_URL", raising=False)


def test_link_buttons_follow_the_core_buttons(monkeypatch):
    monkeypatch.setenv("KAKAO_MENU_SOURCE_URL", "https://example.test/cafeteria")
    assert labels(web.start_replies(SATURDAY)) == ["이번 주", "원본 식단표 확인"]
    assert labels(web._menu_replies(True, "오늘 저녁", FRIDAY, LOCATIONS))[-1] == "원본 식단표 확인"
LOCATIONS = ("뷰웍스", "안양")
TUESDAY = datetime(2026, 12, 15, 10, 0, tzinfo=KST)
FRIDAY = datetime(2026, 12, 18, 10, 0, tzinfo=KST)
SATURDAY = datetime(2026, 12, 19, 10, 0, tzinfo=KST)


def labels(buttons):
    return [button["label"] for button in buttons]


def menu_buttons(query, now):
    return [b for b in web._menu_replies(True, query, now, LOCATIONS)]


@pytest.mark.parametrize(
    ("query", "now", "expected"),
    [
        ("오늘 아침", TUESDAY, ["오늘 점심", "오늘 저녁", "오늘 전체", "내일 식단", "이번 주"]),
        ("오늘 점심", TUESDAY, ["오늘 저녁", "오늘 아침", "오늘 전체", "내일 식단", "이번 주"]),
        ("오늘 저녁", TUESDAY, ["오늘 점심", "오늘 아침", "오늘 전체", "내일 식단", "이번 주"]),
        ("오늘", TUESDAY, ["오늘 점심", "오늘 저녁", "오늘 아침", "내일 식단", "이번 주"]),
        ("내일", TUESDAY, ["오늘 전체", "이번 주"]),
        ("내일 아침", TUESDAY, ["수요일 점심", "수요일 저녁", "오늘 전체", "내일 식단", "이번 주"]),
        ("금요일 점심", TUESDAY, ["금요일 저녁", "오늘 전체", "내일 식단", "이번 주"]),
        ("오늘 저녁", FRIDAY, ["오늘 점심", "오늘 아침", "오늘 전체", "이번 주"]),
        ("오늘 아침", FRIDAY, ["오늘 점심", "오늘 저녁", "오늘 전체", "이번 주"]),
        ("금요일 아침", SATURDAY, ["금요일 점심", "금요일 저녁", "이번 주"]),
    ],
)
def test_menu_buttons_offer_only_what_is_left(query, now, expected):
    assert labels(menu_buttons(query, now)) == expected


def test_remaining_meal_buttons_keep_requested_site():
    buttons = menu_buttons("오늘 안양 아침", TUESDAY)
    assert buttons[0]["messageText"] == "오늘 안양 점심"
    assert buttons[1]["messageText"] == "오늘 안양 저녁"
    assert menu_buttons("금요일 안양 아침", TUESDAY)[0]["messageText"] == "금요일 안양 점심"


def test_failed_lookup_keeps_retry_buttons():
    assert labels(web._menu_replies(False, "오늘 점심", TUESDAY, LOCATIONS))[:2] == ["다시 조회", "이번 주"]


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 12, 15, 8, 59, tzinfo=KST),
         ["오늘의 아침", "오늘의 점심", "오늘의 저녁", "오늘 전체", "내일 식단", "이번 주"]),
        (datetime(2026, 12, 15, 9, 0, tzinfo=KST),
         ["오늘의 점심", "오늘의 저녁", "오늘의 아침", "오늘 전체", "내일 식단", "이번 주"]),
        (datetime(2026, 12, 15, 13, 30, tzinfo=KST),
         ["오늘의 저녁", "오늘의 아침", "오늘의 점심", "오늘 전체", "내일 식단", "이번 주"]),
        (datetime(2026, 12, 15, 19, 30, tzinfo=KST),
         ["내일 식단", "오늘의 아침", "오늘의 점심", "오늘의 저녁", "오늘 전체", "이번 주"]),
        (datetime(2026, 12, 18, 20, 0, tzinfo=KST),
         ["오늘의 아침", "오늘의 점심", "오늘의 저녁", "오늘 전체", "이번 주"]),
        (datetime(2026, 12, 18, 12, 0, tzinfo=KST),
         ["오늘의 점심", "오늘의 저녁", "오늘의 아침", "오늘 전체", "이번 주"]),
        (SATURDAY, ["이번 주"]),
        (datetime(2026, 12, 20, 21, 0, tzinfo=KST), ["이번 주"]),
    ],
)
def test_start_buttons_follow_time_of_day(now, expected):
    assert labels(web.start_replies(now)) == expected


ALL_CASES = [
    (q, n) for q in (
        "오늘 아침", "오늘 점심", "오늘", "내일 아침", "금요일 점심", "오늘 안양 아침", "오늘 안양",
        "2026년 12월 15일 조식",
    )
    for n in (TUESDAY, FRIDAY, SATURDAY)
]


@pytest.mark.parametrize(("query", "now"), ALL_CASES)
def test_every_button_is_a_query_the_bot_understands(query, now):
    buttons = web._menu_replies(True, query, now, LOCATIONS) + web.start_replies(now)
    for button in buttons:
        text = button["messageText"]
        assert looks_like_menu_query(text), text
        if text == "이번 주":
            # 식단 대신 요일 선택 안내로 연결되는 버튼이다.
            assert query_issue(text, now.date(), LOCATIONS) == WEEK_MENU_PROMPT
            continue
        assert query_issue(text, now.date(), LOCATIONS) is None, text


@pytest.mark.parametrize(("query", "now"), ALL_CASES)
def test_meal_buttons_point_to_their_day_meal_and_site(query, now):
    seen = parse_query(query, now, LOCATIONS)
    spoken = {"아침": "조식", "점심": "중식", "저녁": "석식"}
    weekdays = "월화수목금토일"
    order = ["조식", "중식", "석식"]
    if seen.day == now.date() and now.weekday() < 5:
        upcoming = next((i for i, end in enumerate(((9, 0), (13, 30), (19, 30)))
                         if (now.hour, now.minute) < end), 3)
        expected = [("오늘", m) for m in order[upcoming:] + order[:upcoming] if m != seen.meal_type]
    elif seen.meal_type in ("조식", "중식") and seen.day.weekday() < 5:
        word = f"{weekdays[seen.day.weekday()]}요일"
        expected = [(word, m) for m in order[order.index(seen.meal_type) + 1:]]
    else:
        expected = []
    actual = [
        (b["label"].partition(" ")[0], spoken[b["label"].partition(" ")[2]])
        for b in web._menu_replies(True, query, now, LOCATIONS)
        if b["label"].partition(" ")[2] in spoken
    ]
    assert actual == expected
    for button in web._menu_replies(True, query, now, LOCATIONS):
        word, _, meal_word = button["label"].partition(" ")
        if meal_word not in spoken:
            continue
        target = parse_query(button["messageText"], now, LOCATIONS)
        day = now.date() if word == "오늘" else seen.day
        assert word == "오늘" or word == f"{weekdays[seen.day.weekday()]}요일"
        assert (target.day, target.location, target.meal_type) == (day, seen.location, spoken[meal_word])
        assert not (target.day == seen.day and target.meal_type == seen.meal_type), "방금 본 끼니"
        assert target.day.weekday() < 5


def test_weekday_menu_views_always_keep_a_today_button():
    for query in ("오늘", "오늘 아침", "오늘 점심", "오늘 저녁", "금요일 점심", "내일"):
        assert any(label.startswith("오늘") for label in labels(menu_buttons(query, TUESDAY))), query


THURSDAY = datetime(2026, 12, 17, 12, 0, tzinfo=KST)
SUNDAY = datetime(2026, 12, 20, 12, 0, tzinfo=KST)


@pytest.mark.parametrize(
    ("query", "now", "expected"),
    [
        ("오늘 저녁", THURSDAY, ["오늘 점심", "오늘 아침", "오늘 전체", "내일 식단", "이번 주"]),
        ("오늘", FRIDAY, ["오늘 점심", "오늘 저녁", "오늘 아침", "이번 주"]),
        ("오늘 점심", datetime(2026, 12, 15, 7, 0, tzinfo=KST), ["오늘 아침", "오늘 저녁", "오늘 전체", "내일 식단", "이번 주"]),
        ("금요일 점심", SUNDAY, ["금요일 저녁", "이번 주"]),
        ("오늘 아침", SATURDAY, ["이번 주"]),
    ],
)
def test_week_edges(query, now, expected):
    assert labels(menu_buttons(query, now)) == expected


def test_thursday_evening_start_offers_tomorrow_first():
    evening = datetime(2026, 12, 17, 20, 0, tzinfo=KST)
    assert labels(web.start_replies(evening))[0] == "내일 식단"


@pytest.mark.parametrize("now", [datetime(2026, 12, 15, h, 0, tzinfo=KST) for h in (7, 11, 15, 21)])
def test_start_buttons_ask_what_their_label_says(now):
    expected = {
        "오늘의 아침": (now.date(), "조식"), "오늘의 점심": (now.date(), "중식"),
        "오늘의 저녁": (now.date(), "석식"), "오늘 전체": (now.date(), None),
    }
    for button in web.start_replies(now):
        if button["label"] in expected:
            parsed = parse_query(button["messageText"], now, LOCATIONS)
            assert (parsed.day, parsed.meal_type) == expected[button["label"]], button
        elif button["label"] == "내일 식단":
            parsed = parse_query(button["messageText"], now, LOCATIONS)
            assert (parsed.day.day, parsed.meal_type) == (now.day + 1, None)


def test_site_only_day_is_not_treated_as_full_day():
    assert "오늘 전체" in labels(menu_buttons("오늘 안양", TUESDAY))


def test_help_and_unknown_use_time_based_start_buttons(monkeypatch):
    from fastapi.testclient import TestClient
    from menu_bot.config import Settings

    settings = Settings(
        groupware_user="", groupware_password="", groupware_url="",
        post_prefixes=LOCATIONS, default_location="", database_path=None,
        timezone="Asia/Seoul", webhook_token="t", ocr_provider="auto",
        next_week_state_path=None,
    )
    monkeypatch.setattr(web, "get_settings", lambda: settings)
    monkeypatch.setattr(web, "_now", lambda tz: SATURDAY)
    client = TestClient(web.app)
    for utterance in ("사용방법", "커피 주세요 하하"):
        body = client.post("/kakao/skill/t", json={"userRequest": {"utterance": utterance}}).json()
        assert labels(body["template"]["quickReplies"]) == ["이번 주", "사용방법"], utterance
