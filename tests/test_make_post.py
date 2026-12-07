"""렌더링·마크다운 정리·재시도 로직 단위 테스트 (Gemini는 mock)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import make_post as mp

ROOT = Path(__file__).resolve().parents[1]


SAMPLE_DRAFT = {
    "title": "주말 브런치 집에서 만들기",
    "title_candidates": [
        "주말 브런치 집에서 만들기",
        "집에서 하는 주말 브런치",
        "카페 대신 집 브런치",
    ],
    "intro": "주말에 카페 줄 서기 싫다면, 집에서도 충분히 분위기 나게 만들 수 있어요.",
    "sections": [
        {
            "heading": "재료는 단순하게",
            "paragraphs": [
                "빵, 계란, 채소만 있어도 충분해요.",
                "미리 씻어 두면 아침에 훨씬 편합니다.",
            ],
            "bullets": [
                "사워도우나 식빵",
                "달걀 2~3개",
                "아보카도나 토마토",
            ],
        },
        {
            "heading": "플레이팅 팁",
            "paragraphs": [
                "접시에 여백을 조금 남기면 카페처럼 보여요.",
            ],
            "bullets": [],
        },
    ],
    "outro": "다음에는 커피까지 맞춰 보는 법을 적어 볼게요.",
}

# 검색 유입용: 정보형 소제목, 체크형 목록 (렌더러가 기호를 붙이지 않음)
SEARCH_DRAFT = {
    "title": "주말 브런치 재료 고르는 법",
    "title_candidates": [
        "주말 브런치 재료 고르는 법",
        "브런치 재료 체크리스트",
        "브런치 장보기 총정리",
    ],
    "intro": "검색으로 들어오셨다면, 먼저 사야 할 재료만 짧게 정리해 드릴게요.",
    "sections": [
        {
            "heading": "필수 재료 체크리스트",
            "paragraphs": [
                "기본 재료만 갖추면 대부분의 브런치를 소화할 수 있어요.",
            ],
            "bullets": [
                "사워도우 또는 식빵 1봉",
                "달걀 2~3개",
                "아보카도 또는 토마토",
            ],
        },
        {
            "heading": "자주 하는 질문",
            "paragraphs": [
                "재료 양과 보관이 헷갈릴 때 참고하세요.",
            ],
            "bullets": [
                "Q. 달걀은 몇 개가 적당한가요?",
                "A. 1인분 기준 2~3개면 충분합니다.",
            ],
        },
    ],
    "outro": "다음 글에서는 레시피 순서만 따로 정리해 볼게요.",
}

# 홈·이웃용: 이모지 소제목 + Q&A 줄 그대로
HOME_DRAFT = {
    "title": "주말에 집에서 브런치 해 봤어요",
    "title_candidates": [
        "주말에 집에서 브런치 해 봤어요",
        "집 식탁을 카페처럼",
        "웨이팅 싫어서 집 브런치",
    ],
    "intro": "카페 웨이팅이 싫어서, 이번 주말엔 집 식탁을 카페처럼 차려 봤어요.",
    "sections": [
        {
            "heading": "🍳 재료는 이렇게",
            "paragraphs": [
                "냉장고에 있는 것만으로도 분위기가 나요.",
            ],
            "bullets": [
                "✨ 사워도우나 식빵",
                "✨ 달걀 2~3개",
            ],
        },
        {
            "heading": "💬 자주 묻는 질문",
            "paragraphs": [
                "해 보기 전에 궁금했던 점만 짧게 적어요.",
            ],
            "bullets": [
                "Q. 계란은 몇 개가 좋아요?",
                "A. 2~3개면 충분해요 😊",
            ],
        },
    ],
    "outro": "만들어 보셨다면 댓글로 알려 주세요.",
}


def _body_after_separator(text: str) -> str:
    marker = f"\n\n{mp.TITLE_CANDIDATES_SEPARATOR}\n\n"
    assert marker in text
    return text.split(marker, 1)[1]


@pytest.fixture
def default_style() -> dict:
    return mp.load_yaml(ROOT / "style.yaml")


def test_render_post_basic_layout(default_style):
    text = mp.render_post(SAMPLE_DRAFT, default_style)
    body = _body_after_separator(text)

    assert body.startswith("주말 브런치 집에서 만들기\n")
    assert "주말에 카페 줄 서기 싫다면" in body
    assert "\n재료는 단순하게\n" in body
    assert "\n플레이팅 팁\n" in body
    assert "다음에는 커피까지" in body

    # 목록 기호 없음
    assert "- 사워도우" not in body
    assert "* 사워도우" not in body
    assert "사워도우나 식빵\n달걀 2~3개\n아보카도나 토마토" in body

    # 이미지 플레이스홀더 없음
    assert "[이미지]" not in body

    # 소제목 앞뒤·문단 사이 빈 줄
    assert "\n\n재료는 단순하게\n\n" in body
    assert "빵, 계란, 채소만 있어도 충분해요.\n\n미리 씻어 두면" in body


def test_render_post_no_image_by_default(default_style):
    text = mp.render_post(SAMPLE_DRAFT, default_style)
    assert "[이미지]" not in text


def test_render_post_image_when_enabled(default_style):
    style = dict(default_style)
    style["image_placeholder"] = {"enabled": True, "text": "[사진 자리]"}
    text = mp.render_post(SAMPLE_DRAFT, style)
    assert "[사진 자리]" in text


def test_render_search_mode_passthrough(default_style):
    """search 모드: 소제목·Q&A를 Gemini 텍스트 그대로, 렌더러 기호 없음."""
    text = mp.render_post(SEARCH_DRAFT, default_style)
    body = _body_after_separator(text)

    assert body.startswith("주말 브런치 재료 고르는 법\n")
    assert "\n필수 재료 체크리스트\n\n" in body
    assert "\n자주 하는 질문\n\n" in body
    assert "사워도우 또는 식빵 1봉\n달걀 2~3개\n아보카도 또는 토마토" in body
    assert "Q. 달걀은 몇 개가 적당한가요?\nA. 1인분 기준 2~3개면 충분합니다." in body
    # 렌더러가 -, · 등을 붙이지 않음
    assert "- 사워도우" not in body
    assert "· 사워도우" not in body
    assert "* 사워도우" not in body


def test_render_home_mode_passthrough(default_style):
    """home 모드: 이모지 소제목·Q&A·팁 줄을 Gemini 그대로 보존."""
    text = mp.render_post(HOME_DRAFT, default_style)
    body = _body_after_separator(text)

    assert body.startswith("주말에 집에서 브런치 해 봤어요\n")
    assert "\n🍳 재료는 이렇게\n\n" in body
    assert "\n💬 자주 묻는 질문\n\n" in body
    assert "✨ 사워도우나 식빵\n✨ 달걀 2~3개" in body
    assert "Q. 계란은 몇 개가 좋아요?\nA. 2~3개면 충분해요 😊" in body
    assert "- ✨" not in body
    assert "· Q." not in body


def test_render_title_candidates_three_and_separator(default_style):
    """후보 3개가 한 줄씩, 빈 줄·구분선·빈 줄 뒤에 본문(title) 시작."""
    text = mp.render_post(SAMPLE_DRAFT, default_style)
    header, body = text.split(f"\n\n{mp.TITLE_CANDIDATES_SEPARATOR}\n\n", 1)

    assert header.splitlines() == SAMPLE_DRAFT["title_candidates"]
    assert body.startswith("주말 브런치 집에서 만들기\n")
    assert text.index(mp.TITLE_CANDIDATES_SEPARATOR) < text.index(
        "주말에 카페 줄 서기 싫다면"
    )


def test_normalize_title_candidates_missing_uses_title():
    draft = dict(SAMPLE_DRAFT)
    draft.pop("title_candidates", None)
    data = mp.normalize_draft(draft)
    assert data["title_candidates"] == [SAMPLE_DRAFT["title"]]


def test_normalize_title_candidates_empty_uses_title():
    draft = dict(SAMPLE_DRAFT)
    draft["title_candidates"] = []
    data = mp.normalize_draft(draft)
    assert data["title_candidates"] == [SAMPLE_DRAFT["title"]]


def test_normalize_title_candidates_excess_keeps_first_three():
    draft = dict(SAMPLE_DRAFT)
    draft["title_candidates"] = ["하나", "둘", "셋", "넷", "다섯"]
    data = mp.normalize_draft(draft)
    assert data["title_candidates"] == ["하나", "둘", "셋"]


def test_prompt_path_for_mode():
    assert mp.prompt_path_for_mode("search").name == "prompt_search.txt"
    assert mp.prompt_path_for_mode("home").name == "prompt_home.txt"
    assert mp.prompt_path_for_mode("search").is_file()
    assert mp.prompt_path_for_mode("home").is_file()
    with pytest.raises(ValueError, match="모드"):
        mp.prompt_path_for_mode("other")


@pytest.mark.parametrize(
    "raw,expected_snippet",
    [
        ("이건 **굵게** 쓴 문장", "이건 굵게 쓴 문장"),
        ("이건 __기울임__ 아닌 강조", "이건 기울임 아닌 강조"),
        ("# 마크다운 제목", "마크다운 제목"),
        ("## 소제목", "소제목"),
        ("코드는 `print()` 처럼", "코드는 print() 처럼"),
        ("자세한 내용은 [네이버](https://naver.com)를 보세요", "네이버 https://naver.com"),
    ],
)
def test_clean_markdown(raw, expected_snippet):
    cleaned = mp.clean_markdown(raw)
    assert expected_snippet in cleaned
    assert "**" not in cleaned
    assert "__" not in cleaned
    assert "`" not in cleaned
    assert "](" not in cleaned


def test_clean_markdown_heading_lines_only_at_start():
    text = mp.clean_markdown("# 제목\n본문에 #해시태그는 유지")
    assert text.startswith("제목\n")
    assert "본문에 #해시태그는 유지" in text


def test_render_strips_markdown_leftovers(default_style):
    draft = {
        "title": "**주말** 브런치",
        "title_candidates": ["집에서 브런치", "주말 브런치 후기", "카페 대신 집"],
        "intro": "카페 [링크](https://example.com) 대신 집에서.",
        "sections": [
            {
                "heading": "## 재료",
                "paragraphs": ["빵과 `계란`이면 충분해요."],
                "bullets": ["__중요__: 신선한 재료"],
            }
        ],
        "outro": "끝.",
    }
    text = mp.render_post(draft, default_style)
    body = _body_after_separator(text)
    assert "**" not in body
    assert "__" not in body
    assert "`" not in body
    assert "](" not in body
    assert body.startswith("주말 브런치\n")
    assert "\n재료\n" in body
    assert "빵과 계란이면 충분해요." in body
    assert "중요: 신선한 재료" in body
    assert "링크 https://example.com" in body


def test_normalize_draft_requires_sections():
    with pytest.raises(ValueError, match="sections"):
        mp.normalize_draft(
            {"title": "t", "intro": "i", "sections": [], "outro": "o"}
        )


def test_normalize_draft_ok():
    data = mp.normalize_draft(SAMPLE_DRAFT)
    assert data["title"] == SAMPLE_DRAFT["title"]
    assert data["title_candidates"] == SAMPLE_DRAFT["title_candidates"]
    assert len(data["sections"]) == 2


def test_schema_includes_title_candidates_description():
    field = mp.POST_SCHEMA["properties"]["title_candidates"]
    assert field["description"] == "제목 규칙을 따른 제목 후보 3개"
    assert field["minItems"] == 3
    assert field["maxItems"] == 3
    assert "title_candidates" in mp.POST_SCHEMA["required"]


def test_slugify_and_output_path(tmp_path):
    from datetime import date

    path = mp.output_path(
        tmp_path,
        "주말 브런치: 집에서!",
        mode="home",
        when=date(2026, 3, 15),
    )
    assert path.name == "20260315-home-주말-브런치-집에서.txt"

    search_path = mp.output_path(
        tmp_path,
        "재료 고르는 법",
        mode="search",
        when=date(2026, 3, 15),
    )
    assert search_path.name == "20260315-search-재료-고르는-법.txt"


def test_build_prompt_with_and_without_notes():
    template = "주제: {topic}\n{notes_block}끝"
    assert "참고 메모" not in mp.build_prompt(template, "커피", None)
    with_notes = mp.build_prompt(template, "커피", "원두 이야기")
    assert "원두 이야기" in with_notes
    assert "참고 메모" in with_notes


def test_generate_draft_parses_json_response():
    import sys
    from types import ModuleType

    fake_response = MagicMock()
    fake_response.text = json.dumps(SAMPLE_DRAFT)

    fake_genai = ModuleType("google.genai")
    fake_types = ModuleType("google.genai.types")

    class FakeClient:
        def __init__(self, api_key=None):
            self.models = MagicMock()
            self.models.generate_content.return_value = fake_response

    fake_genai.Client = FakeClient
    fake_types.GenerateContentConfig = MagicMock(return_value={})

    google_mod = ModuleType("google")
    google_mod.genai = fake_genai

    with patch.dict(
        sys.modules,
        {
            "google": google_mod,
            "google.genai": fake_genai,
            "google.genai.types": fake_types,
        },
    ):
        result = mp.generate_draft(
            "브런치",
            None,
            model="gemini-2.0-flash",
            prompt_template="주제: {topic}\n{notes_block}",
            api_key="test-key",
        )

    assert result["title"] == SAMPLE_DRAFT["title"]
    assert len(result["sections"]) == 2


def test_generate_draft_with_retry_succeeds_on_second_try():
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ValueError("일시적 JSON 오류")
        return SAMPLE_DRAFT

    with patch.object(mp, "generate_draft", side_effect=flaky):
        result = mp.generate_draft_with_retry(
            "주제",
            None,
            model="m",
            prompt_template="t",
            api_key="k",
        )
    assert result["title"] == SAMPLE_DRAFT["title"]
    assert calls["n"] == 2


def test_generate_draft_with_retry_fails_after_two_attempts():
    with patch.object(
        mp, "generate_draft", side_effect=ValueError("계속 실패")
    ):
        with pytest.raises(RuntimeError, match="재시도 2회"):
            mp.generate_draft_with_retry(
                "주제",
                None,
                model="m",
                prompt_template="t",
                api_key="k",
            )


def test_main_writes_file_and_prints(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    with patch.object(mp, "generate_draft_with_retry", return_value=SAMPLE_DRAFT):
        code = mp.main(
            [
                "주말 브런치",
                "--mode",
                "search",
                "--out-dir",
                str(tmp_path),
                "--config",
                str(ROOT / "config.yaml"),
                "--style",
                str(ROOT / "style.yaml"),
            ]
        )

    assert code == 0
    out = capsys.readouterr().out
    assert "주말 브런치 집에서 만들기" in out
    files = list(tmp_path.glob("*-search-주말-브런치-집에서-만들기.txt"))
    assert len(files) == 1
    assert files[0].read_text(encoding="utf-8") == out


def test_main_home_mode_filename_and_prompt(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    captured: dict = {}

    def fake_generate(topic, notes, *, model, prompt_template, api_key):
        captured["prompt_template"] = prompt_template
        return HOME_DRAFT

    with patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate):
        code = mp.main(
            [
                "브런치",
                "--mode",
                "home",
                "--out-dir",
                str(tmp_path),
            ]
        )

    assert code == 0
    assert "홈·이웃" in captured["prompt_template"] or "이모지" in captured["prompt_template"]
    out = capsys.readouterr().out
    assert "🍳 재료는 이렇게" in out
    files = list(tmp_path.glob("*-home-주말에-집에서-브런치-해-봤어요.txt"))
    assert len(files) == 1


def test_main_missing_api_key(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    code = mp.main(["주제"])
    assert code == 1
    assert "GEMINI_API_KEY" in capsys.readouterr().err


def test_main_notes_text_passes_to_generate(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    captured: dict = {}

    def fake_generate(topic, notes, *, model, prompt_template, api_key):
        captured["notes"] = notes
        return SAMPLE_DRAFT

    with patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate):
        code = mp.main(
            [
                "브런치",
                "--notes-text",
                "원두는 중배전",
                "--out-dir",
                str(tmp_path),
            ]
        )

    assert code == 0
    assert captured["notes"] == "원두는 중배전"


def test_main_notes_file_passes_to_generate(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    notes_file = tmp_path / "memo.txt"
    notes_file.write_text("파일 메모 내용", encoding="utf-8")
    captured: dict = {}

    def fake_generate(topic, notes, *, model, prompt_template, api_key):
        captured["notes"] = notes
        return SAMPLE_DRAFT

    with patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate):
        code = mp.main(
            [
                "브런치",
                "--notes",
                str(notes_file),
                "--out-dir",
                str(tmp_path / "out"),
            ]
        )

    assert code == 0
    assert captured["notes"] == "파일 메모 내용"


def test_parse_args_notes_and_notes_text_mutually_exclusive():
    with pytest.raises(SystemExit):
        mp.parse_args(
            [
                "주제",
                "--notes",
                "memo.txt",
                "--notes-text",
                "인라인 메모",
            ]
        )
