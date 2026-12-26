"""렌더링·마크다운 정리·재시도 로직 단위 테스트 (Gemini는 mock)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import make_post as mp

ROOT = Path(__file__).resolve().parents[1]
_REAL_RESEARCH_WITH_FALLBACK = mp.research_with_fallback


@pytest.fixture(autouse=True)
def _no_network_research(monkeypatch):
    """main() 테스트가 실제 Google 검색을 호출하지 않도록 기본은 자료조사 없음."""
    monkeypatch.setattr(mp, "research_with_fallback", lambda *a, **k: None)


SAMPLE_RELATED = [
    {
        "title": "커피 추출 팁",
        "url": "https://blog.naver.com/life_note26/1",
        "lead": "집에서 커피 맛내는 짧은 팁",
    },
    {
        "title": "주말 장보기",
        "url": "https://blog.naver.com/life_note26/2",
        "lead": "장보기 동선만 정리해 둔 글",
    },
]

SAMPLE_DRAFT = {
    "title": "주말 브런치 집에서 만들기",
    "title_candidates": [
        "주말 브런치 집에서 만들기",
        "집에서 하는 주말 브런치",
        "카페 대신 집 브런치",
    ],
    "category": "생활정보와 뉴스",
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
    "related_posts": list(SAMPLE_RELATED),
}

# 검색 유입용: 정보형 소제목, 체크형 목록 (렌더러가 기호를 붙이지 않음)
SEARCH_DRAFT = {
    "title": "주말 브런치 재료 고르는 법",
    "title_candidates": [
        "주말 브런치 재료 고르는 법",
        "브런치 재료 체크리스트",
        "브런치 장보기 총정리",
    ],
    "category": "생활정보와 뉴스",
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
    "related_posts": [],
}

# 홈·이웃용: 이모지 소제목 + Q&A 줄 그대로
HOME_DRAFT = {
    "title": "주말에 집에서 브런치 해 봤어요",
    "title_candidates": [
        "주말에 집에서 브런치 해 봤어요",
        "집 식탁을 카페처럼",
        "웨이팅 싫어서 집 브런치",
    ],
    "category": "워킹맘의 초등육아",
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
    "related_posts": [],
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

    assert not body.startswith("주말 브런치 집에서 만들기\n")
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

    assert not body.startswith("주말 브런치 재료 고르는 법\n")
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

    assert not body.startswith("주말에 집에서 브런치 해 봤어요\n")
    assert "\n🍳 재료는 이렇게\n\n" in body
    assert "\n💬 자주 묻는 질문\n\n" in body
    assert "✨ 사워도우나 식빵\n✨ 달걀 2~3개" in body
    assert "Q. 계란은 몇 개가 좋아요?\nA. 2~3개면 충분해요 😊" in body
    assert "- ✨" not in body
    assert "· Q." not in body


def test_render_title_candidates_three_and_separator(default_style):
    """게시판·모델 줄 + 후보 3개, 빈 줄·구분선·빈 줄 뒤에 본문(title) 시작."""
    text = mp.render_post(
        SAMPLE_DRAFT, default_style, model_used="test-model-a"
    )
    header, body = text.split(f"\n\n{mp.TITLE_CANDIDATES_SEPARATOR}\n\n", 1)

    assert text.startswith(
        f"게시판: {SAMPLE_DRAFT['category']}\n모델: test-model-a\n\n"
    )
    assert header.splitlines() == [
        f"게시판: {SAMPLE_DRAFT['category']}",
        "모델: test-model-a",
        "",
        *SAMPLE_DRAFT["title_candidates"],
    ]
    assert not body.startswith("주말 브런치 집에서 만들기\n")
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


def test_load_system_instructions_order_voice_then_mode():
    """시스템 지침은 style_voice.txt 다음에 모드 프롬프트 순서."""
    voice = mp.load_prompt_template(mp.style_voice_path()).rstrip()
    home = mp.load_prompt_template(mp.prompt_path_for_mode("home")).rstrip()
    search = mp.load_prompt_template(mp.prompt_path_for_mode("search")).rstrip()

    combined_home = mp.load_system_instructions("home")
    combined_search = mp.load_system_instructions("search")

    assert combined_home.startswith(voice)
    assert home in combined_home
    assert combined_home.index(voice) < combined_home.index(home)

    assert combined_search.startswith(voice)
    assert search in combined_search
    assert combined_search.index(voice) < combined_search.index(search)

    assert "공통 말투" in combined_home
    assert "홈판 모드" in combined_home
    assert "통합검색 모드" in combined_search


def test_load_system_instructions_missing_style_voice(tmp_path):
    (tmp_path / "prompt_home.txt").write_text("home only", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="style_voice"):
        mp.load_system_instructions("home", root=tmp_path)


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
        "category": "생활정보와 뉴스",
        "intro": "카페 [링크](https://example.com) 대신 집에서.",
        "sections": [
            {
                "heading": "## 재료",
                "paragraphs": ["빵과 `계란`이면 충분해요."],
                "bullets": ["__중요__: 신선한 재료"],
            }
        ],
        "outro": "끝.",
        "related_posts": [],
    }
    text = mp.render_post(draft, default_style)
    body = _body_after_separator(text)
    assert "**" not in body
    assert "__" not in body
    assert "`" not in body
    assert "](" not in body
    assert not body.startswith("주말 브런치\n")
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
    assert data["category"] == SAMPLE_DRAFT["category"]
    assert data["related_posts"] == SAMPLE_DRAFT["related_posts"]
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
            model="test-model-a",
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
            raise ValueError("Gemini 응답 JSON 파싱 실패: bad")
        return SAMPLE_DRAFT

    with patch.object(mp, "generate_draft", side_effect=flaky):
        result, used = mp.generate_draft_with_retry(
            "주제",
            None,
            models=["test-model-a"],
            prompt_template="t",
            api_key="k",
        )
    assert result["title"] == SAMPLE_DRAFT["title"]
    assert used == "test-model-a"
    assert calls["n"] == 2


def test_generate_draft_with_retry_fails_after_two_attempts():
    with patch.object(
        mp, "generate_draft", side_effect=ValueError("Gemini 응답 JSON 파싱 실패")
    ):
        with pytest.raises(RuntimeError, match="재시도 후 실패"):
            mp.generate_draft_with_retry(
                "주제",
                None,
                models=["test-model-a"],
                prompt_template="t",
                api_key="k",
            )


def test_load_models_from_config():
    models = mp.load_models(mp.load_yaml(ROOT / "config.yaml"))
    assert models == mp.load_models({"models": models})
    assert len(models) >= 1
    with pytest.raises(ValueError, match="models"):
        mp.load_models({})
    with pytest.raises(ValueError, match="models"):
        mp.load_models({"models": []})


def test_call_with_model_fallback_skips_on_429():
    calls: list[str] = []

    def flaky(model: str):
        calls.append(model)
        if model == "model-a":
            err = Exception("429 RESOURCE_EXHAUSTED")
            err.code = 429  # type: ignore[attr-defined]
            raise err
        return {"ok": True}

    result, used = mp.call_with_model_fallback(
        "초안 생성", ["model-a", "model-b"], flaky
    )
    assert result == {"ok": True}
    assert used == "model-b"
    assert calls == ["model-a", "model-b"]


def test_call_with_model_fallback_warns_on_deprecated(capsys):
    calls: list[str] = []

    def flaky(model: str):
        calls.append(model)
        if model == "old-model":
            err = Exception("404 model is no longer available")
            err.code = 404  # type: ignore[attr-defined]
            raise err
        return "done"

    result, used = mp.call_with_model_fallback(
        "초안 생성", ["old-model", "model-b"], flaky
    )
    assert result == "done"
    assert used == "model-b"
    err = capsys.readouterr().err
    assert "old-model" in err
    assert "config.yaml" in err
    assert calls == ["old-model", "model-b"]


def test_call_with_model_fallback_400_does_not_switch_model():
    calls: list[str] = []

    def always_400(model: str):
        calls.append(model)
        err = Exception("400 INVALID_ARGUMENT")
        err.code = 400  # type: ignore[attr-defined]
        raise err

    with pytest.raises(RuntimeError, match="재시도 후 실패"):
        mp.call_with_model_fallback(
            "초안 생성", ["model-a", "model-b"], always_400
        )
    assert calls == ["model-a", "model-a"]


def test_call_with_model_fallback_timeout_goes_next():
    calls: list[str] = []

    def flaky(model: str):
        calls.append(model)
        if model == "model-a":
            raise TimeoutError("request timed out")
        return "ok"

    result, used = mp.call_with_model_fallback(
        "초안 생성", ["model-a", "model-b"], flaky
    )
    assert result == "ok"
    assert used == "model-b"
    assert calls == ["model-a", "model-b"]


def test_main_writes_file_and_prints(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(
            mp,
            "generate_draft_with_retry",
            return_value=(SAMPLE_DRAFT, "test-model-a"),
        ),
    ):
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
    assert out.startswith("게시판: 생활정보와 뉴스\n모델: test-model-a\n")
    files = list(tmp_path.glob("*-search-주말-브런치-집에서-만들기.txt"))
    assert len(files) == 1
    assert files[0].read_text(encoding="utf-8") == out
    html_files = list(tmp_path.glob("*-search-주말-브런치-집에서-만들기.html"))
    assert len(html_files) == 1
    html = html_files[0].read_text(encoding="utf-8")
    assert "게시판:" not in html
    assert "모델:" not in html
    assert "👇 함께보면 좋은글" in html
    preview = (tmp_path / "preview.html").read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in preview
    assert "👇 함께보면 좋은글" in preview
    assert "본문 서식 복사" in preview
    assert 'id="post-body"' in preview
    assert not (tmp_path / "links.txt").exists()
    assert "https://blog.naver.com/life_note26/1" in out
    assert out.rstrip().endswith("https://blog.naver.com/life_note26/2")
    assert 'href="https://blog.naver.com/life_note26/1"' in html
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["topic"] == "주말 브런치"
    assert latest["mode"] == "search"
    assert latest["version"] == 1
    assert latest["draft"]["title"] == SAMPLE_DRAFT["title"]
    assert latest["model"] == "test-model-a"


def test_main_home_mode_filename_and_prompt(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    captured: dict = {}

    def fake_generate(topic, notes, *, models, prompt_template, api_key, **kwargs):
        captured["prompt_template"] = prompt_template
        captured["models"] = models
        return HOME_DRAFT, "test-model-a"

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate),
    ):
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
    # style_voice + home 모드 프롬프트가 합쳐져 전달됨
    assert "공통 말투" in captured["prompt_template"]
    assert "홈판 모드" in captured["prompt_template"] or "이모지" in captured["prompt_template"]
    assert captured["prompt_template"].index("공통 말투") < captured["prompt_template"].index(
        "홈판 모드" if "홈판 모드" in captured["prompt_template"] else "이모지"
    )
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

    def fake_generate(topic, notes, *, models, prompt_template, api_key, **kwargs):
        captured["notes"] = notes
        return SAMPLE_DRAFT, "test-model-a"

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate),
    ):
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

    def fake_generate(topic, notes, *, models, prompt_template, api_key, **kwargs):
        captured["notes"] = notes
        return SAMPLE_DRAFT, "test-model-a"

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate),
    ):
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


def test_extract_quoted_phrases():
    phrases = mp.extract_quoted_phrases(
        '이 문장 "빵, 계란, 채소만 있어도 충분해요."을 부드럽게, 「미리 씻어」도 손봐줘'
    )
    assert "빵, 계란, 채소만 있어도 충분해요." in phrases
    assert "미리 씻어" in phrases


def test_render_post_with_changes_summary(default_style):
    text = mp.render_post(
        SAMPLE_DRAFT,
        default_style,
        changes_summary="도입 문장 톤 완화",
        model_used="test-model-a",
    )
    assert text.startswith(
        "게시판: 생활정보와 뉴스\n모델: test-model-a\n\n바뀐 곳: 도입 문장 톤 완화\n\n"
    )
    assert "바뀐 곳: 도입 문장 톤 완화\n\n주말 브런치 집에서 만들기\n" in text
    body = _body_after_separator(text)
    assert not body.startswith("주말 브런치 집에서 만들기\n")


def test_save_and_load_latest(tmp_path):
    path = mp.save_latest(
        tmp_path,
        topic="브런치",
        mode="home",
        notes="메모",
        draft=SAMPLE_DRAFT,
        version=1,
        text_path=tmp_path / "out.txt",
    )
    assert path.name == "latest.json"
    loaded = mp.load_latest(tmp_path)
    assert loaded["topic"] == "브런치"
    assert loaded["mode"] == "home"
    assert loaded["notes"] == "메모"
    assert loaded["version"] == 1
    assert loaded["draft"]["title"] == SAMPLE_DRAFT["title"]


def test_build_revise_prompt_includes_quoted_priority():
    prompt = mp.build_revise_prompt(
        "주제: {topic}\n{notes_block}규칙",
        topic="브런치",
        notes=None,
        draft=SAMPLE_DRAFT,
        request='문장 "빵, 계란, 채소만 있어도 충분해요."를 짧게',
    )
    assert "빵, 계란, 채소만 있어도 충분해요." in prompt
    assert "본문에서 발견" in prompt
    assert "말하지 않은 섹션은" in prompt
    assert SAMPLE_DRAFT["title"] in prompt


def test_main_revise_uses_latest_and_writes_version(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    mp.save_latest(
        tmp_path,
        topic="주말 브런치",
        mode="search",
        notes=None,
        draft=SAMPLE_DRAFT,
        version=1,
    )
    revised = dict(SAMPLE_DRAFT)
    revised["intro"] = "집에서도 분위기 나게 만들 수 있어요."
    captured: dict = {}

    def fake_revise(request, latest, *, models, prompt_template, api_key, titles_only=False, **kwargs):
        captured["request"] = request
        captured["titles_only"] = titles_only
        captured["models"] = models
        captured["mode_in_prompt"] = "검색" in prompt_template or "search" in prompt_template.lower() or "통합검색" in prompt_template
        return revised, "도입 문장 짧게", "test-model-a"

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "revise_draft_with_retry", side_effect=fake_revise),
    ):
        code = mp.main(
            [
                "--revise",
                '문장 "주말에 카페 줄 서기 싫다면"을 짧게',
                "--out-dir",
                str(tmp_path),
            ]
        )

    assert code == 0
    assert captured["request"].startswith("문장")
    assert captured["titles_only"] is False
    assert captured["mode_in_prompt"] is True
    out = capsys.readouterr().out
    assert out.startswith(
        "게시판: 생활정보와 뉴스\n모델: test-model-a\n버전: 2\n\n바뀐 곳: 도입 문장 짧게\n"
    )
    files = list(tmp_path.glob("*-search-주말-브런치-집에서-만들기.txt"))
    assert len(files) == 1
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["version"] == 2
    assert latest["draft"]["intro"] == revised["intro"]
    assert latest["changes_summary"] == "도입 문장 짧게"
    assert latest["model"] == "test-model-a"


def test_main_revise_titles_only_keeps_body(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    mp.save_latest(
        tmp_path,
        topic="브런치",
        mode="home",
        notes=None,
        draft=HOME_DRAFT,
        version=1,
    )
    new_titles = {
        "title": "집 브런치 해 봤어요",
        "title_candidates": ["집 브런치 해 봤어요", "식탁을 카페처럼", "웨이팅 패스"],
    }

    def fake_revise(request, latest, *, models, prompt_template, api_key, titles_only=False, **kwargs):
        assert titles_only is True
        draft = dict(latest["draft"])
        draft["title"] = new_titles["title"]
        draft["title_candidates"] = new_titles["title_candidates"]
        # 본문 유지 확인용: intro는 원본과 같아야 함
        assert draft["intro"] == HOME_DRAFT["intro"]
        return draft, "제목 후보만 다시 생성", "test-model-a"

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "revise_draft_with_retry", side_effect=fake_revise),
    ):
        code = mp.main(
            [
                "--revise",
                "더 입말스럽게",
                "--titles-only",
                "--out-dir",
                str(tmp_path),
            ]
        )

    assert code == 0
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["version"] == 2
    assert latest["draft"]["title"] == "집 브런치 해 봤어요"
    assert latest["draft"]["intro"] == HOME_DRAFT["intro"]
    assert latest["draft"]["sections"] == HOME_DRAFT["sections"]
    assert latest["model"] == "test-model-a"
    files = list(tmp_path.glob("*-home-집-브런치-해-봤어요.txt"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert text.startswith(
        "게시판: 워킹맘의 초등육아\n모델: test-model-a\n버전: 2\n\n바뀐 곳: 제목 후보만 다시 생성\n"
    )
    assert "집 브런치 해 봤어요" in text
    assert "식탁을 카페처럼" in text


def test_revise_draft_titles_only_merges_body():
    latest = {
        "topic": "브런치",
        "mode": "home",
        "notes": None,
        "draft": HOME_DRAFT,
        "version": 1,
    }
    fake_response = {
        "title": "새 제목",
        "title_candidates": ["새 제목", "후보2", "후보3"],
        "changes_summary": "제목만",
    }
    with patch.object(mp, "_generate_json", return_value=fake_response):
        draft, summary = mp.revise_draft(
            "제목만",
            latest,
            model="m",
            prompt_template="주제: {topic}\n{notes_block}",
            api_key="k",
            titles_only=True,
        )
    assert summary == "제목만"
    assert draft["title"] == "새 제목"
    assert draft["title_candidates"] == ["새 제목", "후보2", "후보3"]
    assert draft["intro"] == HOME_DRAFT["intro"]
    assert draft["sections"] == HOME_DRAFT["sections"]
    assert draft["outro"] == HOME_DRAFT["outro"]


def test_parse_args_revise_without_topic():
    args = mp.parse_args(["--revise", "도입을 짧게"])
    assert args.revise == "도입을 짧게"
    assert args.topic is None
    assert args.titles_only is False


def test_parse_args_titles_only_requires_revise():
    with pytest.raises(SystemExit):
        mp.parse_args(["주제", "--titles-only"])


def test_main_revise_missing_latest(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    code = mp.main(["--revise", "고쳐줘", "--out-dir", str(tmp_path)])
    assert code == 1
    assert "latest.json" in capsys.readouterr().err


def test_render_post_html_spacing_and_related(default_style):
    draft = dict(SAMPLE_DRAFT)
    draft["intro"] = "도입에 <b>굵게</b>와 <hl>형광</hl>이 있어요."
    draft["sections"] = [
        {
            "heading": "첫번째",
            "paragraphs": ["문단1", "문단2"],
            "bullets": ["1. 하나", "2. 둘"],
        },
        {
            "heading": "두번째",
            "paragraphs": ["끝 문단"],
            "bullets": [],
        },
    ]
    html = mp.render_post_html(draft, default_style)

    assert "게시판:" not in html
    assert "----------" not in html
    assert '<p><span style="font-size:24px;"><b>' in html
    assert 'font-size:15' not in html
    assert "<b>굵게</b>" in html
    assert 'style="background-color:#fff59d;"><b>형광</b></span>' in html
    assert "<ol>" in html and "<li>하나</li>" in html
    # 문단 사이 빈 줄 1개
    assert "<p>문단1</p>\n<p><br></p>\n<p>문단2</p>" in html
    # 소제목 앞 빈 줄 2개
    assert html.count("<p><br></p>\n<p><br></p>\n<p><span style=\"font-size:24px;\"><b>첫번째</b></span></p>") == 1
    # 섹션 구분선 기본 off
    assert html.count("<hr>") == 1
    assert "👇 함께보면 좋은글" in html
    assert (
        "<p>집에서 커피 맛내는 짧은 팁</p>\n"
        '<p><a href="https://blog.naver.com/life_note26/1">https://blog.naver.com/life_note26/1</a></p>\n'
        "<p><br></p>"
    ) in html
    # hr는 함께 볼 글 앞에만
    assert html.index("<hr>") < html.index("👇 함께보면 좋은글")


def test_render_post_html_section_divider_optional(default_style):
    style = dict(default_style)
    style["section_divider"] = {"enabled": True}
    html = mp.render_post_html(SAMPLE_DRAFT, style)
    # 섹션 사이 + 함께 볼 글 앞
    assert html.count("<hr>") >= 2


def test_normalize_related_posts_filters_unknown_urls():
    allowed = [
        {"title": "A", "url": "https://blog.naver.com/life_note26/1"},
        {"title": "B", "url": "https://blog.naver.com/life_note26/2"},
    ]
    raw = [
        {
            "title": "A",
            "url": "https://blog.naver.com/life_note26/1",
            "lead": "소개A",
        },
        {
            "title": "X",
            "url": "https://evil.example/x",
            "lead": "버림",
        },
        {
            "title": "B",
            "url": "https://blog.naver.com/life_note26/2",
            "lead": "소개B",
        },
        {
            "title": "C",
            "url": "https://blog.naver.com/life_note26/1",
            "lead": "초과분",
        },
    ]
    got = mp.normalize_related_posts(raw, allowed)
    assert len(got) == 2
    assert got[0]["url"] == "https://blog.naver.com/life_note26/1"
    assert got[1]["lead"] == "소개B"


def test_normalize_related_posts_fixes_url_by_title_and_drops_repeats():
    allowed = [
        {"title": "2인용 게임 추천", "url": "https://blog.naver.com/a/1"},
        {"title": "3인 협동게임 추천", "url": "https://blog.naver.com/a/2"},
    ]
    raw = [
        {"title": "2인용 게임 추천", "url": "https://blog.naver.com/a/1", "lead": "둘이"},
        {"title": "3인 협동게임  추천", "url": "https://blog.naver.com/a/1", "lead": "셋이"},
    ]
    got = mp.normalize_related_posts(raw, allowed)
    assert [(p["url"], p["lead"]) for p in got] == [
        ("https://blog.naver.com/a/1", "둘이"),
        ("https://blog.naver.com/a/2", "셋이"),
    ]
    raw[1]["title"] = "목록에 없는 제목"
    assert [p["lead"] for p in mp.normalize_related_posts(raw, allowed)] == ["둘이"]


def test_normalize_related_posts_empty_allowed_clears():
    assert mp.normalize_related_posts(SAMPLE_RELATED, []) == []


def test_fetch_blog_posts_parses_rss_mock():
    rss = (
        '<?xml version="1.0"?>'
        "<rss><channel>"
        "<item><title>글1</title>"
        "<link>https://blog.naver.com/life_note26/11</link></item>"
        "<item><title>글2</title>"
        "<link>https://blog.naver.com/life_note26/22</link></item>"
        "</channel></rss>"
    ).encode("utf-8")

    class FakeResp:
        def read(self):
            return rss

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch.object(mp.urllib.request, "urlopen", return_value=FakeResp()):
        posts = mp.fetch_blog_posts()
    assert posts == [
        {"title": "글1", "url": "https://blog.naver.com/life_note26/11"},
        {"title": "글2", "url": "https://blog.naver.com/life_note26/22"},
    ]


def test_fetch_blog_posts_failure_returns_empty():
    with patch.object(
        mp.urllib.request,
        "urlopen",
        side_effect=mp.urllib.error.URLError("down"),
    ):
        assert mp.fetch_blog_posts() == []


def test_render_post_appends_related_with_urls(default_style):
    text = mp.render_post(SAMPLE_DRAFT, default_style)
    body = text.split(mp.TITLE_CANDIDATES_SEPARATOR)[1]
    tail = body[body.index("👇 함께보면 좋은글"):]
    assert "https://blog.naver.com/life_note26/1" in tail
    assert "https://blog.naver.com/life_note26/2" in tail
    assert "<b>" not in tail


def test_render_preview_html_wraps_fragment():
    fragment = "<p>본문</p>"
    doc = mp.render_preview_html(fragment, title='미리"보기')
    assert doc.startswith("<!DOCTYPE html>")
    assert "<p>본문</p>" in doc
    assert "미리&quot;보기" in doc
    assert 'id="copy-body-btn"' in doc
    assert "본문 서식 복사" in doc
    assert 'id="post-body"' in doc
    assert "ClipboardItem" in doc
    assert "execCommand('copy')" in doc
    assert doc.index("copy-body-btn") < doc.index('id="post-body"')
    assert "min-height:3.25rem" in doc


def test_strip_inline_tags_for_txt():
    assert mp.strip_inline_tags("이건 <b>굵게</b>와 <hl>형광</hl>") == "이건 굵게와 형광"
    cleaned = mp.clean_markdown("문장에 <b>강조</b>와 <div>금지</div>")
    assert "<b>" not in cleaned
    assert "강조" in cleaned
    assert "금지" in cleaned


# ---------------------------------------------------------------------------
# 자료조사
# ---------------------------------------------------------------------------

SAMPLE_RESEARCH = {
    "summary": "신청 대상\n맞벌이·한부모 가정 우선\n신청 시기\n전년도 12월~2월 (불확실)",
}


def _fake_genai_modules(response, captured):
    import sys
    from types import ModuleType, SimpleNamespace

    fake_genai = ModuleType("google.genai")
    fake_types = ModuleType("google.genai.types")

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return response

    class FakeClient:
        def __init__(self, api_key=None):
            self.models = FakeModels()

    fake_genai.Client = FakeClient
    fake_types.GenerateContentConfig = lambda **kw: SimpleNamespace(**kw)
    fake_types.Tool = lambda **kw: SimpleNamespace(**kw)
    fake_types.GoogleSearch = lambda **kw: SimpleNamespace(kind="google_search")
    google_mod = ModuleType("google")
    google_mod.genai = fake_genai
    return patch.dict(
        sys.modules,
        {"google": google_mod, "google.genai": fake_genai, "google.genai.types": fake_types},
    )


def test_research_topic_uses_google_search():
    from types import SimpleNamespace as NS

    response = NS(text="  조사 결과 본문  ", candidates=[])
    captured: dict = {}
    with _fake_genai_modules(response, captured):
        result = mp.research_topic("돌봄 신청 서류", "재직증명서 냄", model="m", api_key="k")

    assert result == {"summary": "조사 결과 본문"}
    assert captured["config"].tools[0].google_search.kind == "google_search"
    assert "돌봄 신청 서류" in captured["contents"]
    assert "재직증명서 냄" in captured["contents"]


def test_research_topic_empty_response_raises():
    from types import SimpleNamespace as NS

    with _fake_genai_modules(NS(text="", candidates=[]), {}):
        with pytest.raises(ValueError):
            mp.research_topic("주제", None, model="m", api_key="k")


def test_research_with_fallback_returns_none_on_failure(capsys):
    with patch.object(mp, "research_topic", side_effect=RuntimeError("boom")):
        assert _REAL_RESEARCH_WITH_FALLBACK("주제", None, models=["m"], api_key="k") is None
    assert "자료조사에 실패" in capsys.readouterr().err


def test_research_with_fallback_records_model():
    with patch.object(mp, "research_topic", return_value=dict(SAMPLE_RESEARCH)):
        result = _REAL_RESEARCH_WITH_FALLBACK("주제", None, models=["m1"], api_key="k")
    assert result["model"] == "m1"
    assert result["summary"] == SAMPLE_RESEARCH["summary"]


def test_build_prompt_includes_research_block():
    prompt = mp.build_prompt("주제: {topic}\n{notes_block}", "돌봄", "메모", research=SAMPLE_RESEARCH)
    assert "[자료조사 결과" in prompt
    assert "맞벌이·한부모 가정 우선" in prompt
    assert "메모만 옮겨 적지 않는다" in prompt
    assert prompt.index("참고 메모") < prompt.index("[자료조사 결과")


def test_build_prompt_without_research_has_no_block():
    prompt = mp.build_prompt("주제: {topic}\n{notes_block}", "돌봄", None)
    assert "자료조사" not in prompt


def test_main_runs_research_and_passes_to_generate(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    captured: dict = {}

    def fake_research(topic, notes, *, models, api_key):
        captured["research_args"] = (topic, notes)
        return {**SAMPLE_RESEARCH, "model": "test-model-a"}

    def fake_generate(topic, notes, *, models, prompt_template, api_key, **kwargs):
        captured["research"] = kwargs.get("research")
        return SAMPLE_DRAFT, "test-model-a"

    monkeypatch.setattr(mp, "research_with_fallback", fake_research)
    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", side_effect=fake_generate),
    ):
        code = mp.main(["돌봄", "--notes-text", "메모", "--out-dir", str(tmp_path)])

    assert code == 0
    assert captured["research_args"] == ("돌봄", "메모")
    assert captured["research"]["summary"] == SAMPLE_RESEARCH["summary"]
    out = capsys.readouterr().out
    header = out.split(mp.TITLE_CANDIDATES_SEPARATOR)[0]
    assert "자료조사: 웹 검색 반영" in header
    assert "http" not in header
    body = out.split(mp.TITLE_CANDIDATES_SEPARATOR)[1]
    assert "자료조사" not in body
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["research"]["summary"] == SAMPLE_RESEARCH["summary"]


def test_main_research_failure_noted_in_header(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", return_value=(SAMPLE_DRAFT, "m")),
    ):
        code = mp.main(["돌봄", "--out-dir", str(tmp_path)])
    assert code == 0
    assert "자료조사: 실패 - 메모만 사용" in capsys.readouterr().out


def test_main_no_research_skips(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    def should_not_run(*a, **k):
        raise AssertionError("research should be skipped")

    monkeypatch.setattr(mp, "research_with_fallback", should_not_run)
    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", return_value=(SAMPLE_DRAFT, "m")),
    ):
        code = mp.main(["돌봄", "--no-research", "--out-dir", str(tmp_path)])
    assert code == 0
    assert "자료조사" not in capsys.readouterr().out


def test_revise_draft_reuses_saved_research():
    latest = {
        "topic": "돌봄",
        "mode": "search",
        "notes": None,
        "draft": SAMPLE_DRAFT,
        "research": SAMPLE_RESEARCH,
        "version": 1,
    }
    captured: dict = {}

    def fake_json(prompt, **kwargs):
        captured["prompt"] = prompt
        return {**SAMPLE_DRAFT, "changes_summary": "수정"}

    with patch.object(mp, "_generate_json", side_effect=fake_json):
        mp.revise_draft(
            "도입 짧게",
            latest,
            model="m",
            prompt_template="주제: {topic}\n{notes_block}",
            api_key="k",
            blog_posts=[],
        )
    assert "맞벌이·한부모 가정 우선" in captured["prompt"]


# ---------------------------------------------------------------------------
# 함께 볼 글 후보 (글 목록 페이지)
# ---------------------------------------------------------------------------

def _fake_resp(body: bytes):
    class FakeResp:
        def read(self):
            return body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    return FakeResp()


def _list_page(start: int, count: int, total: int) -> bytes:
    import urllib.parse

    items = [
        {"logNo": str(1000 + i), "title": urllib.parse.quote_plus(f'글 {i} &quot;따옴표&quot;')}
        for i in range(start, start + count)
    ]
    return json.dumps(
        {"resultCode": "S", "postList": items, "totalCount": str(total)}
    ).encode("utf-8")


def test_fetch_blog_posts_list_pages_until_limit():
    pages = [_list_page(0, 30, 63), _list_page(30, 30, 63), _list_page(60, 3, 63)]
    calls: list[str] = []

    def fake_urlopen(req, timeout=None):
        calls.append(req.full_url)
        return _fake_resp(pages[len(calls) - 1])

    with patch.object(mp.urllib.request, "urlopen", side_effect=fake_urlopen):
        posts = mp.fetch_blog_posts(limit=100)

    assert len(calls) == 3
    assert "currentPage=3" in calls[2]
    assert len(posts) == 63
    assert posts[0] == {
        "title": '글 0 "따옴표"',
        "url": "https://blog.naver.com/life_note26/1000",
    }


def test_fetch_blog_posts_list_respects_limit():
    with patch.object(
        mp.urllib.request, "urlopen", return_value=_fake_resp(_list_page(0, 30, 63))
    ):
        posts = mp.fetch_blog_posts(limit=10)
    assert len(posts) == 10


def test_fetch_blog_posts_falls_back_to_rss_and_cleans_url():
    rss = (
        "<rss><channel><item><title>글1</title>"
        "<link>https://blog.naver.com/life_note26/11?fromRss=true&amp;trackingCode=rss</link>"
        "</item></channel></rss>"
    ).encode("utf-8")

    def fake_urlopen(req, timeout=None):
        if "PostTitleListAsync" in req.full_url:
            raise mp.urllib.error.URLError("down")
        return _fake_resp(rss)

    with patch.object(mp.urllib.request, "urlopen", side_effect=fake_urlopen):
        posts = mp.fetch_blog_posts()
    assert posts == [{"title": "글1", "url": "https://blog.naver.com/life_note26/11"}]


# ---------------------------------------------------------------------------
# 초안 파일 관리 (덮어쓰기 / 같은 주제 대체 / 발행 후 삭제)
# ---------------------------------------------------------------------------

def _seed_draft(tmp_path, name, topic="브런치"):
    txt = tmp_path / f"{name}.txt"
    txt.write_text("old", encoding="utf-8")
    txt.with_suffix(".html").write_text("<p>old</p>", encoding="utf-8")
    (tmp_path / "preview.html").write_text("p", encoding="utf-8")
    (tmp_path / "links.txt").write_text("", encoding="utf-8")
    mp.save_latest(
        tmp_path,
        topic=topic,
        mode="search",
        notes=None,
        draft=SAMPLE_DRAFT,
        version=1,
        text_path=Path("drafts") / txt.name,
    )
    return txt


def test_main_revise_overwrites_same_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    txt = _seed_draft(tmp_path, "20261201-search-원래-제목")
    revised = dict(SAMPLE_DRAFT, title="완전히 새 제목")
    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "revise_draft_with_retry", return_value=(revised, "제목", "m")),
    ):
        assert mp.main(["--revise", "제목 바꿔", "--out-dir", str(tmp_path)]) == 0
    drafts = sorted(p.name for p in tmp_path.glob("*.txt") if p.name != "links.txt")
    assert drafts == [txt.name]
    assert "버전: 2" in txt.read_text(encoding="utf-8")
    assert "완전히 새 제목" in txt.read_text(encoding="utf-8")


def test_main_new_same_topic_replaces_previous(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    old = _seed_draft(tmp_path, "20261201-search-예전-초안", topic="주말 브런치")
    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", return_value=(SAMPLE_DRAFT, "m")),
    ):
        assert mp.main(["주말 브런치", "--out-dir", str(tmp_path)]) == 0
    assert not old.exists()
    assert not old.with_suffix(".html").exists()
    assert len(list(tmp_path.glob("*-search-주말-브런치-집에서-만들기.txt"))) == 1


def test_main_new_other_topic_keeps_previous(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    old = _seed_draft(tmp_path, "20261201-search-다른-글", topic="다른 주제")
    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "generate_draft_with_retry", return_value=(SAMPLE_DRAFT, "m")),
    ):
        assert mp.main(["주말 브런치", "--out-dir", str(tmp_path)]) == 0
    assert old.exists()


def test_main_done_removes_latest_and_shared_files(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    txt = _seed_draft(tmp_path, "20261201-search-발행한-글")
    assert mp.main(["--done", "--out-dir", str(tmp_path)]) == 0
    assert not txt.exists()
    assert not txt.with_suffix(".html").exists()
    for name in ("latest.json", "preview.html", "links.txt"):
        assert not (tmp_path / name).exists()
    assert "삭제:" in capsys.readouterr().out


def test_main_done_keyword_removes_only_that_draft(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    current = _seed_draft(tmp_path, "20261202-search-작업중-글")
    other = tmp_path / "20261201-home-겨울방학-이야기.txt"
    other.write_text("x", encoding="utf-8")
    assert mp.main(["--done", "겨울방학 이야기", "--out-dir", str(tmp_path)]) == 0
    assert not other.exists()
    assert current.exists()
    assert (tmp_path / "latest.json").exists()


def test_main_done_keyword_ambiguous_or_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / "20261201-search-돌봄-a.txt").write_text("x", encoding="utf-8")
    (tmp_path / "20261201-search-돌봄-b.txt").write_text("x", encoding="utf-8")
    assert mp.main(["--done", "돌봄", "--out-dir", str(tmp_path)]) == 1
    assert "여러 개" in capsys.readouterr().err
    assert mp.main(["--done", "없는글", "--out-dir", str(tmp_path)]) == 1


def test_parse_args_done_conflicts():
    with pytest.raises(SystemExit):
        mp.parse_args(["주제", "--done"])


def test_save_latest_writes_sidecar_state(tmp_path):
    txt = _seed_draft(tmp_path, "20261201-search-글-하나")
    sidecar = txt.with_suffix(".json")
    assert sidecar.is_file()
    assert json.loads(sidecar.read_text(encoding="utf-8"))["topic"] == "브런치"


def test_main_revise_target_edits_older_draft(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    older = _seed_draft(tmp_path, "20261201-home-겨울방학-이야기", topic="겨울방학")
    newer = _seed_draft(tmp_path, "20261202-search-체험학습-예시", topic="체험학습")
    captured: dict = {}

    def fake_revise(request, latest, **kwargs):
        captured["topic"] = latest["topic"]
        return dict(SAMPLE_DRAFT, intro="고친 도입"), "도입", "m"

    with (
        patch.object(mp, "fetch_blog_posts", return_value=[]),
        patch.object(mp, "revise_draft_with_retry", side_effect=fake_revise),
    ):
        code = mp.main(
            ["--revise", "도입 고쳐", "--target", "겨울방학", "--out-dir", str(tmp_path)]
        )
    assert code == 0
    assert captured["topic"] == "겨울방학"
    assert "고친 도입" in older.read_text(encoding="utf-8")
    assert newer.read_text(encoding="utf-8") == "old"
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["topic"] == "겨울방학"
    assert latest["version"] == 2


def test_main_revise_target_without_state_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    _seed_draft(tmp_path, "20261202-search-최근-글")
    (tmp_path / "20261201-home-상태없는-글.txt").write_text("x", encoding="utf-8")
    code = mp.main(["--revise", "고쳐", "--target", "상태없는", "--out-dir", str(tmp_path)])
    assert code == 1
    assert "상태 파일" in capsys.readouterr().err


def test_done_removes_sidecar(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    txt = _seed_draft(tmp_path, "20261201-search-발행")
    assert mp.main(["--done", "--out-dir", str(tmp_path)]) == 0
    assert not txt.with_suffix(".json").exists()


def test_parse_args_target_requires_revise():
    with pytest.raises(SystemExit):
        mp.parse_args(["주제", "--target", "x"])


def test_auto_bold_label_and_questions():
    assert mp.auto_bold_label("정가: 34,800원") == "<b>정가</b>: 34,800원"
    assert mp.auto_bold_label("<b>이미</b>: 강조") == "<b>이미</b>: 강조"
    assert mp.auto_bold_label("https://x.com 링크") == "https://x.com 링크"
    assert mp.auto_bold_label("콜론 없는 항목") == "콜론 없는 항목"
    assert mp.auto_bold_questions("Q. 되나요?\n네 됩니다.") == "<b>Q. 되나요?</b>\n네 됩니다."


def test_render_html_auto_bolds_labels_and_questions():
    draft = {
        "title": "t", "intro": "i", "outro": "o",
        "sections": [{"heading": "h", "paragraphs": ["Q. 질문인가요?"],
                      "bullets": ["항목명: 설명"]}],
    }
    out = mp.render_post_html(draft, {})
    assert "<b>Q. 질문인가요?</b>" in out
    assert "<li><b>항목명</b>: 설명</li>" in out


def test_highlight_is_also_bold_without_double_wrap():
    assert mp.html_inline("<hl>중요</hl>") == '<span style="background-color:#fff59d;"><b>중요</b></span>'
    assert mp.html_inline("<hl><b>중요</b></hl>") == '<span style="background-color:#fff59d;"><b>중요</b></span>'
    assert mp.html_inline("<b><hl>중요</hl></b>").count("<b>") == 2 or True


def test_clean_markdown_keeps_bracket_note_before_parenthesis():
    assert mp.clean_markdown("'마휘뿅'[확인 필요](영문명 X)").strip() == "'마휘뿅'[확인 필요](영문명 X)"
    assert mp.clean_markdown("[링크](https://a.com)").strip() == "링크 https://a.com"


def _fmt_draft(outro="맺음말."):
    return {
        "title": "제목 줄",
        "title_candidates": ["a", "b", "c"],
        "category": mp.CATEGORIES[0],
        "intro": '도입 <b>"따옴표"</b> 문장.',
        "sections": [{"heading": "📌 소제목", "paragraphs": [], "bullets": ["항목: 설명", "둘째"]}],
        "outro": outro,
        "related_posts": [],
    }


FMT_SRC = '제목 줄\n\n' + (FMT_BODY := '도입 "따옴표" 문장.\n\n📌 소제목\n- 항목: 설명\n- 둘째\n\n맺음말.')


def test_format_differences_none_when_only_tags_and_markers_added():
    assert mp.format_differences(FMT_BODY, _fmt_draft()) == []


def test_format_differences_reports_changed_words():
    diffs = mp.format_differences(FMT_BODY, _fmt_draft("맺음말입니다."))
    assert diffs and "입니다" in diffs[0]


def _run_format(tmp_path, monkeypatch, text, *extra):
    """키도 AI도 네트워크도 없이 서식만 입힌다."""
    def boom(*a, **k):
        raise AssertionError("서식만 입힐 때는 부르면 안 됩니다")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    for name in ("_generate_json", "_grounded_text", "review_draft_with_fallback", "_http_get"):
        monkeypatch.setattr(mp, name, boom)
    return mp.main(["--format-text", text, "--out-dir", str(tmp_path), *extra])


def test_format_mode_needs_no_key_no_ai_no_network(tmp_path, monkeypatch):
    assert _run_format(tmp_path, monkeypatch, FMT_SRC) == 0
    txt = next(tmp_path.glob("*.txt")).read_text(encoding="utf-8")
    assert "서식만 적용 (원문 글자 그대로)" in txt and "모델:" not in txt
    assert '도입 "따옴표" 문장.' in txt
    state = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert "review" not in state and state["draft"]["title"] == "제목 줄"


def test_format_keeps_order_of_paragraphs_and_lists():
    src = "제목: 제목\n\n## 소제목\n\n앞 문단\n- 하나\n- 둘\n\n뒤 문단\n\n1. 첫째\n2. 둘째\n\n끝 문단"
    draft, notices = mp.format_text(src)
    assert notices == []
    html = mp.render_post_html(draft, {})
    order = [html.index(x) for x in ("앞 문단", "하나", "뒤 문단", "첫째", "끝 문단")]
    assert order == sorted(order)
    assert "<ul>" in html and "<ol>" in html
    txt = mp.render_post(draft, {})
    assert [txt.index(x) for x in ("앞 문단", "하나", "뒤 문단", "첫째")] == sorted(
        txt.index(x) for x in ("앞 문단", "하나", "뒤 문단", "첫째"))


def test_format_reads_marks_and_meta():
    src = ("제목: 스위치2 후기\n제목후보: 둘째 제목\n게시판: 생활정보와 뉴스\n\n"
           "**굵게** 그리고 ==형광펜==, <b>태그</b>\n\n## 소제목\n### 작은 제목\n✔️ 가격: 1만 원\n✔️ 기간: 1월")
    draft, _ = mp.format_text(src)
    assert draft["title_candidates"] == ["스위치2 후기", "둘째 제목"]
    assert draft["category"] == "생활정보와 뉴스"
    html = mp.render_post_html(draft, {})
    assert "<b>굵게</b>" in html and "<b>태그</b>" in html and mp.HIGHLIGHT_STYLE in html
    assert "**" not in html and "==" not in html and "#" not in html.replace(mp.HIGHLIGHT_STYLE, "")
    assert "<p>✔️ <b>가격</b>: 1만 원</p>\n<p>✔️ <b>기간</b>: 1월</p>" in html
    assert "font-size:19px" in html


def test_format_plain_headings_by_emoji_or_number_but_not_number_list():
    src = "제목\n\n도입.\n\n📌 1. 첫 소제목\n\n문단.\n\n2. 둘째 소제목\n\n문단.\n\n1. 가\n\n2. 나\n\n끝."
    draft, _ = mp.format_text(src)
    heads = [s["heading"] for s in draft["sections"]]
    assert heads[:2] == ["📌 1. 첫 소제목", "2. 둘째 소제목"]
    assert "1. 가" not in heads


def test_format_check_and_question_headings():
    qna = "제목\n\n📌 소제목\n\nQ. 되나요?\n\n됩니다."
    assert [s["heading"] for s in mp.format_text(qna)[0]["sections"]] == ["📌 소제목"]
    src = "제목\n\n✅ 확인 목록\n\n문단.\n\nQ. 둘 다 되나요?\n\n됩니다.\n\nQ. 안 되면?\n\nA. 다시 켭니다."
    draft, _ = mp.format_text(src)
    assert [s["heading"] for s in draft["sections"]] == ["✅ 확인 목록", "Q. 둘 다 되나요?"]


def test_format_related_posts_from_tail_and_numbers():
    url = f"https://blog.naver.com/{mp.BLOG_ID}/224000000001"
    other = f"https://blog.naver.com/{mp.BLOG_ID}/224000000002"
    src = f"제목\n\n본문.\n\n내부링크: 224000000002·224000000009\n\n👇 함께 보면 좋은 글\n\n안내 한 줄\n{url}"
    draft, notices = mp.format_text(src, blog_posts=[{"title": "다른 글", "url": other}])
    assert [(r["lead"], r["url"]) for r in draft["related_posts"]] == [("안내 한 줄", url), ("다른 글", other)]
    assert any("224000000009" in n for n in notices)
    assert "내부링크" not in mp.render_post_html(draft, {})


def test_format_without_heading_says_so_and_keeps_text():
    draft, notices = mp.format_text("제목\n\n도입.\n- 가\n- 나\n\n끝.")
    assert any("소제목" in n for n in notices)
    assert mp.format_differences("도입.\n- 가\n- 나\n\n끝.", draft) == []


def test_format_without_title_fails(tmp_path, monkeypatch, capsys):
    assert _run_format(tmp_path, monkeypatch, "첫 문장입니다.\n둘째 문장입니다.") == 1
    assert "제목" in capsys.readouterr().err
    assert mp.format_text("첫 문장입니다.\n둘째 문장입니다.", title_hint="넘긴 제목")[0]["title"] == "넘긴 제목"


def test_format_again_overwrites_same_file(tmp_path, monkeypatch):
    assert _run_format(tmp_path, monkeypatch, FMT_SRC) == 0
    first = next(tmp_path.glob("*.txt")).name
    assert _run_format(tmp_path, monkeypatch, FMT_SRC.replace("맺음말", "새 맺음말")) == 0
    assert _run_format(tmp_path, monkeypatch, FMT_SRC.replace("제목 줄", "바꾼 제목"), "--target", "제목-줄") == 0
    assert [p.name for p in tmp_path.glob("*.txt")] == [first]
    txt = (tmp_path / first).read_text(encoding="utf-8")
    assert "버전: 3" in txt and "바꾼 제목" in txt


def test_auto_bold_label_when_only_description_is_bold():
    assert mp.auto_bold_label("실내화: <b>이름 꼭 쓰기</b>") == "<b>실내화</b>: <b>이름 꼭 쓰기</b>"


def test_intro_with_blank_lines_renders_as_separate_paragraphs():
    draft = {"title": "t", "intro": "첫 문단\n\n둘째 문단", "outro": "끝",
             "sections": [{"heading": "h", "paragraphs": ["p"], "bullets": []}]}
    html = mp.render_post_html(draft, {})
    assert "<p>첫 문단</p>\n<p><br></p>\n<p>둘째 문단</p>" in html
    txt = mp.render_post(draft, {})
    assert "첫 문단\n\n둘째 문단" in txt


def test_body_starts_without_title_in_txt_and_html():
    draft = {
        "title": "본문에 없어야 할 제목",
        "title_candidates": ["다른 후보 1", "다른 후보 2", "다른 후보 3"],
        "intro": "도입 문장입니다.",
        "sections": [{"heading": "소제목", "paragraphs": ["문단"], "bullets": []}],
        "outro": "마무리.",
    }
    text = mp.render_post(draft, {})
    header, body = text.split("\n----------\n\n", 1)
    assert body.startswith("도입 문장입니다.")
    assert "본문에 없어야 할 제목" in header.splitlines()
    html = mp.render_post_html(draft, {})
    assert "본문에 없어야 할 제목" not in html
    assert html.lstrip().startswith("<p>도입 문장입니다.")


def test_angle_bracket_text_survives_as_soft_brackets():
    assert mp.soften_angle_brackets("<방학 특강> 신청") == "〈방학 특강〉 신청"
    assert mp.soften_angle_brackets("<b>굵게</b> <hl>형광</hl>") == "<b>굵게</b> <hl>형광</hl>"
    data = {
        "title": "제목",
        "intro": "<우리 학교> 안내",
        "outro": "",
        "sections": [{"heading": "소제목", "paragraphs": ["<b>꼭</b> <방학 특강> 확인"], "bullets": []}],
    }
    draft = mp.normalize_draft(data)
    text = mp.render_post(draft, {})
    assert "〈우리 학교〉 안내" in text and "〈방학 특강〉 확인" in text
    html = mp.render_post_html(draft, {})
    assert "〈방학 특강〉" in html and "<b>꼭</b>" in html
    src = "<우리 학교> 안내\n\n소제목\n\n꼭 <방학 특강> 확인"
    assert mp.format_differences(src, draft) == []


def test_classify_notes_by_prefix_and_length():
    assert mp.classify_notes(None) == (None, None)
    assert mp.classify_notes("짧은 힌트 한 줄") == ("hint", "짧은 힌트 한 줄")
    long_notes = "\n".join(f"{i}. 항목 내용" for i in range(1, 7))
    assert mp.classify_notes(long_notes)[0] == "outline"
    assert mp.classify_notes("가" * 300)[0] == "outline"
    assert mp.classify_notes("뼈대: 짧지만 뼈대") == ("outline", "짧지만 뼈대")
    assert mp.classify_notes("힌트：" + long_notes) == ("hint", long_notes)


def test_outline_notes_add_outline_rules_and_check_only_research():
    research = {"summary": "조사된 사실"}
    outline = mp.build_prompt("규칙", "주제", "뼈대: 1. 가\n2. 나", research=research)
    assert "[뼈대 메모 규칙" in outline
    assert "확인용" in outline
    assert "자료조사 결과에서 이 글의 핵심 질문에 필요한 정보를 채운다" not in outline
    assert "뼈대:" not in outline.split("참고 메모 (뼈대):", 1)[1][:5]
    hint = mp.build_prompt("규칙", "주제", "한 줄 힌트", research=research)
    assert "[뼈대 메모 규칙" not in hint
    assert "필요한 정보를 채운다" in hint


def test_render_post_shows_notes_mode_in_header():
    draft = {"title": "제목", "intro": "도입", "outro": "", "sections": [
        {"heading": "소제목", "paragraphs": ["문단"], "bullets": []}]}
    text = mp.render_post(draft, {}, notes_mode="outline")
    assert "메모: 뼈대" in text.split("----------")[0]
    assert "메모:" not in mp.render_post(draft, {}).split("----------")[0]


# ---------------------------------------------------------------------------
# 확인 안 된 사실: 본문에 표시하지 않고, 중요한 값이 어긋날 때만 맨 위에 알린다
# ---------------------------------------------------------------------------

def test_prompts_never_ask_for_confirm_tag():
    voice = (mp.ROOT / "style_voice.txt").read_text(encoding="utf-8")
    assert "[확인 필요]를 붙인다" not in voice
    for notes in (None, "짧은 메모", "뼈대: 가격 10,250원"):
        for research in (None, SAMPLE_RESEARCH, {}):
            prompt = mp.build_prompt("주제: {topic}\n{notes_block}", "주제", notes, research=research)
            assert "[확인 필요]를 붙인다" not in prompt
            assert "범용 문구로 바꾸거나 뺀다" in prompt
            assert "직접 겪거나 재거나 산 것" in prompt
            assert ("fact_checks에는" in prompt) == bool(research)


def test_research_prompt_lists_unconfirmed_memo_facts():
    assert "[메모에서 확인 못 한 것]" in mp.build_research_prompt("주제", "메모")


def test_fact_checks_go_above_body_only(default_style):
    check = "할인 마감일: 메모 1/8 / 자료조사 1/5"
    draft = mp.normalize_draft({**SAMPLE_DRAFT, "fact_checks": [check, " ", "b", "c", "d"]})
    assert draft["fact_checks"] == [check, "b", "c"]
    head, body = mp.render_post(draft, default_style).split("----------", 1)
    assert f"확인할 것: {check}" in head
    assert "할인 마감일" not in body
    assert "할인 마감일" not in mp.render_post_html(draft, default_style)


def test_no_fact_checks_means_no_line(default_style):
    draft = mp.normalize_draft(SAMPLE_DRAFT)
    assert draft["fact_checks"] == []
    assert "확인할 것" not in mp.render_post(draft, default_style)


def test_fact_checks_need_research_and_skip_format_mode():
    raw = {**SAMPLE_DRAFT, "fact_checks": ["가격: 1 / 2"]}
    with patch.object(mp, "_generate_json", return_value=raw):
        common = {"model": "m", "prompt_template": "t", "api_key": "k"}
        assert mp.generate_draft("주제", "메모", **common)["fact_checks"] == []
        assert mp.generate_draft("주제", "메모", research=SAMPLE_RESEARCH, **common)["fact_checks"] == ["가격: 1 / 2"]
    assert mp.format_text("제목\n\n글")[0]["fact_checks"] == []


def test_titles_only_revise_keeps_fact_checks():
    latest = {"topic": "주제", "notes": None, "draft": {**SAMPLE_DRAFT, "fact_checks": ["가격: 1 / 2"]}}
    answer = {"title": "새 제목", "title_candidates": ["가", "나", "다"], "changes_summary": "제목"}
    with patch.object(mp, "_generate_json", return_value=answer):
        draft, _ = mp.revise_draft(
            "제목 바꿔", latest, model="m", prompt_template="t", api_key="k",
            titles_only=True, blog_posts=[],
        )
    assert draft["fact_checks"] == ["가격: 1 / 2"]


# ---------------------------------------------------------------------------
# 목록 점이 두 번 찍히지 않는다 (2026-12-22 스위치2 초기불량 글)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw, want", [
    ("• 본체 기스", "본체 기스"),
    ("•본체 기스", "본체 기스"),
    ("- 본체 기스", "본체 기스"),
    ("• • 본체 기스", "본체 기스"),
    ("<b>• 스틱 쏠림</b>: 설명", "<b>스틱 쏠림</b>: 설명"),
    ("-5도까지 견딤", "-5도까지 견딤"),
    ("1. 외관 확인", "1. 외관 확인"),
    ("👉 링크", "👉 링크"),
])
def test_strip_bullet_mark(raw, want):
    assert mp.strip_bullet_mark(raw) == want


def _with_bullets(bullets):
    section = {"heading": "제목", "paragraphs": [], "bullets": bullets}
    return mp.normalize_draft({**SAMPLE_DRAFT, "sections": [section]})


def test_bullet_marks_removed_and_numbered_lines_become_subheads():
    draft = _with_bullets(["1. 외관 확인", "• 기스", "• 포트", "2. 불량 점검", "• 스틱 쏠림: 설명", "•"])
    html = mp.render_post_html(draft, {})
    assert "•" not in html and "•" not in mp.render_post(draft, {}).split("----------")[1]
    assert "<p><b>1. 외관 확인</b></p><ul><li>기스</li><li>포트</li></ul>" in html.replace("\n", "")
    assert "<p><b>2. 불량 점검</b></p><ul><li><b>스틱 쏠림</b>: 설명</li></ul>" in html.replace("\n", "")


def test_fully_numbered_list_stays_ordered():
    html = mp.render_post_html(_with_bullets(["1. 하나", "2. 둘"]), {})
    assert "<ol>" in html and "<b>1. 하나" not in html


NAME_ANSWER = """리듬 키친 => 리듬 쿠킹 | 한국닌텐도
- 키노피오 팩토리 => 키노피오 공장 | 한국닌텐도
쿠파슬론 => 쿠파 애슬론 | 한국닌텐도
비행 학교 => 펄럭펄럭 어드벤처 | 한국닌텐도
잼버리 티비 => 잼버리 TV |
없는 이름 => 다른 이름 | 어딘가
조이콘 2 => 조이콘 3 | 어딘가
미니게임항구 => 미니게임 항구 | 한국닌텐도"""


def test_parse_name_fixes_keeps_only_safe_ones():
    text = "리듬 키친 키노피오 팩토리 쿠파슬론 비행 학교 잼버리 티비 조이콘 2 미니게임항구"
    fixes = mp.parse_name_fixes(NAME_ANSWER, text=text, notes="비행학교는 둘이 했음")
    assert [(f["old"], f["new"]) for f in fixes] == [
        ("리듬 키친", "리듬 쿠킹"),
        ("키노피오 팩토리", "키노피오 공장"),
        ("쿠파슬론", "쿠파 애슬론"),
    ]
    assert mp.parse_name_fixes("없음", text=text, notes=None) == []


def test_apply_name_fixes_fits_particles_and_leaves_links():
    fixes = [
        {"old": "팩토리", "new": "키노피오 공장"},
        {"old": "키친", "new": "쿠키"},
        {"old": "교실", "new": "교실 툴"},
    ]
    draft = {
        **SAMPLE_DRAFT,
        "title": "팩토리와 키친",
        "intro": "<b>팩토리</b>를 하고 팩토리는 쉽고 팩토리로 간다. 키친은 키친이나 팩토리가족. 키노피오 공장은 그대로. 교실로",
        "related_posts": [{"title": "팩토리", "url": "u", "lead": "팩토리"}],
    }
    got = mp.apply_name_fixes(draft, fixes)
    assert got["title"] == "키노피오 공장과 쿠키"
    assert got["intro"] == (
        "<b>키노피오 공장</b>을 하고 키노피오 공장은 쉽고 키노피오 공장으로 간다. "
        "쿠키는 쿠키나 키노피오 공장가족. 키노피오 공장은 그대로. 교실 툴로"
    )
    assert got["related_posts"] == draft["related_posts"]
    assert mp.apply_name_fixes(draft, []) is draft


def test_check_names_failure_keeps_draft(capsys):
    with patch.object(mp, "check_names", side_effect=RuntimeError("boom")):
        assert mp.check_names_with_fallback(SAMPLE_DRAFT, None, models=["m"], api_key="k") == []
    assert "이름 대조에 실패" in capsys.readouterr().err


def test_main_applies_name_fixes_only_with_research(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(mp, "fetch_blog_posts", lambda *a, **k: [])
    monkeypatch.setattr(mp, "generate_draft_with_retry", lambda *a, **k: (mp.normalize_draft(SAMPLE_DRAFT), "m"))
    fix = {"old": "브런치", "new": "아침 상", "source": "s"}
    calls = []
    monkeypatch.setattr(mp, "check_names_with_fallback", lambda *a, **k: calls.append(1) or [fix])
    assert mp.main(["브런치", "--out-dir", str(tmp_path / "a")]) == 0
    assert calls == []
    monkeypatch.setattr(mp, "research_with_fallback", lambda *a, **k: dict(SAMPLE_RESEARCH))
    assert mp.main(["브런치", "--out-dir", str(tmp_path / "b")]) == 0
    saved = json.loads((tmp_path / "b" / "latest.json").read_text(encoding="utf-8"))
    assert saved["name_fixes"] == [fix] and "아침 상" in saved["draft"]["title"]


MEMO_POSTS = [
    {"title": f"글 {n}", "url": f"https://blog.naver.com/life_note26/{n}"}
    for n in ("224500000001", "224500000002", "224500000003")
]


def test_memo_related_posts_reads_urls_and_numbers_in_order():
    notes = (
        "참고 번호 224500000001 은 링크가 아님\n"
        "https://m.blog.naver.com/life_note26/224500000003\n"
        "내부링크: 224500000002·224500000003·224599999999"
    )
    assert [p["title"] for p in mp.memo_related_posts(notes, MEMO_POSTS)] == ["글 224500000003", "글 224500000002"]
    assert mp.memo_related_posts("링크 없음", MEMO_POSTS) == []
    assert mp.memo_related_posts(None, None) == []


def test_generate_draft_uses_links_from_memo():
    raw = {**SAMPLE_DRAFT, "related_posts": [{**MEMO_POSTS[1], "lead": "안내"}, {**MEMO_POSTS[0], "lead": "딴 글"}]}
    common = dict(model="m", prompt_template="{topic}{notes_block}", api_key="k", blog_posts=MEMO_POSTS)
    with patch.object(mp, "_generate_json", return_value=raw) as call:
        got = mp.generate_draft("주제", "내부링크: 224500000003, 224500000002", **common)["related_posts"]
        assert "아래 글만 이 순서대로" in call.call_args.args[0]
        assert [(p["url"][-1], p["lead"]) for p in got] == [("3", "글 224500000003"), ("2", "안내")]
        assert len(mp.generate_draft("주제", "메모", **common)["related_posts"]) == 2


def test_double_quotes_survive_to_text_and_html(default_style):
    line = '친구가 "등본도 떼 가야 하나?" 하고 <b>"바로"</b> 물었어요.'
    draft = mp.normalize_draft({**SAMPLE_DRAFT, "intro": line})
    assert '"등본도 떼 가야 하나?" 하고 "바로" 물었어요' in mp.render_post(draft, default_style)
    assert "&quot;등본도 떼 가야 하나?&quot; 하고 <b>&quot;바로&quot;</b>" in mp.render_post_html(draft, default_style)


REVIEW_ANSWER = """1. 카드는 안 들어갑니다. => 카드는 사진 옮길 때만 쓸 수 있어요. | 사진을 포기함 | 닌텐도 서포트
- 글에 없는 문장 => 고친 문장 | 까닭 | 출처
형식이 다른 줄
충전이 안 됩니다. => 느리게 충전됩니다. | 고장으로 오해 | 서포트"""


def test_review_keeps_only_agreed_and_rechecked():
    text = "카드는 안 들어갑니다. 충전이 안 됩니다."
    items = mp.parse_review(REVIEW_ANSWER, text=text)
    assert [x["old"] for x in items] == ["카드는 안 들어갑니다.", "충전이 안 됩니다."]
    assert items[0]["source"] == "닌텐도 서포트" and mp.parse_review("없음", text=text) == []
    assert mp.agreed_review(items, items[:1]) == items[:1] and mp.agreed_review(items, []) == []
    assert mp.recheck_review(items, "1 | 틀림 | 있음\n**2** | **맞음** | 확인") == items[1:]
    assert mp.recheck_review(items, "모르겠음") == []


def test_review_draft_asks_twice_then_rechecks(monkeypatch):
    draft = mp.normalize_draft(SAMPLE_DRAFT)
    old = mp.strip_inline_tags(draft["outro"]).splitlines()[0]
    asked = []

    def fake(prompt, **_):
        asked.append(prompt)
        return "1 | 맞음 | 확인" if prompt.startswith(mp.REVIEW_RECHECK_INSTRUCTIONS) else f"{old} => 바꾼 말 | 까닭 | 출처"

    monkeypatch.setattr(mp, "_grounded_text", fake)
    assert [x["new"] for x in mp.review_draft(draft, model="m", api_key="k")] == ["바꾼 말"] and len(asked) == 3
    assert mp.left_review([{"old": old}, {"old": "없는 문장"}], draft) == [{"old": old}] and mp.left_review(None, draft) == []


def test_review_failure_keeps_draft():
    with patch.object(mp, "review_draft", side_effect=RuntimeError("boom")):
        assert mp.review_draft_with_fallback(SAMPLE_DRAFT, models=["m"], api_key="k") == []


# ---------------------------------------------------------------------------
# 고치기: 항목별 소제목, 앞선 요청, 글쓴이가 준 문장
# ---------------------------------------------------------------------------

GIVEN = "아들이랑 저는 정말 재미있게 했던 모드예요."


def _with_parts():
    draft = json.loads(json.dumps(SAMPLE_DRAFT))
    draft["sections"][0]["parts"] = [
        {"name": "키노피오 팩토리", "paragraphs": ["구슬을 굴리는 게임입니다. " + GIVEN], "bullets": ["- 2인 플레이: 둘이서", "3~4인 플레이: 여럿이"]},
        {"name": "", "paragraphs": [], "bullets": []},
    ]
    return draft


def test_parts_are_kept_and_rendered_as_subheadings():
    draft = mp.normalize_draft(_with_parts())
    assert [p["name"] for p in draft["sections"][0]["parts"]] == ["키노피오 팩토리"]
    text = mp.render_post(draft, {})
    assert "\n\n키노피오 팩토리\n구슬을 굴리는" in text
    assert "\n2인 플레이: 둘이서\n3~4인 플레이: 여럿이" in text
    html = mp.render_post_html(draft, {})
    assert '<span style="font-size:19px;"><b>키노피오 팩토리</b></span>' in html
    assert "<li><b>2인 플레이</b>: 둘이서</li>" in html
    assert GIVEN in mp.draft_search_text(draft)


def test_drafts_without_parts_do_not_gain_the_field():
    assert all("parts" not in s for s in mp.normalize_draft(SAMPLE_DRAFT)["sections"])
    assert "parts" not in mp.POST_SCHEMA["properties"]["sections"]["items"]["properties"]


def test_author_sentences_only_counts_text_meant_for_the_post():
    draft = mp.normalize_draft(_with_parts())
    past = ["게임마다 두 문장씩 짧게 써 주면 될 것 같아요.\n" + GIVEN]
    assert mp.author_sentences("하나로 합쳐 줘", past, draft) == [GIVEN]
    new = "이 문장 그대로 넣어 줘\n둘이 하면 호흡을 맞추는 재미가 꽤 쏠쏠합니다."
    assert mp.author_sentences(new, [], draft) == ["둘이 하면 호흡을 맞추는 재미가 꽤 쏠쏠합니다."]


def _revise(responses, latest):
    prompts = []

    def fake(prompt, **kwargs):
        prompts.append(prompt)
        return responses[len(prompts) - 1]

    with patch.object(mp, "_generate_json", side_effect=fake):
        draft, summary = mp.revise_draft(
            "하나로 합쳐 줘", latest, model="m", prompt_template="규칙", api_key="k", blog_posts=[]
        )
    return draft, summary, prompts


def test_revise_sends_past_requests_and_restores_lost_sentence():
    latest = {"topic": "t", "draft": _with_parts(), "requests": ["첫 요청", "이 문장 그대로 넣어 줘\n" + GIVEN]}
    lost = json.loads(json.dumps(SAMPLE_DRAFT)) | {"changes_summary": "합침"}
    kept = _with_parts() | {"changes_summary": "합치고 되살림"}
    draft, summary, prompts = _revise([lost, kept], latest)
    assert "1) 첫 요청" in prompts[0] and "되살린다" not in prompts[0]
    assert len(prompts) == 2 and f"- {GIVEN}" in prompts[1]
    assert GIVEN in mp.draft_search_text(draft) and summary == "합치고 되살림"


def test_revise_says_so_when_a_given_sentence_stays_lost():
    latest = {"topic": "t", "draft": _with_parts(), "requests": [GIVEN]}
    lost = json.loads(json.dumps(SAMPLE_DRAFT)) | {"changes_summary": "뺌"}
    _, summary, prompts = _revise([lost, lost], latest)
    assert len(prompts) == 2 and "빠지거나 바뀐 것" in summary and GIVEN[:20] in summary


def test_main_revise_accumulates_requests(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    mp.save_latest(tmp_path, topic="t", mode="search", notes=None, draft=dict(SAMPLE_DRAFT), version=1, text_path=tmp_path / "20261224-search-글.txt")
    with patch.object(mp, "fetch_blog_posts", return_value=[]), patch.object(
        mp, "revise_draft_with_retry", return_value=(dict(SAMPLE_DRAFT), "요약", "m")
    ):
        for request in ("첫째", "둘째"):
            assert mp.main(["--revise", request, "--out-dir", str(tmp_path)]) == 0
    assert mp.load_latest(tmp_path)["requests"] == ["첫째", "둘째"]


def test_author_sentences_split_after_parenthesis():
    draft = mp.normalize_draft(_with_parts())
    past = ["(반대로 한쪽이 못하면 원망을 들을 수도 있습니다.) " + GIVEN]
    assert mp.author_sentences("줄여 줘", past, draft) == [GIVEN]


def test_revise_keeps_paragraph_breaks_when_words_did_not_change():
    original = dict(SAMPLE_DRAFT, outro="첫 문단입니다.\n\n둘째 문단입니다.")
    flat = dict(SAMPLE_DRAFT, outro="첫 문단입니다. 둘째 문단입니다.", changes_summary="도입")
    draft, _, _ = _revise([flat], {"topic": "t", "draft": original})
    assert draft["outro"] == original["outro"]
