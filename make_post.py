#!/usr/bin/env python3
"""네이버 블로그 초안 생성기.

주제(와 선택적 메모)를 Gemini로 JSON 초안으로 받고,
style.yaml 규칙으로 스마트에디터용 일반 텍스트를 만듭니다.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import yaml

# ---------------------------------------------------------------------------
# 경로 / 스키마
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
MODES = ("search", "home")
DEFAULT_MODE = "search"
BLOG_ID = "life_note26"
BLOG_RSS_URL = f"https://rss.blog.naver.com/{BLOG_ID}.xml"
BLOG_LIST_URL = "https://blog.naver.com/PostTitleListAsync.naver"
BLOG_POST_LIMIT = 100
RELATED_SECTION_TITLE = "👇 함께보면 좋은글"
LINKS_TXT_NAME = "links.txt"
PREVIEW_HTML_NAME = "preview.html"
HIGHLIGHT_STYLE = "background-color:#fff59d;"
HTML_BLANK = "<p><br></p>"
BOARD_PREFIX = "게시판:"
MODEL_PREFIX = "모델:"
CATEGORIES = (
    "워킹맘의 초등육아",
    "게임기획자의 게임육아",
    "생활정보와 뉴스",
)

# 오류 분류 (모델 폴백 / 동일 모델 재시도)
_ERROR_FALLBACK = "fallback"
_ERROR_DEPRECATED = "deprecated"
_ERROR_RETRY_SAME = "retry_same"
_ERROR_FATAL = "fatal"

EMPHASIS_DESCRIPTION = (
    "본문 강조는 <b>...</b>(굵게)와 <hl>...</hl>(형광펜)만 사용. "
    "다른 HTML·마크다운 금지."
)
STRING_WITH_EMPHASIS: dict[str, Any] = {
    "type": "STRING",
    "description": EMPHASIS_DESCRIPTION,
}

POST_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "required": [
        "title",
        "title_candidates",
        "category",
        "intro",
        "sections",
        "outro",
        "related_posts",
    ],
    "properties": {
        "title": {"type": "STRING"},
        "title_candidates": {
            "type": "ARRAY",
            "description": "제목 규칙을 따른 제목 후보 3개",
            "items": {"type": "STRING"},
            "minItems": 3,
            "maxItems": 3,
        },
        "category": {
            "type": "STRING",
            "description": "네이버 블로그 게시판 분류",
            "enum": list(CATEGORIES),
        },
        "intro": STRING_WITH_EMPHASIS,
        "sections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["heading", "paragraphs", "bullets"],
                "properties": {
                    "heading": STRING_WITH_EMPHASIS,
                    "paragraphs": {
                        "type": "ARRAY",
                        "items": STRING_WITH_EMPHASIS,
                    },
                    "bullets": {
                        "type": "ARRAY",
                        "items": STRING_WITH_EMPHASIS,
                    },
                },
            },
        },
        "outro": STRING_WITH_EMPHASIS,
        "related_posts": {
            "type": "ARRAY",
            "description": (
                "함께 보면 좋은 글 1~2개. 제공된 블로그 글 목록의 title/url만 사용하고 "
                "lead에 한 줄 소개를 넣는다. 목록이 없으면 빈 배열."
            ),
            "items": {
                "type": "OBJECT",
                "required": ["title", "url", "lead"],
                "properties": {
                    "title": {"type": "STRING"},
                    "url": {"type": "STRING"},
                    "lead": {
                        "type": "STRING",
                        "description": "함께 볼 글 소개 한 줄",
                    },
                },
            },
            "minItems": 0,
            "maxItems": 2,
        },
        "fact_checks": {
            "type": "ARRAY",
            "description": (
                "메모와 자료조사가 서로 다른 가격·마감일·신청 자격·서류·건강 정보만. "
                "한 줄에 하나씩 '무엇: 메모 값 / 자료조사 값'. 없으면 빈 배열."
            ),
            "items": {"type": "STRING"},
            "minItems": 0,
            "maxItems": 3,
        },
    },
}

PARTS_SCHEMA: dict[str, Any] = {
    "type": "ARRAY",
    "description": (
        "섹션 안에서 게임·장소·상품마다 작은 소제목을 두는 묶음. name은 항목 이름만 한 줄, "
        "paragraphs는 그 항목 소개, bullets는 그 아래 목록. 필요 없으면 빈 배열."
    ),
    "items": {
        "type": "OBJECT",
        "required": ["name", "paragraphs", "bullets"],
        "properties": {
            "name": {"type": "STRING"},
            "paragraphs": {"type": "ARRAY", "items": STRING_WITH_EMPHASIS},
            "bullets": {"type": "ARRAY", "items": STRING_WITH_EMPHASIS},
        },
    },
}


def _revise_properties() -> dict[str, Any]:
    """새 초안과 같은 필드에, 섹션마다 작은 소제목 묶음(parts)을 더한 것."""
    props = copy.deepcopy(POST_SCHEMA["properties"])
    props["sections"]["items"]["properties"]["parts"] = PARTS_SCHEMA
    return props


REVISE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "required": [
        "title",
        "title_candidates",
        "intro",
        "sections",
        "outro",
        "changes_summary",
    ],
    "properties": {
        **_revise_properties(),
        "changes_summary": {
            "type": "STRING",
            "description": "이번에 바뀐 곳을 한 줄로 요약한 설명",
        },
    },
}

TITLES_ONLY_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "required": ["title", "title_candidates", "changes_summary"],
    "properties": {
        "title": POST_SCHEMA["properties"]["title"],
        "title_candidates": POST_SCHEMA["properties"]["title_candidates"],
        "changes_summary": {
            "type": "STRING",
            "description": "이번에 바뀐 곳을 한 줄로 요약한 설명",
        },
    },
}

TITLE_CANDIDATES_SEPARATOR = "----------"
LATEST_JSON_NAME = "latest.json"
CHANGES_PREFIX = "바뀐 곳:"
VERSION_PREFIX = "버전:"
RESEARCH_PREFIX = "자료조사:"
FACT_CHECKS_PREFIX = "확인할 것:"
MAX_FACT_CHECKS = 3


# ---------------------------------------------------------------------------
# 설정 / 프롬프트
# ---------------------------------------------------------------------------

def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"YAML 루트가 객체가 아닙니다: {path}")
    return data


GUIDE_NAME = "GUIDE.md"
VOICE_SECTION = "2. 말투"
MODE_SECTIONS = {"search": "3. 검색용 글", "home": "4. 홈판용 글"}


def load_prompt_template(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def guide_section(name: str, root: Path | None = None) -> str:
    """GUIDE.md에서 '## 이름' 아래 내용. 글 규칙은 이 파일 한 곳에만 둔다."""
    path = (root if root is not None else ROOT) / GUIDE_NAME
    if not path.is_file():
        raise FileNotFoundError(f"글쓰기 가이드가 없습니다: {path}")
    match = re.search(
        rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", load_prompt_template(path), re.M | re.S
    )
    if not match or not match.group(1).strip():
        raise ValueError(f"{GUIDE_NAME}에 '## {name}' 부분이 없습니다.")
    return f"[{name[3:]}]\n{match.group(1).strip()}"


def load_system_instructions(
    mode: str,
    *,
    root: Path | None = None,
    mode_prompt_path: Path | None = None,
) -> str:
    """GUIDE.md의 말투 + 모드 규칙을 이 순서로 합친 시스템 지침."""
    if mode not in MODES:
        raise ValueError(f"지원하지 않는 모드입니다: {mode} (허용: {', '.join(MODES)})")
    voice = guide_section(VOICE_SECTION, root)
    if mode_prompt_path is not None:
        mode_prompt = load_prompt_template(mode_prompt_path).rstrip()
    else:
        mode_prompt = guide_section(MODE_SECTIONS[mode], root)
    return f"{voice}\n\n{mode_prompt}\n"


NOTES_PREFIX = "메모:"
NOTES_MODE_LABELS = {"hint": "힌트 (자료조사로 내용 채움)", "outline": "뼈대 (주신 구성·사실에 살 붙이고 잇기)"}
OUTLINE_MIN_CHARS = 300
OUTLINE_MIN_LINES = 5
_NOTES_MODE_PREFIX_RE = re.compile(r"^\s*(뼈대|힌트)\s*[:：]\s*")


def classify_notes(notes: str | None) -> tuple[str | None, str | None]:
    """메모를 힌트(짧은 메모)와 뼈대(긴 메모)로 나눕니다.

    메모 맨 앞에 "뼈대:" 또는 "힌트:"가 있으면 그대로 따르고 그 말머리는 뗍니다.
    없으면 길이로 판단합니다: 300자 이상이거나 내용 있는 줄이 5줄 이상이면 뼈대.
    """
    if not notes or not notes.strip():
        return None, notes
    match = _NOTES_MODE_PREFIX_RE.match(notes)
    if match:
        mode = "outline" if match.group(1) == "뼈대" else "hint"
        return mode, notes[match.end():].strip()
    text = notes.strip()
    lines = [line for line in text.splitlines() if line.strip()]
    if len(text) >= OUTLINE_MIN_CHARS or len(lines) >= OUTLINE_MIN_LINES:
        return "outline", text
    return "hint", text


OUTLINE_RULES = """[뼈대 메모 규칙 - 위 [정보 채우기]보다 우선한다]
글쓴이가 글의 구성과 사실을 메모로 다 줬다. 이 글에서 할 일은 뼈대에 살을 붙이고 자연스럽게 잇는 것이다.
- 메모의 구성(섹션 순서, 소제목의 의도)을 따르고, 메모의 항목과 사실은 빠짐없이 쓴다.
- 살 붙이기: 메모에 적힌 내용이 왜 그런지, 무슨 뜻인지, 어떤 상황에서 해당하는지 독자가 이해하기 쉽게 풀어 설명한다. 짧은 메모 문장을 읽기 좋은 문장으로 늘린다.
- 잇기: 도입·섹션 첫 문장·항목 사이·마무리를 자연스러운 문장으로 연결한다.
- 메모에 없는 새 사실은 덧붙이지 않는다: 숫자, 날짜·시간, 금액, 서류·앱·기관 이름, 절차 단계, 구체적인 예시 상황.
- 메모의 표현을 더 구체적인 사실로 바꾸지 않는다. (예: 메모가 "가정방문"이면 "주민센터 공무원 가정방문"처럼 주체나 세부를 지어 붙이지 않는다.)
- Q&A는 메모에 있는 질문을 쓴다. 메모에 Q&A가 없으면 메모 내용만으로 답할 수 있는 질문만 1~2개 쓴다.
"""

# 글쓴이에게 확인을 떠넘기지 않는다: 자잘한 건 범용 문구로 넘기고, 틀리면 독자가 손해 보는 것만 알린다
FACT_RULES = """[확인 안 된 사실 처리 규칙 - 메모 규칙보다 우선한다]
- 본문에 [확인 필요] 같은 표시를 쓰지 않는다. 글쓴이에게 묻는 문장도 쓰지 않는다.
- 확실하지 않은 날짜·세부 수치·이름은 범용 문구로 바꾸거나 뺀다. 항목 자체는 남기고 그 값만 뺀다.
- 거꾸로, 공식 출처로 확인된 조건·숫자·기한을 본문에 쓸 때는 뭉뚱그리지 말고 정확히 쓴다.
- 메모에 있는 아래 내용은 바꾸거나 빼지 않고 메모대로 쓴다.
  - 글쓴이가 직접 겪거나 재거나 산 것 (경험, 측정값, 아이 이야기)
  - 가격·할인율, 마감일·신청 기간, 신청 자격과 서류, 건강 정보
- 메모에 없고 확실하지도 않은 가격·마감일·신청 자격·서류·건강 정보는 쓰지 말고, 공식 안내에서 확인하라고 한 번만 쓴다.
"""

RESEARCH_FACT_RULES = (
    "- (불확실)로 표시됐거나 [메모에서 확인 못 한 것]에 있는 날짜·세부 수치·이름은 확실하지 않은 것으로 본다.\n"
    "- fact_checks에는 가격·마감일·신청 자격·서류·건강 정보 가운데 메모와 자료조사의 값이 서로 다른 것만 넣는다. "
    "본문은 메모대로 쓴다. 표기나 단위만 다르거나 자료조사에 없는 것은 넣지 않는다. 메모에 적힌 질문이나 남이 한 말은 값이 아니므로 넣지 않는다. 없으면 빈 배열로 둔다.\n"
)


def build_prompt(
    template: str,
    topic: str,
    notes: str | None,
    blog_posts: list[dict[str, str]] | None = None,
    research: dict[str, Any] | None = None,
) -> str:
    notes_mode, notes = classify_notes(notes)
    if notes and notes.strip():
        label = "참고 메모 (뼈대)" if notes_mode == "outline" else "참고 메모"
        notes_block = f"{label}:\n{notes.strip()}\n"
    else:
        notes_block = ""
    # 템플릿에 {topic}/{notes_block}이 있으면 치환, 없으면 앞에 붙인다.
    if "{topic}" in template or "{notes_block}" in template:
        prompt = template.format(topic=topic, notes_block=notes_block)
    else:
        header = f"주제: {topic}\n"
        if notes_block:
            header += notes_block
        prompt = header + "\n" + template
    if EMPHASIS_DESCRIPTION not in prompt:
        prompt += "\n" + EMPHASIS_DESCRIPTION + "\n"
    if notes_mode == "outline":
        prompt += "\n" + OUTLINE_RULES
    prompt += "\n" + FACT_RULES
    prompt += research_block(
        research, has_notes=bool(notes_block), outline=notes_mode == "outline"
    )
    if blog_posts:
        lines = ["[함께 보면 좋은 글 후보 목록]"]
        for i, post in enumerate(blog_posts, 1):
            lines.append(f"{i}. {post['title']} | {post['url']}")
        lines.append(
            "응답 JSON의 related_posts에는 위 목록에서 고른 1~2개만 "
            "title, url, lead(한 줄 소개)로 넣는다. 목록에 없는 url은 쓰지 않는다. "
            "이 글과 같은 시리즈의 앞뒤 편이 있으면 먼저 고르고, 없으면 주제가 가장 가까운 글을 고른다."
        )
        picked = memo_related_posts(notes, blog_posts)
        if picked:
            lines.append(
                "글쓴이가 메모에 함께 볼 글을 정해 줬다. related_posts에는 아래 글만 이 순서대로 넣고, "
                "본문이나 마무리에 링크 목록을 따로 쓰지 않는다."
            )
            lines.extend(f"- {post['title']} | {post['url']}" for post in picked)
        prompt += "\n" + "\n".join(lines) + "\n"
    else:
        prompt += (
            "\n함께 볼 글 목록을 가져오지 못했다. "
            "related_posts는 빈 배열로 둔다.\n"
        )
    return prompt

# ---------------------------------------------------------------------------
# 자료조사 (Gemini + Google 검색)
# ---------------------------------------------------------------------------

RESEARCH_INSTRUCTIONS = """너는 네이버 블로그 글을 쓰기 전에 자료를 조사하는 조사원이다.
Google 검색으로 아래 주제를 조사하고, 블로그 글에 쓸 사실만 정리한다.

[조사할 것]
- 독자가 이 주제로 검색할 때 알고 싶은 것: 대상·자격, 신청 방법과 절차, 일정·기간, 필요한 서류, 비용·한도, 자주 하는 실수와 예외.
- 메모가 있으면 메모 내용이 맞는지 확인하고, 메모에 빠진 정보를 찾아 채운다.
- 지역·학교·기관마다 다른 내용은 "기관마다 다름"이라고 밝히고 공통 기준과 확인할 곳을 적는다.
- 가능하면 정부·교육청·공공기관 등 공식 출처를 우선한다. 최신 연도 기준으로 정리한다.
- 제품·게임 모드·메뉴·제도·서류 이름은 한국 공식 페이지(한국닌텐도, 정부24 등)에 적힌 한국어 이름 그대로 적는다. 외국어 이름을 직접 번역하거나 소리 나는 대로 옮기지 않는다. 공식 한국어 이름을 못 찾으면 이름 대신 무엇을 하는 것인지 풀어서 적는다.

[출력 형식 - 일반 텍스트]
- 주제별 소제목 한 줄, 그 아래 한 줄에 사실 하나씩 짧게.
- 숫자·날짜·금액·서류 이름은 구체적으로.
- 출처끼리 다르거나 확실하지 않은 내용은 줄 끝에 (불확실)을 붙인다.
- 메모와 다른 내용이 있으면 마지막에 "[메모와 다른 점]" 소제목으로 따로 적는다.
- 메모에 있는 날짜·수치·이름 가운데 검색으로 확인하지 못한 것은 "[메모에서 확인 못 한 것]" 소제목으로 따로 적는다. 글쓴이가 직접 겪거나 잰 것은 넣지 않는다.
- 블로그 문체로 쓰지 말고 사실만. 의견·경험담은 쓰지 않는다.
"""


def build_research_prompt(topic: str, notes: str | None) -> str:
    _, notes = classify_notes(notes)
    prompt = RESEARCH_INSTRUCTIONS + f"\n주제: {topic.strip()}\n"
    if notes and notes.strip():
        prompt += f"\n글쓴이 메모(글쓴이가 직접 겪거나 아는 내용):\n{notes.strip()}\n"
    return prompt


def research_topic(
    topic: str,
    notes: str | None,
    *,
    model: str,
    api_key: str,
) -> dict[str, Any]:
    """Google 검색 그라운딩으로 주제를 조사해 {"summary"}를 반환합니다."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=build_research_prompt(topic, notes),
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )
    summary = (getattr(response, "text", None) or "").strip()
    if not summary:
        raise ValueError("자료조사 응답이 비어 있습니다.")
    return {"summary": summary}


def research_block(
    research: dict[str, Any] | None, *, has_notes: bool, outline: bool = False
) -> str:
    """초안 프롬프트에 붙일 자료조사 블록. 뼈대 메모면 확인용으로만 씁니다."""
    summary = str((research or {}).get("summary") or "").strip()
    if outline:
        if not summary:
            return ""
        return (
            "\n[자료조사 결과 - 확인용]\n"
            f"{summary}\n"
            "[자료조사 결과 사용 규칙 - 뼈대 메모]\n"
            "- 메모와 어긋나는지 확인하는 데만 쓴다. 여기서 새 사실을 가져와 덧붙이지 않는다.\n"
            + RESEARCH_FACT_RULES
            + "- 출처 이름·URL은 본문에 쓰지 않는다.\n"
        )
    if not summary:
        if has_notes:
            return (
                "\n자료조사 결과가 없다. 메모에 없는 정보는 일반적으로 알려진 사실만 "
                "짧게 보충하고, 확실하지 않으면 쓰지 않는다.\n"
            )
        return ""
    return (
        "\n[자료조사 결과 - 웹 검색으로 모은 사실]\n"
        f"{summary}\n"
        "[자료조사 결과 사용 규칙]\n"
        "- 메모는 글쓴이의 경험과 현장 정보다. 메모 내용은 빠짐없이 살리고, 경험은 메모에 있는 것만 쓴다.\n"
        "- 메모만 옮겨 적지 않는다. 자료조사 결과에서 이 글의 핵심 질문에 필요한 정보를 채운다. "
        "핵심이 아닌 곁가지 정보(규정, 절차, 주의사항 등)는 1~2문장만 쓴다.\n"
        "- 메모와 자료조사가 다르면 메모를 따른다.\n"
        + RESEARCH_FACT_RULES
        + "- 출처 이름·URL은 본문에 쓰지 않는다.\n"
    )



def _http_get(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "NaverBlogDraft/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def clean_post_url(url: str) -> str:
    """RSS 추적용 쿼리(?fromRss=...)를 뗀 글 주소."""
    return url.split("?", 1)[0].strip()


def fetch_blog_posts_list(
    blog_id: str = BLOG_ID,
    *,
    limit: int = BLOG_POST_LIMIT,
    timeout: float = 10.0,
    per_page: int = 30,
) -> list[dict[str, str]]:
    """블로그 글 목록 페이지(30개씩)를 넘기며 최근 글을 limit개까지 가져옵니다."""
    import html as html_lib
    import urllib.parse

    posts: list[dict[str, str]] = []
    page = 1
    while len(posts) < limit:
        query = urllib.parse.urlencode(
            {
                "blogId": blog_id,
                "viewdate": "",
                "currentPage": page,
                "categoryNo": 0,
                "parentCategoryNo": 0,
                "countPerPage": per_page,
            }
        )
        raw = _http_get(f"{BLOG_LIST_URL}?{query}", timeout)
        text = raw.decode("utf-8", errors="replace").replace("\\'", "'")
        data = json.loads(text)
        items = data.get("postList") or []
        if not items:
            break
        for item in items:
            log_no = str(item.get("logNo") or "").strip()
            title = html_lib.unescape(
                urllib.parse.unquote_plus(str(item.get("title") or ""))
            ).strip()
            if log_no and title:
                posts.append(
                    {"title": title, "url": f"https://blog.naver.com/{blog_id}/{log_no}"}
                )
        try:
            total = int(data.get("totalCount") or 0)
        except (TypeError, ValueError):
            total = 0
        if len(items) < per_page or (total and page * per_page >= total):
            break
        page += 1
    return posts[:limit]


def fetch_blog_posts_rss(
    url: str = BLOG_RSS_URL,
    *,
    limit: int = 50,
    timeout: float = 10.0,
) -> list[dict[str, str]]:
    """네이버 블로그 RSS(최대 50개)에서 최근 글 제목·주소를 가져옵니다. 실패 시 빈 목록."""
    try:
        raw = _http_get(url, timeout)
    except (urllib.error.URLError, TimeoutError, OSError):
        return []

    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return []

    posts: list[dict[str, str]] = []
    for item in root.iter():
        tag = item.tag.lower()
        if tag.endswith("item") or tag == "item":
            title_el = None
            link_el = None
            for child in item:
                child_tag = child.tag.lower()
                if child_tag.endswith("title") and title_el is None:
                    title_el = child
                elif child_tag.endswith("link") and link_el is None:
                    link_el = child
            title = (title_el.text or "").strip() if title_el is not None else ""
            link = (link_el.text or "").strip() if link_el is not None else ""
            if title and link:
                posts.append({"title": title, "url": clean_post_url(link)})
            if len(posts) >= limit:
                break
    return posts


def fetch_blog_posts(*, limit: int = BLOG_POST_LIMIT) -> list[dict[str, str]]:
    """함께 볼 글 후보: 글 목록 페이지로 limit개까지, 실패하면 RSS(최대 50개). 둘 다 실패 시 빈 목록."""
    try:
        posts = fetch_blog_posts_list(limit=limit)
        if posts:
            return posts
    except Exception:  # noqa: BLE001 — 목록 실패 시 RSS로
        pass
    return fetch_blog_posts_rss(limit=min(limit, 50))


def _title_key(title: Any) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", str(title or "")))


_MEMO_POST_RE = re.compile(rf"blog\.naver\.com/{BLOG_ID}/(\d{{9,}})")
MAX_MEMO_RELATED = 5


def memo_related_posts(
    notes: str | None, posts: list[dict[str, str]] | None
) -> list[dict[str, str]]:
    """메모에 적힌 내 블로그 글(주소, 또는 '내부링크' 줄의 글번호)을 적힌 순서대로 돌려줍니다."""
    by_no = {post["url"].rstrip("/").rsplit("/", 1)[-1]: post for post in posts or []}
    found: list[dict[str, str]] = []
    for line in str(notes or "").splitlines():
        numbers = _MEMO_POST_RE.findall(line)
        _, marker, rest = line.partition("내부링크")
        if not marker:
            _, marker, rest = line.partition("내부 링크")
        if marker:
            numbers += [n for n in re.findall(r"(?<!\d)\d{12}(?!\d)", rest) if n not in numbers]
        for number in numbers:
            if number in by_no and by_no[number] not in found:
                found.append(by_no[number])
    return found[:MAX_MEMO_RELATED]


def normalize_related_posts(
    raw: Any,
    allowed: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """related_posts를 정규화. allowed가 있으면 목록 url만 통과, 빈 allowed면 전부 버림."""
    if not isinstance(raw, list):
        raw = []
    parsed: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        lead = str(item.get("lead") or "").strip()
        if title and url:
            if not lead:
                lead = title
            parsed.append({"title": title, "url": url, "lead": lead})

    if allowed is None:
        return parsed[:2]

    if not allowed:
        return []

    # 모델이 제목은 맞게 고르고 주소만 다른 글 것을 붙일 때가 있어, 제목이 목록과 같으면 목록 주소를 쓴다
    url_by_title = {_title_key(p.get("title")): p["url"] for p in allowed}
    allowed_urls = {p["url"] for p in allowed}
    filtered: list[dict[str, str]] = []
    for post in parsed:
        url = url_by_title.get(_title_key(post["title"]), post["url"])
        if url in allowed_urls and all(url != kept["url"] for kept in filtered):
            filtered.append({**post, "url": url})
    return filtered[:2]


def render_preview_html(fragment: str, *, title: str = "미리보기") -> str:
    """브라우저에서 볼 수 있게 HTML 조각을 감싼 preview 문서.

    맨 위에 '본문 서식 복사' 버튼을 두고, ClipboardItem(text/html+text/plain)으로
    본문(#post-body)만 복사합니다. 실패 시 본문 선택 + execCommand('copy')로 대체합니다.
    """
    safe_title = html_escape_text(title.strip() or "미리보기")
    body = fragment.strip()
    return (
        "<!DOCTYPE html>\n"
        '<html lang="ko">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{safe_title}</title>\n"
        "<style>\n"
        "body{font-family:sans-serif;max-width:720px;margin:1rem auto;"
        "padding:0 1rem 2rem;line-height:1.7;color:#222;}\n"
        "#copy-bar{position:sticky;top:0;z-index:10;background:#fff;"
        "padding:0.75rem 0 1rem;margin:0 0 1rem;"
        "border-bottom:1px solid #e5e5e5;}\n"
        "#copy-body-btn{display:block;width:100%;box-sizing:border-box;"
        "min-height:3.25rem;padding:0.9rem 1rem;font-size:1.125rem;"
        "font-weight:700;line-height:1.3;border:none;border-radius:0.75rem;"
        "background:#03c75a;color:#fff;cursor:pointer;"
        "-webkit-tap-highlight-color:transparent;}\n"
        "#copy-body-btn:active{opacity:0.85;}\n"
        "#copy-status{margin:0.5rem 0 0;font-size:0.95rem;color:#555;"
        "min-height:1.25rem;}\n"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        '<div id="copy-bar">\n'
        '<button type="button" id="copy-body-btn">본문 서식 복사</button>\n'
        '<p id="copy-status" aria-live="polite"></p>\n'
        "</div>\n"
        f'<div id="post-body">\n{body}\n</div>\n'
        "<script>\n"
        "(function () {\n"
        "  var btn = document.getElementById('copy-body-btn');\n"
        "  var status = document.getElementById('copy-status');\n"
        "  var bodyEl = document.getElementById('post-body');\n"
        "  function setStatus(msg) { status.textContent = msg || ''; }\n"
        "  function plainFrom(el) {\n"
        "    return (el.innerText || el.textContent || '').replace(/\\u00a0/g, ' ');\n"
        "  }\n"
        "  function copyWithSelection(el) {\n"
        "    var sel = window.getSelection();\n"
        "    var range = document.createRange();\n"
        "    range.selectNodeContents(el);\n"
        "    sel.removeAllRanges();\n"
        "    sel.addRange(range);\n"
        "    var ok = false;\n"
        "    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }\n"
        "    sel.removeAllRanges();\n"
        "    return ok;\n"
        "  }\n"
        "  async function copyBody() {\n"
        "    var html = bodyEl.innerHTML;\n"
        "    var text = plainFrom(bodyEl);\n"
        "    try {\n"
        "      if (navigator.clipboard && window.ClipboardItem) {\n"
        "        var item = new ClipboardItem({\n"
        "          'text/html': new Blob([html], { type: 'text/html' }),\n"
        "          'text/plain': new Blob([text], { type: 'text/plain' })\n"
        "        });\n"
        "        await navigator.clipboard.write([item]);\n"
        "        setStatus('본문 서식을 복사했습니다.');\n"
        "        return;\n"
        "      }\n"
        "      throw new Error('ClipboardItem unavailable');\n"
        "    } catch (err) {\n"
        "      if (copyWithSelection(bodyEl)) {\n"
        "        setStatus('본문 서식을 복사했습니다.');\n"
        "      } else {\n"
        "        setStatus('복사에 실패했습니다. 본문을 길게 눌러 복사해 주세요.');\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "  btn.addEventListener('click', function () {\n"
        "    setStatus('복사 중…');\n"
        "    copyBody();\n"
        "  });\n"
        "})();\n"
        "</script>\n"
        "</body>\n"
        "</html>\n"
    )


def write_preview_html(out_dir: Path, fragment: str, *, title: str) -> Path:
    path = out_dir / PREVIEW_HTML_NAME
    path.write_text(
        render_preview_html(fragment, title=title), encoding="utf-8"
    )
    return path


def extract_quoted_phrases(request: str) -> list[str]:
    """수정 요청에서 따옴표로 감싼 문장을 추출합니다."""
    patterns = (
        r'"([^"\n]+)"',
        r"'([^'\n]+)'",
        r"「([^」\n]+)」",
        r"『([^』\n]+)』",
        r"“([^”\n]+)”",
        r"‘([^’\n]+)’",
    )
    found: list[str] = []
    for pattern in patterns:
        for match in re.findall(pattern, request):
            phrase = match.strip()
            if phrase and phrase not in found:
                found.append(phrase)
    return found


def draft_search_text(draft: dict[str, Any]) -> str:
    """본문 검색용으로 초안 텍스트를 이어 붙입니다."""
    parts: list[str] = [
        draft.get("title", ""),
        draft.get("intro", ""),
        draft.get("outro", ""),
    ]
    for section in draft.get("sections") or []:
        parts.append(section.get("heading", ""))
        parts.extend(section.get("paragraphs") or [])
        parts.extend(section.get("bullets") or [])
        for part in section.get("parts") or []:
            parts.append(part.get("name", ""))
            parts.extend(part.get("paragraphs") or [])
            parts.extend(part.get("bullets") or [])
    return "\n".join(str(p) for p in parts if p)


MAX_PAST_REQUESTS = 6
AUTHOR_SENTENCE_MIN = 15


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", strip_inline_tags(text))


def author_sentences(
    request: str, past_requests: list[str], original: dict[str, Any]
) -> list[str]:
    """글쓴이가 요청에 직접 써 준 문장. 앞선 요청의 것은 지금 글에 들어 있는 것만 셉니다."""
    body = _squash(draft_search_text(original))
    found: list[str] = []
    for i, text in enumerate([*past_requests, request]):
        verbatim = i == len(past_requests) and "그대로" in text
        for sentence in re.split(r"(?<=[.!?~])\s+|(?<=[.!?~]\))\s+|\n+", text):
            sentence = sentence.strip()
            key = _squash(sentence)
            if len(key) < AUTHOR_SENTENCE_MIN or sentence in found or "그대로" in sentence:
                continue
            # "그대로 넣어 줘"라고 했을 때는 완성된 문장으로 끝나는 것만 본문용으로 본다
            if key in body or (verbatim and re.search(r"(?:다|요)[.!~)]+$", sentence)):
                found.append(sentence)
    return found


def missing_sentences(sentences: list[str], draft: dict[str, Any]) -> list[str]:
    body = _squash(draft_search_text(draft))
    return [s for s in sentences if _squash(s) not in body]


def build_revise_prompt(
    prompt_template: str,
    *,
    topic: str,
    notes: str | None,
    draft: dict[str, Any],
    request: str,
    titles_only: bool = False,
    blog_posts: list[dict[str, str]] | None = None,
    research: dict[str, Any] | None = None,
    past_requests: list[str] | None = None,
    missing: list[str] | None = None,
) -> str:
    """모드 프롬프트 규칙 + 원본 JSON + 수정 요청으로 수정용 프롬프트를 만듭니다."""
    base = build_prompt(
        prompt_template, topic, notes, blog_posts=blog_posts, research=research
    )
    draft_json = json.dumps(draft, ensure_ascii=False, indent=2)
    quoted = extract_quoted_phrases(request)
    body_text = draft_search_text(draft)
    if quoted:
        quoted_lines = []
        for phrase in quoted:
            status = "본문에서 발견" if phrase in body_text else "본문에서 미발견"
            quoted_lines.append(f'- "{phrase}" ({status})')
        quoted_block = "\n".join(quoted_lines)
    else:
        quoted_block = "(없음)"

    if titles_only:
        return (
            f"{base}\n"
            "[수정 작업: 제목 후보만]\n"
            "아래는 현재 초안 JSON이다. intro/sections/outro 본문은 절대 바꾸지 말고,\n"
            "title과 title_candidates만 위 제목 규칙에 맞게 다시 작성하라.\n"
            f"수정 요청: {request.strip()}\n"
            f"원본 JSON:\n{draft_json}\n\n"
            "응답 JSON에는 title, title_candidates(정확히 3개), changes_summary만 넣는다.\n"
        )

    past = [r.strip() for r in past_requests or [] if r.strip()][-MAX_PAST_REQUESTS:]
    past_block = (
        "앞서 한 요청 (오래된 것부터. 이미 반영했지만, 이번 요청이 무엇을 가리키는지 여기서 읽는다):\n"
        + "\n".join(f"{i}) {r}" for i, r in enumerate(past, 1))
        + "\n"
        if past
        else ""
    )
    missing_block = (
        "직전에 고친 글에서 글쓴이가 준 아래 문장이 빠지거나 바뀌었다. "
        "이번 요청이 빼거나 바꾸라고 한 것이 아니면 글자 그대로 되살린다:\n"
        + "\n".join(f"- {m}" for m in missing)
        + "\n"
        if missing
        else ""
    )
    return (
        f"{base}\n"
        "[수정 작업]\n"
        "아래 초안 JSON을 수정 요청에 맞게 고친다.\n"
        "- 수정 요청이 위 규칙(섹션 수, 항목 길이, 분량, 구성)과 다르면 수정 요청을 따른다.\n"
        "- 먼저 요청의 범위를 정한다. 한 문장만 말했으면 그 문장만, 구성이나 형식을 말했으면 그 부분 전체를 새로 짠다. "
        "말하지 않은 섹션은 글자 하나도 바꾸지 않는다.\n"
        "- 요청이 형식을 보여 주는 본보기(예: \"이름 (소제목) / 소개 / - 2인: 내용\")이면, "
        "본보기로 든 하나만이 아니라 같은 종류의 항목 모두에 그 형식을 똑같이 적용한다. 하나만 고치라고 했을 때만 하나만 고친다.\n"
        "- 게임·장소·상품마다 소제목을 달라고 하면 그 섹션의 parts에 하나씩 넣고, 같은 내용을 bullets에 남기지 않는다. "
        "합치라고 하면 겹치는 항목을 하나로 만든다. 소제목을 말하지 않았으면 parts를 새로 만들지 않는다.\n"
        "- 글쓴이가 요청에 직접 써 준 문장은 이번 것이든 앞서 준 것이든 글자 그대로 둔다. 구성을 바꿀 때는 알맞은 자리로 옮기기만 한다.\n"
        "- 따옴표로 지정된 문장이 있으면 본문에서 해당 부분을 찾아 우선 수정한다.\n"
        "- 수정 요청에 적힌 사실은 글쓴이가 확인한 것이다. 그대로 쓰고 fact_checks에서도 뺀다.\n"
        "- 원본의 fact_checks는 요청으로 해결된 것만 빼고 그대로 둔다.\n"
        f"지정 문장:\n{quoted_block}\n"
        f"{past_block}"
        f"{missing_block}"
        f"수정 요청: {request.strip()}\n"
        f"원본 JSON:\n{draft_json}\n\n"
        "응답은 동일한 초안 필드에 changes_summary(무엇이 바뀌었는지 한 줄)를 추가한다.\n"
    )


# ---------------------------------------------------------------------------
# Gemini 호출
# ---------------------------------------------------------------------------

def _generate_json(
    prompt: str,
    *,
    model: str,
    api_key: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Gemini structured JSON 응답을 dict로 반환합니다."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )

    text = (response.text or "").strip()
    if not text:
        raise ValueError("Gemini 응답이 비어 있습니다.")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini 응답 JSON 파싱 실패: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Gemini 응답 루트가 객체가 아닙니다.")
    return data


def generate_draft(
    topic: str,
    notes: str | None,
    *,
    model: str,
    prompt_template: str,
    api_key: str,
    blog_posts: list[dict[str, str]] | None = None,
    research: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Gemini에 structured JSON 초안을 요청하고 dict로 반환합니다."""
    posts = blog_posts if blog_posts is not None else []
    prompt = build_prompt(
        prompt_template, topic, notes, blog_posts=posts, research=research
    )
    data = _generate_json(
        prompt, model=model, api_key=api_key, schema=POST_SCHEMA
    )
    draft = normalize_draft(data, allowed_related=posts)
    if not (research or {}).get("summary"):
        draft["fact_checks"] = []  # 견줄 자료조사가 없으면 알릴 것도 없다
    picked = memo_related_posts(notes, posts)
    if picked:  # 글쓴이가 정해 준 글은 모델이 빠뜨리거나 바꿔도 그대로 넣는다
        leads = {post["url"]: post["lead"] for post in draft["related_posts"]}
        draft["related_posts"] = [
            {"title": p["title"], "url": p["url"], "lead": leads.get(p["url"], p["title"])}
            for p in picked
        ]
    return draft


def saved_requests(latest: dict[str, Any]) -> list[str]:
    """이 글에 지금까지 들어온 수정 요청."""
    raw = latest.get("requests")
    return [str(r) for r in raw if str(r).strip()] if isinstance(raw, list) else []


def revise_draft(
    request: str,
    latest: dict[str, Any],
    *,
    model: str,
    prompt_template: str,
    api_key: str,
    titles_only: bool = False,
    blog_posts: list[dict[str, str]] | None = None,
) -> tuple[dict[str, Any], str]:
    """latest.json 원본을 수정 요청에 맞게 고친 초안과 changes_summary를 반환합니다."""
    topic = str(latest.get("topic") or "")
    notes = latest.get("notes")
    if notes is not None and not isinstance(notes, str):
        notes = str(notes)
    original = normalize_draft(latest.get("draft") or latest)
    past = saved_requests(latest)

    posts = blog_posts if blog_posts is not None else fetch_blog_posts()
    research = latest.get("research") if isinstance(latest.get("research"), dict) else None
    schema = TITLES_ONLY_SCHEMA if titles_only else REVISE_SCHEMA

    def ask(missing: list[str] | None = None) -> dict[str, Any]:
        prompt = build_revise_prompt(
            prompt_template,
            topic=topic or original["title"],
            notes=notes,
            draft=original,
            request=request,
            titles_only=titles_only,
            blog_posts=posts,
            research=research,
            past_requests=past,
            missing=missing,
        )
        return _generate_json(prompt, model=model, api_key=api_key, schema=schema)

    data = ask()

    summary = str(data.get("changes_summary") or "").strip()
    if titles_only:
        title = str(data.get("title") or original["title"]).strip()
        raw_candidates = data.get("title_candidates")
        if not isinstance(raw_candidates, list):
            raw_candidates = []
        candidates = [str(c).strip() for c in raw_candidates if str(c).strip()]
        if not candidates:
            candidates = [title]
        elif len(candidates) > 3:
            candidates = candidates[:3]
        revised = dict(original)
        revised["title"] = title
        revised["title_candidates"] = candidates
        if not summary:
            summary = "제목 후보만 다시 생성"
        return revised, summary

    def finish(raw: dict[str, Any]) -> dict[str, Any]:
        done = normalize_draft(raw, allowed_related=posts or None)
        if not posts:
            done["related_posts"] = list(original.get("related_posts") or [])
        for key in ("intro", "outro"):
            # 글자는 그대로인데 문단 나눔만 사라졌으면 원래대로 둔다
            if _squash(done[key]) == _squash(original[key]):
                done[key] = original[key]
        return done

    revised = finish(data)
    # 글쓴이가 써 준 문장이 사라졌으면 한 번만 다시 시킨다
    wanted = author_sentences(request, past, original)
    lost = missing_sentences(wanted, revised)
    if lost:
        again = ask(lost)
        retried = finish(again)
        still = missing_sentences(wanted, retried)
        if len(still) < len(lost):
            revised, lost = retried, still
            summary = str(again.get("changes_summary") or "").strip()
    summary = summary or "요청한 부분 수정"
    if lost:
        summary += " / 써 주신 문장 중 빠지거나 바뀐 것: " + " | ".join(x[:40] for x in lost)
    return revised, summary


_ANGLE_TEXT_RE = re.compile(r"<(?!/?(?:b|hl)>)([^<>\n]{1,40})>", re.I)


def soften_angle_brackets(text: str) -> str:
    """<방학 특강>처럼 꺾쇠로 감싼 글자는 태그로 지워지지 않게 〈방학 특강〉으로 바꿉니다."""
    return _ANGLE_TEXT_RE.sub(r"〈\1〉", text)


_BULLET_MARK_RE = re.compile(r"^((?:<[^<>]+>)*)\s*(?:[-•*·▪▶►]\ufe0e?\s+|•\s*)+")


def strip_bullet_mark(item: str) -> str:
    """목록 항목 맨 앞의 점(•, -, · 등)을 뗍니다. 점은 HTML 목록이 붙이므로 남기면 두 번 찍힙니다."""
    return _BULLET_MARK_RE.sub(r"\1", item.strip())


def _clean_paragraphs(items: list[Any]) -> list[str]:
    return [soften_angle_brackets(str(p).strip()) for p in items if str(p).strip()]


def _clean_bullets(items: list[Any]) -> list[str]:
    return [t for b in items if (t := strip_bullet_mark(soften_angle_brackets(str(b))))]


def _normalize_parts(raw: Any) -> list[dict[str, Any]]:
    """섹션 안 작은 소제목 묶음. 이름도 내용도 없는 것은 버립니다."""
    parts: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name = strip_inline_tags(soften_angle_brackets(str(item.get("name") or ""))).strip()
        paragraphs = _clean_paragraphs(item.get("paragraphs") or [])
        bullets = _clean_bullets(item.get("bullets") or [])
        if name or paragraphs or bullets:
            parts.append({"name": name, "paragraphs": paragraphs, "bullets": bullets})
    return parts


def normalize_draft(
    data: Any,
    *,
    allowed_related: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """필수 필드를 검증하고 문자열 리스트로 정규화합니다."""
    if not isinstance(data, dict):
        raise ValueError("초안 루트가 객체가 아닙니다.")

    for key in ("title", "intro", "outro"):
        if key not in data or not isinstance(data[key], str):
            raise ValueError(f"필수 문자열 필드 누락/형식 오류: {key}")

    sections = data.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("sections는 비어 있지 않은 배열이어야 합니다.")

    normalized_sections: list[dict[str, Any]] = []
    for i, section in enumerate(sections):
        if not isinstance(section, dict):
            raise ValueError(f"sections[{i}]가 객체가 아닙니다.")
        heading = section.get("heading")
        if not isinstance(heading, str) or not heading.strip():
            raise ValueError(f"sections[{i}].heading이 유효하지 않습니다.")
        paragraphs = section.get("paragraphs") or []
        bullets = section.get("bullets") or []
        if not isinstance(paragraphs, list) or not isinstance(bullets, list):
            raise ValueError(
                f"sections[{i}]의 paragraphs/bullets는 배열이어야 합니다."
            )
        normalized: dict[str, Any] = {
            "heading": soften_angle_brackets(heading.strip()),
            "paragraphs": _clean_paragraphs(paragraphs),
            "bullets": _clean_bullets(bullets),
        }
        parts = _normalize_parts(section.get("parts"))
        if parts:
            normalized["parts"] = parts
        normalized_sections.append(normalized)

    title = soften_angle_brackets(data["title"].strip())
    raw_candidates = data.get("title_candidates")
    if not isinstance(raw_candidates, list):
        raw_candidates = []
    title_candidates = [
        soften_angle_brackets(str(c).strip())
        for c in raw_candidates if str(c).strip()
    ]
    if not title_candidates:
        title_candidates = [title]
    elif len(title_candidates) > 3:
        title_candidates = title_candidates[:3]

    category = str(data.get("category") or "").strip()
    if category not in CATEGORIES:
        category = CATEGORIES[0]

    related_posts = normalize_related_posts(
        data.get("related_posts"), allowed_related
    )

    raw_checks = data.get("fact_checks")
    if not isinstance(raw_checks, list):
        raw_checks = []
    fact_checks = [" ".join(str(c).split()) for c in raw_checks if str(c).strip()]

    return {
        "title": title,
        "title_candidates": title_candidates,
        "category": category,
        "intro": soften_angle_brackets(data["intro"].strip()),
        "sections": normalized_sections,
        "outro": soften_angle_brackets(data["outro"].strip()),
        "related_posts": related_posts,
        "fact_checks": fact_checks[:MAX_FACT_CHECKS],
    }


# ---------------------------------------------------------------------------
# 서식만 입히기 (완성된 글 → 규칙으로 서식. AI를 부르지 않는다)
# ---------------------------------------------------------------------------

_CHECK_RE = re.compile(r"^((?:[✔✅☑]\ufe0f?)\s*)(.*)$")
_HASH_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_NUMBERED_HEADING_RE = re.compile(r"^\d{1,2}[.)]\s+\S")
_RULE_LINE_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_META_RE = re.compile(
    r"^(제목\s*후보\s*\d*|제목|게시판|카테고리|내부\s*링크)\s*[:：]\s*(.*)$"
)
_OWN_URL_RE = re.compile(rf"^https?://(?:m\.)?blog\.naver\.com/{BLOG_ID}/\d{{9,}}\S*$")
MAX_HEADING_CHARS = 60
MAX_TITLE_CHARS = 90
_CATEGORY_HINTS = (
    (CATEGORIES[1], r"닌텐도|스위치|게임|마인크래프트|마리오|포켓몬|포코피아"),
    (CATEGORIES[0], r"초등|초[1-6]|학교|돌봄|입학|방학|워킹맘|육아|학부모"),
)


def _markup(text: str) -> str:
    """**굵게**, ==형광펜== 을 <b>, <hl>로 바꿉니다. 이미 태그로 쓴 것은 그대로 둡니다."""
    text = re.sub(r"\*\*(?=\S)([^\n]+?)(?<=\S)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"==(?=\S)([^\n=]+?)(?<=\S)==", r"<hl>\1</hl>", text)
    return soften_angle_brackets(text)


def _starts_with_emoji(line: str) -> bool:
    first = line[:1]
    if not first or _CHECK_RE.match(line):
        return False
    # So: 그림 문자(📌 등), 숫자 이모지(1️⃣)는 뒤에 U+20E3이 온다. ①②는 No라 해당 없음
    return unicodedata.category(first) == "So" or "\u20e3" in line[:3]


def guess_category(title: str) -> str:
    for category, pattern in _CATEGORY_HINTS:
        if re.search(pattern, title):
            return category
    return CATEGORIES[2]


def _split_meta(text: str) -> tuple[dict[str, Any], list[str]]:
    """맨 위에 적은 '제목:', '제목후보:', '게시판:' 줄과 어디에든 적은 '내부링크:' 줄을 떼어 냅니다."""
    meta: dict[str, Any] = {"title": "", "candidates": [], "category": "", "links": []}
    body: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        match = _META_RE.match(line.strip())
        key = re.sub(r"\s+", "", match.group(1)) if match else ""
        value = match.group(2).strip() if match else ""
        at_top = not any(x.strip() for x in body)
        if key == "내부링크":
            meta["links"].append(line.strip())
        elif at_top and key == "제목" and not meta["title"]:
            meta["title"] = value
        elif at_top and key.startswith("제목후보"):
            meta["candidates"] += [value] if value else []
        elif at_top and key in ("게시판", "카테고리"):
            meta["category"] = value
        else:
            body.append(line)
    return meta, body


def _take_title(meta: dict[str, Any], body: list[str], title_hint: str | None) -> str:
    """제목을 정합니다: '제목:' 줄 → 첫 줄 '# 제목' → topic → 홀로 있는 짧은 첫 줄."""
    at = next((i for i, line in enumerate(body) if line.strip()), None)
    if at is None:
        raise ValueError("서식을 입힐 본문이 비어 있습니다.")
    first = body[at].strip()
    hint = (title_hint or "").strip()
    if meta["title"]:
        return meta["title"]
    if re.match(r"^#\s+\S", first):
        body[at] = ""
        return first[1:].strip()
    if hint:
        if _title_key(first) == _title_key(hint):
            body[at] = ""
        return hint
    alone = at + 1 >= len(body) or not body[at + 1].strip()
    if alone and len(first) <= MAX_TITLE_CHARS and not re.search(r"[.!]$", first):
        body[at] = ""
        return first
    raise ValueError("제목을 찾지 못했습니다. 글 맨 위에 '제목: …' 줄을 넣어 주세요.")


def _take_related(body: list[str]) -> list[dict[str, str]]:
    """글 끝의 '👇 …' 묶음(안내 줄 + 내 블로그 주소)을 함께 볼 글로 뗍니다. 다른 글이 섞여 있으면 본문에 둡니다."""
    start = next(
        (i for i in range(len(body) - 1, -1, -1)
         if re.sub(r"^#+\s*", "", body[i].strip()).startswith("👇")),
        None,
    )
    if start is None:
        return []
    related: list[dict[str, str]] = []
    lead = ""
    for line in (x.strip() for x in body[start + 1:]):
        if not line:
            continue
        if _OWN_URL_RE.match(line):
            if not lead:
                return []
            related.append({"title": strip_inline_tags(lead), "url": line, "lead": lead})
            lead = ""
        elif lead:
            return []
        else:
            lead = strip_bullet_mark(line)
    if lead or not related:
        return []
    del body[start:]
    return related


def _blocks(lines: list[str]) -> list[list[str]]:
    """빈 줄로 나뉜 덩어리."""
    blocks: list[list[str]] = [[]]
    for line in lines:
        if line.strip():
            blocks[-1].append(line.strip())
        elif blocks[-1]:
            blocks.append([])
    return [b for b in blocks if b]


def _is_plain_heading(blocks: list[list[str]], i: int) -> bool:
    """#을 안 쓴 글의 소제목: 홀로 있는 짧은 줄이 이모지·번호·Q.로 시작할 때."""
    line = strip_inline_tags(blocks[i][0])
    if len(blocks[i]) > 1 or len(line) > MAX_HEADING_CHARS or i + 1 >= len(blocks):
        return False
    following = strip_inline_tags(blocks[i + 1][0])
    if _starts_with_emoji(line):
        return True
    if _CHECK_RE.match(line):
        return not re.search(r"[.!]$", line) and not _CHECK_RE.match(following)
    if re.match(r"^Q\d*\.\s*\S.*\?$", line):
        # 질문형 소제목. 바로 답(A.)이 오거나, 이모지 소제목을 따로 쓴 글이면 본문 속 Q&A다
        own = any(len(b) == 1 and _starts_with_emoji(strip_inline_tags(b[0])) for b in blocks)
        return not own and not re.match(r"^A\d*\.", following)
    if not _NUMBERED_HEADING_RE.match(line) or re.search(r"[.!]$", line):
        return False
    # 번호 줄이 잇달아 나오면 소제목이 아니라 번호 목록이다
    return not _NUMBERED_HEADING_RE.match(following)


def _bold_check_label(line: str) -> str:
    match = _CHECK_RE.match(line)
    return match.group(1) + auto_bold_label(match.group(2)) if match else line


def format_text(
    text: str,
    *,
    title_hint: str | None = None,
    blog_posts: list[dict[str, str]] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """완성된 글을 글자와 순서 그대로 두고 서식 필드로 나눕니다. (초안, 알릴 것)을 돌려줍니다."""
    notices: list[str] = []
    meta, body = _split_meta(text)
    title = strip_inline_tags(_markup(_take_title(meta, body, title_hint)))
    related = _take_related(body)
    if meta["links"]:
        links = "\n".join(meta["links"])
        picked = memo_related_posts(links, blog_posts)
        related += [
            {"title": p["title"], "url": p["url"], "lead": p["title"]}
            for p in picked
            if all(clean_post_url(p["url"]) != clean_post_url(r["url"]) for r in related)
        ]
        known = {p["url"].rstrip("/").rsplit("/", 1)[-1] for p in picked}
        missing = [n for n in dict.fromkeys(re.findall(r"(?<!\d)\d{12}(?!\d)", links)) if n not in known]
        if missing:
            notices.append("글 목록에서 못 찾은 내부링크: " + "·".join(missing))

    source = [_markup(line) for line in body if not _RULE_LINE_RE.match(line)]
    use_hash = any(_HASH_HEADING_RE.match(line.strip()) for line in source)
    if use_hash:  # 소제목 줄에 본문이 바로 붙어 있어도 따로 떼어 본다
        spaced: list[str] = []
        for line in source:
            spaced += ["", line, ""] if _HASH_HEADING_RE.match(line.strip()) else [line]
        source_blocks = _blocks(spaced)
    else:
        source_blocks = _blocks(source)

    intro: list[str] = []
    sections: list[dict[str, Any]] = []

    def new_section(heading: str) -> None:
        sections.append({"heading": heading, "paragraphs": [], "bullets": []})

    def holder(for_paragraph: bool) -> dict[str, Any]:
        """지금 채울 묶음. 목록 뒤에 다시 문단이 오면 새 묶음을 열어 순서를 지킨다."""
        section = sections[-1]
        current = section["parts"][-1] if section.get("parts") else section
        if for_paragraph and current["bullets"]:
            current = {"name": "", "paragraphs": [], "bullets": []}
            section.setdefault("parts", []).append(current)
        return current

    def add_paragraph(lines: list[str]) -> None:
        if not lines:
            return
        value = "\n".join(_bold_check_label(x) for x in lines)
        if sections:
            holder(True)["paragraphs"].append(value)
        else:
            intro.append(value)

    for i, block in enumerate(source_blocks):
        hashed = _HASH_HEADING_RE.match(block[0])
        if hashed:
            name = hashed.group(2).strip()
            if len(hashed.group(1)) >= 3 and sections:
                sections[-1].setdefault("parts", []).append(
                    {"name": strip_inline_tags(name), "paragraphs": [], "bullets": []}
                )
            else:
                new_section(name)
            continue
        if not use_hash and _is_plain_heading(source_blocks, i):
            new_section(block[0])
            continue
        numbered = sum(bool(_NUMBERED_LINE_RE.match(x)) for x in block) >= 2
        plain: list[str] = []
        for line in block:
            bullet = strip_bullet_mark(line)
            is_number = numbered and bool(_NUMBERED_LINE_RE.match(line))
            if bullet == line and not is_number:
                plain.append(line)
                continue
            add_paragraph(plain)
            plain = []
            if not sections:  # 첫 소제목 전에 나온 목록
                new_section("")
            target = holder(False)
            kind = bool(target["bullets"]) and bool(_NUMBERED_LINE_RE.match(target["bullets"][-1]))
            if target["bullets"] and kind != is_number:  # 점 목록과 번호 목록은 섞지 않는다
                target = holder(True)
            target["bullets"].append(bullet)
        add_paragraph(plain)

    headings = [s["heading"] for s in sections if s["heading"]]
    if not headings:
        notices.append("소제목을 못 찾음 (소제목 줄 앞에 '## '를 붙이면 됩니다)")

    category = meta["category"]
    if category not in CATEGORIES:
        if category:
            notices.append(f"없는 게시판 이름이라 제목으로 골랐음: {category}")
        category = guess_category(title)

    draft = {
        "title": title,
        "title_candidates": [title, *(c for c in meta["candidates"] if c != title)][:3],
        "category": category,
        "intro": "\n\n".join(intro),
        "sections": sections,
        "outro": "",
        "related_posts": related,
        "fact_checks": [],
    }
    diffs = format_differences("\n".join(source), draft)
    if diffs:  # 규칙이 글자를 빠뜨렸다면 조용히 넘기지 않는다
        raise ValueError("서식을 입히다 원문과 달라졌습니다: " + ", ".join(diffs))
    return draft, notices


def same_title_state(out_dir: Path, title: str) -> dict[str, Any] | None:
    """제목이 같은 초안이 이미 있으면 그 상태. 다시 서식을 입힐 때 같은 파일을 덮어쓰기 위함."""
    for path in sorted(out_dir.glob("*.json"), reverse=True):
        if path.name == LATEST_JSON_NAME or not path.with_suffix(".txt").is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            found = data["draft"]["title"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if _title_key(found) == _title_key(title):
            return {**data, "text_path": str(path.with_suffix(".txt"))}
    return None


def _comparable(text: str) -> str:
    """서식 검증용: 태그·목록 기호·공백을 뺀 글자열."""
    text = strip_inline_tags(soften_angle_brackets(text))
    lines = [strip_bullet_mark(re.sub(r"^\s*#{1,6}\s+", "", x)) for x in text.split("\n")]
    return re.sub(r"\s+", "", "".join(lines))


def format_differences(
    original: str, draft: dict[str, Any], *, limit: int = 5
) -> list[str]:
    """원문과 서식 적용본의 본문 글자가 다른 곳을 짧게 돌려줍니다 (제목·함께 볼 글 제외)."""
    import difflib

    pieces = [draft.get("intro", "")]
    for sec in draft.get("sections") or []:
        pieces.append(sec.get("heading", ""))
        for group in [sec, *(sec.get("parts") or [])]:
            pieces += [group.get("name", ""), *(group.get("paragraphs") or []), *(group.get("bullets") or [])]
    pieces.append(draft.get("outro", ""))
    src = _comparable(original)
    out = _comparable("\n".join(pieces))
    diffs: list[str] = []
    matcher = difflib.SequenceMatcher(None, src, out, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            continue
        before, after = src[i1:i2][:30], out[j1:j2][:30]
        if op == "delete":
            diffs.append(f"빠짐 「{before}」")
        elif op == "insert":
            diffs.append(f"추가됨 「{after}」")
        else:
            diffs.append(f"「{before}」→「{after}」")
    if len(diffs) > limit:
        diffs = diffs[:limit] + [f"외 {len(diffs) - limit}곳"]
    return diffs


def load_models(config: dict[str, Any]) -> list[str]:
    """config.yaml의 models 목록을 검증해 반환합니다."""
    raw = config.get("models")
    if not isinstance(raw, list) or not raw:
        raise ValueError("config.yaml에 models 목록이 필요합니다.")
    models = [str(item).strip() for item in raw if str(item).strip()]
    if not models:
        raise ValueError("config.yaml의 models가 비어 있습니다.")
    return models


def _error_code(exc: BaseException) -> int | None:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    match = re.search(r"\b([45]\d{2})\b", str(exc))
    if match:
        return int(match.group(1))
    return None


def _error_message(exc: BaseException) -> str:
    message = getattr(exc, "message", None)
    if isinstance(message, str) and message.strip():
        return message
    return str(exc)


def classify_gemini_error(exc: BaseException) -> str:
    """Gemini 호출 오류를 폴백/재시도/치명으로 분류합니다."""
    msg = _error_message(exc)
    msg_l = msg.lower()
    code = _error_code(exc)

    if isinstance(exc, TimeoutError) or "timed out" in msg_l or "timeout" in msg_l:
        return _ERROR_FALLBACK

    if code in (429, 500, 503):
        return _ERROR_FALLBACK

    if code == 404 or "no longer available" in msg_l:
        return _ERROR_DEPRECATED

    if code == 400:
        return _ERROR_RETRY_SAME

    if isinstance(exc, json.JSONDecodeError):
        return _ERROR_RETRY_SAME

    if isinstance(exc, ValueError):
        text = str(exc)
        if (
            "JSON" in text
            or "파싱" in text
            or "비어" in text
            or "루트가 객체" in text
        ):
            return _ERROR_RETRY_SAME

    return _ERROR_FATAL


def call_with_model_fallback(
    label: str,
    models: list[str],
    fn,
    *,
    same_model_attempts: int = 2,
) -> tuple[Any, str]:
    """models 순서대로 호출합니다.

    - 429 / 500 / 503 / 시간 초과 → 다음 모델
    - 404 / no longer available → 경고 후 다음 모델
    - 400 / JSON 파싱 실패 → 같은 모델 1회 재시도 후 실패
    """
    if not models:
        raise ValueError("사용할 모델 목록이 비어 있습니다.")

    last_error: BaseException | None = None
    for model in models:
        attempts = 0
        while attempts < same_model_attempts:
            attempts += 1
            try:
                return fn(model), model
            except Exception as exc:  # noqa: BLE001 — 분류 후 폴백/재시도
                last_error = exc
                kind = classify_gemini_error(exc)
                if kind == _ERROR_DEPRECATED:
                    print(
                        f"경고: 모델 '{model}'을(를) 사용할 수 없습니다 "
                        f"(종료되었거나 404). config.yaml models에서 제거하세요: {exc}",
                        file=sys.stderr,
                    )
                    break
                if kind == _ERROR_FALLBACK:
                    print(
                        f"경고: {label} 모델 '{model}' 일시 실패 "
                        f"(한도/서버/시간 초과), 다음 모델 시도: {exc}",
                        file=sys.stderr,
                    )
                    break
                if kind == _ERROR_RETRY_SAME:
                    if attempts < same_model_attempts:
                        print(
                            f"경고: {label} 실패 "
                            f"(시도 {attempts}/{same_model_attempts}, 모델 {model}): {exc}",
                            file=sys.stderr,
                        )
                        continue
                    raise RuntimeError(
                        f"{label}에 실패했습니다 "
                        f"(모델 {model}, 재시도 후 실패): {exc}"
                    ) from exc
                raise RuntimeError(
                    f"{label}에 실패했습니다 (모델 {model}): {exc}"
                ) from exc

    assert last_error is not None
    raise RuntimeError(
        f"{label}에 실패했습니다 (모든 모델 실패): {last_error}"
    ) from last_error


def generate_draft_with_retry(
    topic: str,
    notes: str | None,
    *,
    models: list[str],
    prompt_template: str,
    api_key: str,
    blog_posts: list[dict[str, str]] | None = None,
    research: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """초안 생성. 모델 목록 폴백/재시도 후 (draft, used_model)을 반환합니다."""
    return call_with_model_fallback(
        "초안 생성",
        models,
        lambda model: generate_draft(
            topic,
            notes,
            model=model,
            prompt_template=prompt_template,
            api_key=api_key,
            blog_posts=blog_posts,
            research=research,
        ),
    )


def research_with_fallback(
    topic: str,
    notes: str | None,
    *,
    models: list[str],
    api_key: str,
) -> dict[str, Any] | None:
    """자료조사. 모든 모델이 실패하면 경고만 남기고 None (초안 생성은 계속)."""
    try:
        research, used_model = call_with_model_fallback(
            "자료조사",
            models,
            lambda model: research_topic(
                topic, notes, model=model, api_key=api_key
            ),
        )
    except Exception as exc:  # noqa: BLE001 — 자료조사는 실패해도 진행
        print(
            f"경고: 자료조사에 실패해 메모만으로 초안을 만듭니다: {exc}",
            file=sys.stderr,
        )
        return None
    research["model"] = used_model
    return research


NAME_CHECK_INSTRUCTIONS = """너는 발행 직전 블로그 글의 이름 확인 담당이다. Google 검색으로 한국 공식 페이지(제조사·판매사 한국 사이트, 정부, 기관)를 찾아 아래 글과 대조한다.
먼저 이 글 주제의 한국 공식 페이지를 찾고, 그 페이지에 적힌 이름과 글에 적힌 이름을 하나씩 맞춰 본다.

[볼 것]
- 제품·게임 모드·기능·메뉴·제도·서류의 한국어 정식 이름
[보지 않을 것]
- 띄어쓰기만 다르거나 흔히 줄여 부르는 말, 말투, 수치, 추천 이유

공식 페이지에 다른 이름으로 적힌 것만 쓴다. 추측이면 쓰지 않는다. 한 줄에 하나씩 이렇게만 쓴다:
글에 있는 이름 => 공식 이름 | 근거가 된 페이지 이름
이름만 쓰고 앞뒤 문장은 붙이지 않는다. 틀린 것이 없으면 "없음"이라고만 쓴다.

[글]
"""
MAX_NAME_CHARS = 30
_NAME_FIX_RE = re.compile(r"^[-*\s]*(.+?)\s*=>\s*(.+?)\s*\|\s*(\S.*)$")
# 받침에 따라 바뀌는 조사 (받침 있을 때, 없을 때)
_PARTICLES = (("으로", "로"), ("이나", "나"), ("이랑", "랑"), ("이라", "라"), ("은", "는"), ("이", "가"), ("을", "를"), ("과", "와"))


def parse_name_fixes(answer: str, *, text: str, notes: str | None) -> list[dict[str, str]]:
    """대조 답에서 바꿔도 되는 이름만 고른다. 글쓴이가 메모에 쓴 말과 숫자가 달라지는 것은 두지 않는다."""
    fixes: list[dict[str, str]] = []
    own_words = _title_key(notes)
    for line in answer.splitlines():
        match = _NAME_FIX_RE.match(line)
        if not match:
            continue
        old, right, source = (part.strip(" \"'`*「」『』") for part in match.groups())
        if not old or not right or max(len(old), len(right)) > MAX_NAME_CHARS:
            continue
        if _title_key(old) == _title_key(right) or old not in text:
            continue
        if re.findall(r"\d+", old) != re.findall(r"\d+", right) or _title_key(old) in own_words:
            continue
        if all(old != fix["old"] for fix in fixes):
            fixes.append({"old": old, "new": right, "source": source})
    return fixes


def _final_consonant(word: str) -> int | None:
    """마지막 글자의 받침 번호 (없으면 0, 한글이 아니면 None)."""
    code = ord(word[-1]) - 0xAC00
    return code % 28 if 0 <= code < 11172 else None


def _fit_particle(name: str, particle: str) -> str:
    final = _final_consonant(name)
    for closed, opened in _PARTICLES:
        if particle in (closed, opened) and final is not None:
            if closed == "으로" and final == 8:  # ㄹ 받침 + 로
                return opened
            return closed if final else opened
    return particle


def apply_name_fixes(draft: dict[str, Any], fixes: list[dict[str, str]]) -> dict[str, Any]:
    """초안 글자 전체에서 이름을 바꾸고 뒤따르는 조사를 맞춘다. 링크 글은 그대로 둔다."""
    if not fixes:
        return draft
    by_old = {fix["old"]: fix["new"] for fix in fixes}
    # 이미 맞는 이름이 함께 걸리면 그대로 두려고 새 이름도 패턴에 넣는다
    names = sorted({*by_old, *by_old.values()}, key=len, reverse=True)
    particles = "|".join(p for pair in _PARTICLES for p in pair)
    pattern = re.compile(
        "(" + "|".join(map(re.escape, names)) + r")((?:</?[^<>]+>)*)(?:(" + particles + r")(?![가-힣]))?"
    )

    def swap(match: re.Match[str]) -> str:
        name, tags, particle = match.group(1), match.group(2), match.group(3) or ""
        if name not in by_old:
            return match.group(0)
        return by_old[name] + tags + (_fit_particle(by_old[name], particle) if particle else "")

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return pattern.sub(swap, value)
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value

    return {k: v if k in ("related_posts", "category") else walk(v) for k, v in draft.items()}


def check_names(
    draft: dict[str, Any], notes: str | None, *, model: str, api_key: str
) -> list[dict[str, str]]:
    """완성된 초안의 이름을 Google 검색으로 공식 페이지와 대조해 바꿀 것을 반환합니다."""
    from google import genai
    from google.genai import types

    text = draft_search_text(draft)
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=NAME_CHECK_INSTRUCTIONS + strip_inline_tags(text),
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )
    answer = (getattr(response, "text", None) or "").strip()
    if not answer:
        raise ValueError("이름 대조 응답이 비어 있습니다.")
    return parse_name_fixes(answer, text=strip_inline_tags(text), notes=notes)


def check_names_with_fallback(
    draft: dict[str, Any], notes: str | None, *, models: list[str], api_key: str
) -> list[dict[str, str]]:
    """이름 대조. 실패하면 경고만 남기고 초안은 그대로 둔다."""
    try:
        fixes, _ = call_with_model_fallback(
            "이름 대조",
            models,
            lambda model: check_names(draft, notes, model=model, api_key=api_key),
        )
    except Exception as exc:  # noqa: BLE001 — 대조는 실패해도 진행
        print(f"경고: 이름 대조에 실패해 초안을 그대로 둡니다: {exc}", file=sys.stderr)
        return []
    return fixes


REVIEW_INSTRUCTIONS = """너는 발행 직전 블로그 글의 검수 담당이다. 읽는 사람이 글대로 따라 했다가 손해를 보는 곳만 찾는다.

[순서]
1. 글에서 독자가 그대로 따라 하거나 믿고 결정할 문장을 고른다: 할 일·순서, 되는 것과 안 되는 것, 초기화되거나 지워지는 것, 돈·기한·자격.
2. 그 문장마다 Google 검색으로 공식 안내(제조사·정부·기관)를 찾아 맞춰 본다.
3. 공식 안내와 어긋나거나, 중요한 말이 빠져서 반대로 읽히는 문장만 적는다.

[적지 않을 것]
- 글쓴이가 직접 겪은 일, 의견, 추천, 말투, 띄어쓰기
- 따라 해도 손해가 없는 작은 수치 차이, 공식 안내에서 찾지 못한 것
- 이미 글 안에 바르게 적혀 있는 내용

많아도 3개까지. 한 줄에 하나씩 이렇게만 쓴다:
글에 있는 문장 그대로 => 고친 문장 | 따라 하면 생기는 문제 | 근거가 된 페이지 이름
고친 문장은 원래 말투로 쓰고 필요한 것만 바꾼다. 없으면 "없음"이라고만 쓴다.

[글]
"""
REVIEW_RECHECK_INSTRUCTIONS = """블로그 글을 검수한 사람이 아래처럼 고치자고 했다. 검수가 틀렸을 수도 있다. 하나씩 Google 검색으로 공식 안내를 직접 찾아 확인한다.
- "그런 기능·메뉴가 없다", "안 된다"는 지적은 공식 안내에 정말 없는지 먼저 찾아본다. 있으면 틀린 지적이다.
- 원래 문장이 공식 안내로도 맞으면 틀린 지적이다. 확인할 공식 안내를 못 찾아도 틀린 지적으로 본다.
번호마다 한 줄씩 이렇게만 쓴다:
번호 | 맞음 또는 틀림 | 까닭 한 줄

"""
_REVIEW_RE = re.compile(r"^[-*\s\d.]*(.+?)\s*=>\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(\S.*)$")


def _grounded_text(prompt: str, *, model: str, api_key: str) -> str:
    """Google 검색을 붙여 물어본 답 글자."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)  # 변수로 잡아 두지 않으면 답이 오기 전에 연결이 닫힌다
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )
    answer = (getattr(response, "text", None) or "").strip()
    if not answer:
        raise ValueError("검수 응답이 비어 있습니다.")
    return answer


def parse_review(answer: str, *, text: str) -> list[dict[str, str]]:
    """검수 답에서 글에 실제로 있는 문장을 짚은 것만 고른다."""
    found: list[dict[str, str]] = []
    for line in answer.splitlines():
        match = _REVIEW_RE.match(line.strip())
        if not match:
            continue
        old, new, why, source = (part.strip(" \"`*") for part in match.groups())
        if old and new and old != new and old in text:
            found.append({"old": old, "new": new, "why": why, "source": source})
    return found[:3]


def agreed_review(first: list[dict[str, str]], second: list[dict[str, str]]) -> list[dict[str, str]]:
    """두 번 검수해서 같은 문장을 두 번 다 짚은 것만 남긴다."""
    return [a for a in first if any(a["old"] in b["old"] or b["old"] in a["old"] for b in second)]


def recheck_review(items: list[dict[str, str]], answer: str) -> list[dict[str, str]]:
    """다시 확인한 답에서 "맞음"이라고 한 것만 남긴다."""
    right = set(re.findall(r"^[\s*-]*(\d+)[.\s*]*\|[\s*]*맞음", answer, re.M))
    return [item for i, item in enumerate(items, 1) if str(i) in right]


def review_draft(draft: dict[str, Any], *, model: str, api_key: str) -> list[dict[str, str]]:
    """완성된 글을 두 번 검수하고, 겹친 지적만 한 번 더 확인해 남깁니다. 글은 고치지 않습니다."""
    from concurrent.futures import ThreadPoolExecutor

    text = strip_inline_tags(draft_search_text(draft))
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(
            lambda _: parse_review(_grounded_text(REVIEW_INSTRUCTIONS + text, model=model, api_key=api_key), text=text),
            range(2),
        )
    items = agreed_review(first, second)
    if not items:
        return []
    listing = "\n".join(
        f"{i}. 원래 문장: {x['old']}\n   고친 문장: {x['new']}\n   까닭: {x['why']} ({x['source']})" for i, x in enumerate(items, 1)
    )
    return recheck_review(items, _grounded_text(REVIEW_RECHECK_INSTRUCTIONS + listing, model=model, api_key=api_key))


def review_draft_with_fallback(draft: dict[str, Any], *, models: list[str], api_key: str) -> list[dict[str, str]]:
    """검수. 실패하면 경고만 남긴다."""
    try:
        items, _ = call_with_model_fallback(
            "검수", models, lambda model: review_draft(draft, model=model, api_key=api_key)
        )
    except Exception as exc:  # noqa: BLE001 — 검수는 실패해도 초안은 나온다
        print(f"경고: 검수에 실패해 건너뜁니다: {exc}", file=sys.stderr)
        return []
    return items


def left_review(items: Any, draft: dict[str, Any]) -> list[dict[str, str]]:
    """수정한 뒤에도 글에 그대로 남아 있는 지적."""
    text = strip_inline_tags(draft_search_text(draft))
    return [x for x in items if isinstance(x, dict) and str(x.get("old") or "\0") in text] if isinstance(items, list) else []


def revise_draft_with_retry(
    request: str,
    latest: dict[str, Any],
    *,
    models: list[str],
    prompt_template: str,
    api_key: str,
    titles_only: bool = False,
    blog_posts: list[dict[str, str]] | None = None,
) -> tuple[dict[str, Any], str, str]:
    """수정. 모델 목록 폴백/재시도 후 (draft, changes_summary, used_model)을 반환합니다."""
    result, used_model = call_with_model_fallback(
        "초안 수정",
        models,
        lambda model: revise_draft(
            request,
            latest,
            model=model,
            prompt_template=prompt_template,
            api_key=api_key,
            titles_only=titles_only,
            blog_posts=blog_posts,
        ),
    )
    draft, summary = result
    return draft, summary, used_model


# ---------------------------------------------------------------------------
# 렌더링 / 마크다운 정리
# ---------------------------------------------------------------------------

def strip_inline_tags(text: str) -> str:
    """txt용: <b>/<hl> 및 기타 태그를 제거하고 내용만 남깁니다."""
    text = re.sub(r"<b>(.*?)</b>", r"\1", text, flags=re.I | re.DOTALL)
    text = re.sub(r"<hl>(.*?)</hl>", r"\1", text, flags=re.I | re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    return text


def html_escape_text(text: str) -> str:
    return xml_escape(text, {"\"": "&quot;", "'": "&#39;"})


def html_inline(text: str) -> str:
    """허용 태그 <b>/<hl>만 HTML로 변환하고 나머지는 이스케이프합니다."""
    pattern = re.compile(r"<(b|hl)>(.*?)</\1>", re.I | re.DOTALL)
    parts: list[str] = []
    pos = 0
    for match in pattern.finditer(text):
        parts.append(html_escape_text(text[pos:match.start()]))
        tag = match.group(1).lower()
        inner = html_inline(match.group(2))
        if tag == "b":
            parts.append(f"<b>{inner}</b>")
        else:
            # 형광펜은 굵게보다 한 단계 위 강조: 형광펜 + 굵게
            if not re.fullmatch(r"<b>.*</b>", inner, re.DOTALL):
                inner = f"<b>{inner}</b>"
            parts.append(
                f'<span style="{HIGHLIGHT_STYLE}">{inner}</span>'
            )
        pos = match.end()
    parts.append(html_escape_text(text[pos:]))
    # 남은 기타 태그는 이스케이프된 채로 두되, 실수로 남은 raw 태그 제거
    return "".join(parts)


_LABEL_RE = re.compile(r"^([^:<>\n]{1,25}?)(\s*):(?!//)")


def auto_bold_label(item: str) -> str:
    """목록 항목의 "항목명: 설명"에서 항목명을 굵게 합니다(이미 강조가 있으면 그대로)."""
    if item.lower().startswith(("<b>", "<hl>")) or item.startswith("["):
        return item
    match = _LABEL_RE.match(item)
    if not match or not match.group(1).strip():
        return item
    label = match.group(1).strip()
    return f"<b>{label}</b>{item[match.end(1):]}"


def auto_bold_questions(text: str) -> str:
    """"Q. 질문" 줄을 굵게 합니다(이미 강조가 있으면 그대로)."""
    lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("Q.") and "<b>" not in stripped.lower():
            line = line.replace(stripped, f"<b>{stripped}</b>", 1)
        lines.append(line)
    return "\n".join(lines)


def clean_markdown(text: str) -> str:
    """스마트에디터용으로 마크다운·금지 태그 잔여물을 일반 텍스트로 정리합니다."""
    lines: list[str] = []
    for line in text.splitlines():
        # 제목 마크다운 (# ...) → 내용만
        stripped = re.sub(r"^#{1,6}\s+", "", line)
        lines.append(stripped)
    text = "\n".join(lines)

    # [텍스트](링크) → 텍스트 링크
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 \2", text)

    # 인라인 코드 백틱 제거
    text = text.replace("`", "")

    # 굵게/기울임 마커 제거 (쌍으로 감싼 경우와 단독 잔여물)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = text.replace("**", "").replace("__", "")

    # <b>/<hl> 및 기타 HTML 태그 제거 (내용은 유지)
    text = strip_inline_tags(text)

    # 연속 빈 줄 과다 정리 (3줄 이상 → 2줄)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def split_paragraphs(text: str) -> list[str]:
    """빈 줄로 나뉜 문단을 나눕니다 (intro/outro에 문단이 여러 개일 때)."""
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def _is_ordered_list(items: list[str]) -> bool:
    if not items:
        return False
    return all(re.match(r"^\d+[\.\)]\s+", strip_inline_tags(item)) for item in items)


def _strip_list_marker(item: str) -> str:
    return re.sub(r"^\d+[\.\)]\s+", "", item).strip()


def render_post(
    draft: dict[str, Any],
    style: dict[str, Any],
    *,
    changes_summary: str | None = None,
    model_used: str | None = None,
    research: dict[str, Any] | None = None,
    version: int = 1,
    notes_mode: str | None = None,
) -> str:
    """JSON 초안 + style.yaml → 붙여넣기용 일반 텍스트.

    기본 규칙:
    - 소제목·Q&A(목록) 줄: Gemini 텍스트 그대로 (이모지 포함, 렌더러가 기호 추가 안 함)
    - 소제목 앞뒤 빈 줄, 문단 사이 빈 줄은 style.yaml
    - 이미지 위치 표시는 style에서 끈 경우 생략
    - 맨 위 게시판 줄, 사용한 모델 줄, 수정본이면 "바뀐 곳: ..." (제목 후보 위)
    - 메모와 자료조사가 어긋난 중요한 값이 있으면 "확인할 것: ..." 줄 (본문에는 표시하지 않음)
    - 구분선 아래는 제목 없이 도입부터 바로 시작
    """
    heading_cfg = style.get("heading") or {}
    para_cfg = style.get("paragraph") or {}
    image_cfg = style.get("image_placeholder") or {}

    blank_before = int(heading_cfg.get("blank_lines_before", 1))
    blank_after = int(heading_cfg.get("blank_lines_after", 1))
    blank_between = int(para_cfg.get("blank_lines_between", 1))
    image_enabled = bool(image_cfg.get("enabled", False))
    image_text = str(image_cfg.get("text", "[이미지]"))

    lines: list[str] = []

    def append_blank(n: int) -> None:
        for _ in range(n):
            lines.append("")

    def ensure_trailing_blanks(n: int) -> None:
        """현재 끝에 빈 줄이 n개가 되도록 맞춤 (이미 있으면 추가하지 않음)."""
        if n <= 0:
            return
        trailing = 0
        for item in reversed(lines):
            if item == "":
                trailing += 1
            else:
                break
        if not lines:
            return
        need = n - trailing
        if need > 0:
            append_blank(need)

    # 제목은 구분선 위 제목 후보에만 둔다 (본문에 다시 쓰지 않음)
    title = draft["title"].strip()

    for i, para in enumerate(split_paragraphs(draft["intro"])):
        if i > 0:
            append_blank(blank_between)
        lines.append(para)

    for section in draft["sections"]:
        ensure_trailing_blanks(blank_before)
        # 소제목: Gemini가 준 문자열 그대로 (이모지·기호 보존, 렌더러 추가 없음)
        heading = section["heading"].strip()
        if heading:
            lines.append(heading)
            append_blank(blank_after)

        para_texts = [p.strip() for p in section.get("paragraphs", []) if p.strip()]
        for i, para in enumerate(para_texts):
            if i > 0:
                append_blank(blank_between)
            lines.append(para)

        # Q&A·목록: Gemini 텍스트 그대로 (앞에 -, · 등을 붙이지 않음)
        bullets = [b.strip() for b in section.get("bullets", []) if b.strip()]
        if bullets:
            if para_texts:
                append_blank(blank_between)
            for item in bullets:
                lines.append(item)

        for part in section.get("parts") or []:
            ensure_trailing_blanks(1)
            if part["name"]:
                lines.append(part["name"])
            for i, para in enumerate(part["paragraphs"]):
                if i > 0:
                    append_blank(blank_between)
                lines.append(para)
            lines.extend(part["bullets"])

        if image_enabled:
            append_blank(blank_between)
            lines.append(image_text)

    for i, para in enumerate(split_paragraphs(draft["outro"])):
        ensure_trailing_blanks(blank_between)
        lines.append(para)

    related = draft.get("related_posts") or []
    if related:
        ensure_trailing_blanks(blank_between)
        lines.append(RELATED_SECTION_TITLE)
        for post in related:
            lead = str(post.get("lead") or post.get("title") or "").strip()
            url = clean_post_url(str(post.get("url") or ""))
            if lead:
                lines.append(lead)
            if url:
                lines.append(url)
            append_blank(blank_between)

    body = clean_markdown("\n".join(lines)).rstrip("\n") + "\n"

    candidates = draft.get("title_candidates")
    if not isinstance(candidates, list):
        candidates = []
    candidates = [str(c).strip() for c in candidates if str(c).strip()]
    if title and title not in candidates:
        # 본문에 제목이 없으므로, 확정 제목은 제목 후보 맨 앞에 꼭 둔다
        candidates = [title] + candidates[:2]

    header_parts: list[str] = []
    category = str(draft.get("category") or "").strip()
    if category:
        header_parts.append(f"{BOARD_PREFIX} {category}")
    model_name = (model_used or "").strip()
    if model_name:
        header_parts.append(f"{MODEL_PREFIX} {model_name}")
    if version > 1:
        header_parts.append(f"{VERSION_PREFIX} {version}")
    if notes_mode in NOTES_MODE_LABELS:
        header_parts.append(f"{NOTES_PREFIX} {NOTES_MODE_LABELS[notes_mode]}")
    if research is not None:
        if research.get("summary"):
            header_parts.append(f"{RESEARCH_PREFIX} 웹 검색 반영")
        else:
            header_parts.append(f"{RESEARCH_PREFIX} 실패 - 메모만 사용")
    for check in draft.get("fact_checks") or []:
        header_parts.append(f"{FACT_CHECKS_PREFIX} {check}")
    if header_parts:
        header_parts.append("")
    summary = (changes_summary or "").strip()
    if summary:
        header_parts.append(f"{CHANGES_PREFIX} {summary}")
        header_parts.append("")
    header_parts.extend(candidates)
    header = "\n".join(header_parts) + f"\n\n{TITLE_CANDIDATES_SEPARATOR}\n\n"
    return header + body


_NUMBERED_LINE_RE = re.compile(r"^(?:<[^<>]+>)*\d{1,2}[.)]\s")


def render_post_html(draft: dict[str, Any], style: dict[str, Any]) -> str:
    """네이버 PC 에디터 붙여넣기용 HTML 조각 (html/body 없음).

    - 문단 사이 빈 줄 1개, 소제목 앞 2개·뒤 1개 (<p><br></p>)
    - 본문 글자 크기 미지정, 소제목만 24px
    - 제목·제목 후보·게시판·바뀐 곳 줄은 넣지 않음 (본문부터 시작)
    - 섹션 구분선은 style.section_divider (기본 끔)
    - 본문 끝 → <hr> → 함께보면 좋은글 → lead+빈줄
    """
    image_cfg = style.get("image_placeholder") or {}
    divider_cfg = style.get("section_divider") or {}
    image_enabled = bool(image_cfg.get("enabled", False))
    image_text = str(image_cfg.get("text", "[이미지]"))
    section_hr = bool(divider_cfg.get("enabled", False))

    chunks: list[str] = []

    def add_blank(n: int = 1) -> None:
        for _ in range(n):
            chunks.append(HTML_BLANK)

    def add_paragraph(text: str) -> None:
        lines = auto_bold_questions(text).split("\n")
        # 문단 안 줄바꿈은 <p>를 나눠 살린다. 강조가 여러 줄에 걸쳐 있으면 나누지 않는다
        if any(x.lower().count(f"<{t}>") != x.lower().count(f"</{t}>") for x in lines for t in ("b", "hl")):
            lines = ["\n".join(lines)]
        chunks.extend(f"<p>{html_inline(x)}</p>" for x in lines)

    def add_heading(text: str) -> None:
        chunks.append(
            f'<p><span style="font-size:24px;"><b>{html_inline(text)}</b></span></p>'
        )

    def add_bullets(items: list[str]) -> None:
        """번호 줄과 일반 항목이 섞여 있으면 번호 줄을 작은 제목으로 빼고 그 아래만 목록으로 만든다."""
        numbered = [bool(_NUMBERED_LINE_RE.match(item)) for item in items]
        if all(numbered) or not any(numbered):
            add_list(items)
            return
        group: list[str] = []
        for i, item in enumerate(items):
            if not numbered[i]:
                group.append(item)
                continue
            if group:
                add_list(group)
                group = []
            if i > 0:
                add_blank(1)
            add_paragraph(f"<b>{strip_inline_tags(item)}</b>")
        if group:
            add_list(group)

    def add_list(items: list[str]) -> None:
        ordered = _is_ordered_list(items)
        tag = "ol" if ordered else "ul"
        chunks.append(f"<{tag}>")
        for item in items:
            content = _strip_list_marker(item) if ordered else item
            content = auto_bold_questions(auto_bold_label(content))
            chunks.append(f"<li>{html_inline(content)}</li>")
        chunks.append(f"</{tag}>")

    # 제목은 네이버 제목 칸에 따로 넣으므로 본문 HTML에는 넣지 않음

    for i, para in enumerate(split_paragraphs(draft.get("intro", ""))):
        if i > 0:
            add_blank(1)
        add_paragraph(para)

    sections = draft.get("sections") or []
    for idx, section in enumerate(sections):
        if section_hr and idx > 0:
            chunks.append("<hr>")

        heading = str(section.get("heading") or "").strip()
        if heading:
            add_blank(2)
            add_heading(heading)
            add_blank(1)
        elif chunks:
            add_blank(1)

        para_texts = [
            p.strip() for p in (section.get("paragraphs") or []) if str(p).strip()
        ]
        for i, para in enumerate(para_texts):
            if i > 0:
                add_blank(1)
            add_paragraph(para)

        bullets = [
            b.strip() for b in (section.get("bullets") or []) if str(b).strip()
        ]
        if bullets:
            if para_texts:
                add_blank(1)
            add_bullets(bullets)

        for i, part in enumerate(section.get("parts") or []):
            if i > 0 or para_texts or bullets:
                add_blank(1)
            if part["name"]:
                chunks.append(
                    f'<p><span style="font-size:19px;"><b>{html_inline(part["name"])}</b></span></p>'
                )
            for j, para in enumerate(part["paragraphs"]):
                if j > 0:
                    add_blank(1)
                add_paragraph(para)
            if part["bullets"]:
                add_bullets(part["bullets"])

        if image_enabled:
            add_blank(1)
            add_paragraph(image_text)

    for para in split_paragraphs(draft.get("outro", "")):
        add_blank(1)
        add_paragraph(para)

    related = draft.get("related_posts") or []
    if related:
        chunks.append("<hr>")
        add_paragraph(RELATED_SECTION_TITLE)
        for post in related:
            lead = str(post.get("lead") or post.get("title") or "").strip()
            url = clean_post_url(str(post.get("url") or ""))
            if lead:
                add_paragraph(lead)
            if url:
                safe = html_escape_text(url)
                chunks.append(f'<p><a href="{safe}">{safe}</a></p>')
            add_blank(1)

    return "\n".join(chunks) + ("\n" if chunks else "")


def slugify_title(title: str, max_len: int = 40) -> str:
    """파일명용 제목 일부: 공백→하이픈, 경로/구두점 제거."""
    s = title.strip()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r'[\\/:*?"<>|!.,;\'()\[\]{}]', "", s)
    s = s.strip("-")
    if not s:
        s = "draft"
    return s[:max_len]


def output_path(
    out_dir: Path,
    title: str,
    mode: str = DEFAULT_MODE,
    when: date | None = None,
    version: int = 1,
) -> Path:
    """새 글 파일 경로. 수정본은 같은 파일을 덮어쓰므로 version은 파일명에 넣지 않는다."""
    day = (when or date.today()).strftime("%Y%m%d")
    return out_dir / f"{day}-{mode}-{slugify_title(title)}.txt"


def latest_text_path(out_dir: Path, latest: dict[str, Any]) -> Path | None:
    """latest.json이 가리키는 txt 경로 (out_dir 기준). 없으면 None."""
    raw = latest.get("text_path")
    if not raw:
        return None
    return out_dir / Path(str(raw)).name


def remove_draft_files(text_path: Path) -> list[Path]:
    """초안 txt와 같은 이름의 html을 지우고, 지운 파일 목록을 반환합니다."""
    removed: list[Path] = []
    for path in (text_path, text_path.with_suffix(".html"), text_path.with_suffix(".json")):
        if path.is_file():
            path.unlink()
            removed.append(path)
    return removed


SHARED_DRAFT_FILES = (LATEST_JSON_NAME, PREVIEW_HTML_NAME, LINKS_TXT_NAME)  # links.txt는 예전 파일 정리용


def find_drafts(out_dir: Path, keyword: str) -> list[Path]:
    """drafts/*.txt 중 파일명에 keyword(공백은 -로)가 들어간 것."""
    key = re.sub(r"\s+", "-", keyword.strip())
    return sorted(
        p
        for p in out_dir.glob("*.txt")
        if p.name != LINKS_TXT_NAME and key in p.name
    )


def done_draft(out_dir: Path, keyword: str | None) -> list[Path]:
    """발행한 초안을 drafts/에서 지웁니다.

    keyword가 없으면 latest.json이 가리키는 최근 글, 있으면 파일명에 keyword가 든 글 1개.
    지운 글이 최근 글이면 latest.json·preview.html도 지운다.
    """
    latest: dict[str, Any] = {}
    if latest_json_path(out_dir).is_file():
        latest = load_latest(out_dir)
    current = latest_text_path(out_dir, latest) if latest else None

    if keyword and keyword.strip():
        matches = find_drafts(out_dir, keyword)
        if not matches:
            raise FileNotFoundError(f"'{keyword}'이(가) 들어간 초안이 없습니다.")
        if len(matches) > 1:
            names = "\n".join(f"- {m.name}" for m in matches)
            raise ValueError(f"'{keyword}'에 해당하는 초안이 여러 개입니다. 더 구체적으로:\n{names}")
        target = matches[0]
    else:
        if current is None:
            raise FileNotFoundError("최근 글(latest.json)이 없습니다. 지울 글 이름을 지정하세요.")
        target = current

    removed = remove_draft_files(target)
    if not removed:
        raise FileNotFoundError(f"초안 파일이 없습니다: {target.name}")
    if current is not None and target.name == current.name:
        for name in SHARED_DRAFT_FILES:
            shared = out_dir / name
            if shared.is_file():
                shared.unlink()
                removed.append(shared)
    return removed


def latest_json_path(out_dir: Path) -> Path:
    return out_dir / LATEST_JSON_NAME


def save_latest(
    out_dir: Path,
    *,
    topic: str,
    mode: str,
    notes: str | None,
    draft: dict[str, Any],
    version: int,
    text_path: Path | None = None,
    changes_summary: str | None = None,
    model_used: str | None = None,
    research: dict[str, Any] | None = None,
    name_fixes: list[dict[str, str]] | None = None,
    review: list[dict[str, str]] | None = None,
    requests: list[str] | None = None,
) -> Path:
    """가장 최근 글 JSON을 drafts/latest.json에 저장합니다."""
    payload: dict[str, Any] = {
        "topic": topic,
        "mode": mode,
        "notes": notes,
        "draft": draft,
        "version": version,
        "text_path": str(text_path) if text_path is not None else None,
    }
    if changes_summary:
        payload["changes_summary"] = changes_summary
    if model_used:
        payload["model"] = model_used
    if research:
        payload["research"] = research
    if name_fixes:
        payload["name_fixes"] = name_fixes
    if review:
        payload["review"] = review
    if requests:
        payload["requests"] = requests
    body = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path = latest_json_path(out_dir)
    path.write_text(body, encoding="utf-8")
    # 글마다 상태 파일(같은 이름 .json)도 남겨 --target으로 이전 글을 고칠 수 있게 한다
    if text_path is not None:
        (out_dir / Path(str(text_path)).with_suffix(".json").name).write_text(
            body, encoding="utf-8"
        )
    return path


def load_draft_state(out_dir: Path, target: str | None) -> dict[str, Any]:
    """수정할 글의 상태. target이 없으면 latest.json, 있으면 파일명에 target이 든 글의 .json."""
    if not target or not target.strip():
        return load_latest(out_dir)
    matches = find_drafts(out_dir, target)
    if not matches:
        raise FileNotFoundError(f"'{target}'이(가) 들어간 초안이 없습니다.")
    if len(matches) > 1:
        names = "\n".join(f"- {m.name}" for m in matches)
        raise ValueError(f"'{target}'에 해당하는 초안이 여러 개입니다. 더 구체적으로:\n{names}")
    state_path = matches[0].with_suffix(".json")
    if state_path.is_file():
        data = json.loads(state_path.read_text(encoding="utf-8"))
    else:
        data = load_latest(out_dir) if latest_json_path(out_dir).is_file() else {}
        current = latest_text_path(out_dir, data) if data else None
        if current is None or current.name != matches[0].name:
            raise FileNotFoundError(f"수정에 필요한 상태 파일이 없습니다: {state_path.name}")
    if not isinstance(data, dict):
        raise ValueError(f"상태 파일 형식이 올바르지 않습니다: {state_path.name}")
    data["text_path"] = str(matches[0])
    return data


def load_latest(out_dir: Path) -> dict[str, Any]:
    """drafts/latest.json을 읽습니다."""
    path = latest_json_path(out_dir)
    if not path.is_file():
        raise FileNotFoundError(
            f"최근 글 파일이 없습니다: {path} (먼저 초안을 생성하세요)"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"latest.json 파싱 실패: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("latest.json 루트가 객체가 아닙니다.")
    return data


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gemini로 네이버 블로그 초안을 생성·수정합니다.",
    )
    parser.add_argument(
        "topic",
        nargs="?",
        default=None,
        help="블로그 글 주제 (--revise 사용 시 생략)",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default=DEFAULT_MODE,
        help="용도 모드: search(검색 유입) | home(홈·이웃). 기본: search",
    )
    notes_group = parser.add_mutually_exclusive_group()
    notes_group.add_argument(
        "--notes",
        type=Path,
        default=None,
        help="참고 메모 텍스트 파일 경로",
    )
    notes_group.add_argument(
        "--notes-text",
        default=None,
        help="참고 메모 문자열 (--notes와 함께 쓸 수 없음)",
    )
    parser.add_argument(
        "--done",
        nargs="?",
        const="",
        default=None,
        metavar="KEYWORD",
        help="발행한 초안을 drafts/에서 삭제 (생략 시 최근 글, KEYWORD는 파일명 일부)",
    )
    format_group = parser.add_mutually_exclusive_group()
    format_group.add_argument(
        "--format-text",
        default=None,
        metavar="TEXT",
        help="완성된 글에 서식만 입힘 (글자는 그대로, AI·API 키 없이 동작, topic은 제목으로 선택)",
    )
    format_group.add_argument(
        "--format-file",
        type=Path,
        default=None,
        metavar="PATH",
        help="--format-text와 같지만 텍스트 파일에서 읽음",
    )
    parser.add_argument(
        "--no-research",
        action="store_true",
        help="웹 검색 자료조사 단계를 건너뜀 (새 글일 때)",
    )
    parser.add_argument(
        "--revise",
        metavar="REQUEST",
        default=None,
        help="drafts/latest.json 기준으로 수정 (파일 지정 불필요)",
    )
    parser.add_argument(
        "--target",
        metavar="KEYWORD",
        default=None,
        help="--revise·--format-*와 함께: 파일명에 KEYWORD가 든 글을 고치거나 덮어씀",
    )
    parser.add_argument(
        "--titles-only",
        action="store_true",
        help="--revise와 함께: 본문은 유지하고 제목 후보만 다시 생성",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("drafts"),
        help="결과 저장 디렉터리 (기본: ./drafts)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config.yaml",
        help="모델 설정 YAML",
    )
    parser.add_argument(
        "--style",
        type=Path,
        default=ROOT / "style.yaml",
        help="렌더링 스타일 YAML",
    )
    parser.add_argument(
        "--prompt",
        type=Path,
        default=None,
        help="모드 규칙 파일 (생략 시 GUIDE.md의 해당 부분)",
    )
    args = parser.parse_args(argv)
    if args.done is not None:
        if args.revise is not None or args.topic:
            parser.error("--done은 주제나 --revise와 함께 쓰지 않습니다.")
        return args
    args.format_mode = args.format_text is not None or args.format_file is not None
    if args.format_mode:
        if args.titles_only:
            parser.error("--titles-only는 --revise와 함께 사용합니다.")
        if args.revise is not None:
            parser.error("--format-text/--format-file은 --revise와 함께 쓰지 않습니다.")
        return args
    if args.revise is None and not args.topic:
        parser.error("주제를 주거나 --revise를 사용하세요.")
    if args.revise is not None and args.topic:
        parser.error("--revise 사용 시 주제 인자는 넣지 마세요 (latest.json 사용).")
    if args.target is not None and args.revise is None:
        parser.error("--target은 --revise와 함께 사용합니다.")
    if args.titles_only and args.revise is None:
        parser.error("--titles-only는 --revise와 함께 사용합니다.")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.done is not None:
        try:
            removed = done_draft(args.out_dir, args.done)
        except (OSError, ValueError) as exc:
            print(f"오류: {exc}", file=sys.stderr)
            return 1
        for path in removed:
            print(f"삭제: {path}")
        return 0

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key and not args.format_mode:  # 서식만 입힐 때는 AI를 부르지 않는다
        print(
            "오류: 환경변수 GEMINI_API_KEY가 설정되어 있지 않습니다.",
            file=sys.stderr,
        )
        return 1

    out_dir: Path = args.out_dir
    changes_summary: str | None = None
    model_used: str | None = None
    research: dict[str, Any] | None = None
    version = 1
    target_path: Path | None = None  # 수정본이 덮어쓸 파일
    replaced_path: Path | None = None  # 같은 주제 새 글이 대체할 파일
    name_fixes: list[dict[str, str]] = []  # 공식 이름으로 바꾼 것
    review: list[dict[str, str]] = []  # 고치면 좋은 곳. 글은 그대로 두고 뷰어에 보여 준다

    try:
        config = load_yaml(args.config)
        style = load_yaml(args.style)
        models = load_models(config)
    except Exception as exc:  # noqa: BLE001
        print(f"오류: 설정 파일을 읽을 수 없습니다: {exc}", file=sys.stderr)
        return 1

    if args.format_mode:
        mode = args.mode
        try:
            if args.format_text is not None:
                source_text = args.format_text
            else:
                source_text = args.format_file.read_text(encoding="utf-8")
            if not source_text.strip():
                raise ValueError("서식을 입힐 글이 비어 있습니다.")
            blog_posts = fetch_blog_posts() if re.search(r"내부\s*링크", source_text) else []
            draft, notices = format_text(
                source_text, title_hint=args.topic, blog_posts=blog_posts
            )
            # 같은 글을 다시 입히면 파일 이름을 바꾸지 않고 덮어쓴다 (칠판의 '초안' 칸이 그대로 맞도록)
            if args.target:
                previous = load_draft_state(out_dir, args.target)
            else:
                previous = same_title_state(out_dir, draft["title"])
            if previous is not None:
                target_path = latest_text_path(out_dir, previous)
                version = int(previous.get("version") or 1) + 1
        except (OSError, TypeError, ValueError) as exc:
            print(f"오류: {exc}", file=sys.stderr)
            return 1
        changes_summary = " / ".join(["서식만 적용 (원문 글자 그대로)", *notices])
        topic = args.topic or draft["title"]
        notes = source_text
        text = render_post(
            draft, style, changes_summary=changes_summary, version=version
        )
        html = render_post_html(draft, style)
    elif args.revise is not None:
        try:
            latest = load_draft_state(out_dir, args.target)
        except (OSError, ValueError, FileNotFoundError) as exc:
            print(f"오류: {exc}", file=sys.stderr)
            return 1

        mode = str(latest.get("mode") or DEFAULT_MODE)
        if mode not in MODES:
            print(f"오류: latest.json의 mode가 올바르지 않습니다: {mode}", file=sys.stderr)
            return 1
        topic = str(latest.get("topic") or "")
        notes = latest.get("notes") if isinstance(latest.get("notes"), str) else None
        if isinstance(latest.get("research"), dict):
            research = latest["research"]
        target_path = latest_text_path(out_dir, latest)
        try:
            prev_version = int(latest.get("version") or 1)
        except (TypeError, ValueError):
            prev_version = 1
        version = prev_version + 1

        try:
            prompt_template = load_system_instructions(
                mode,
                mode_prompt_path=args.prompt,
            )
        except FileNotFoundError as exc:
            print(f"오류: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # noqa: BLE001
            print(f"오류: 설정 파일을 읽을 수 없습니다: {exc}", file=sys.stderr)
            return 1

        blog_posts = fetch_blog_posts()
        try:
            draft, changes_summary, model_used = revise_draft_with_retry(
                args.revise,
                latest,
                models=models,
                prompt_template=prompt_template,
                api_key=api_key,
                titles_only=args.titles_only,
                blog_posts=blog_posts,
            )
            text = render_post(
                draft,
                style,
                changes_summary=changes_summary,
                model_used=model_used,
                version=version,
                notes_mode=classify_notes(notes)[0],
            )
            html = render_post_html(draft, style)
        except Exception as exc:  # noqa: BLE001
            print(f"오류: {exc}", file=sys.stderr)
            return 1
    else:
        mode = args.mode
        topic = args.topic
        notes = None
        if args.notes_text is not None:
            notes = args.notes_text
        elif args.notes is not None:
            try:
                notes = args.notes.read_text(encoding="utf-8")
            except OSError as exc:
                print(f"오류: 메모 파일을 읽을 수 없습니다: {exc}", file=sys.stderr)
                return 1

        try:
            prompt_template = load_system_instructions(
                mode,
                mode_prompt_path=args.prompt,
            )
        except FileNotFoundError as exc:
            print(f"오류: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # noqa: BLE001
            print(f"오류: 설정 파일을 읽을 수 없습니다: {exc}", file=sys.stderr)
            return 1

        # 같은 주제로 다시 만든 새 글은 이전 초안을 대체한다 (이력은 git에 남음)
        if latest_json_path(out_dir).is_file():
            try:
                prev = load_latest(out_dir)
            except (OSError, ValueError):
                prev = {}
            if str(prev.get("topic") or "").strip() == topic.strip():
                replaced_path = latest_text_path(out_dir, prev)

        blog_posts = fetch_blog_posts()
        research_attempted = not args.no_research
        if research_attempted:
            print("자료조사 중 (Google 검색)...", file=sys.stderr)
            research = research_with_fallback(
                topic, notes, models=models, api_key=api_key
            )
        try:
            draft, model_used = generate_draft_with_retry(
                topic,
                notes,
                models=models,
                prompt_template=prompt_template,
                api_key=api_key,
                blog_posts=blog_posts,
                research=research,
            )
            if research:  # 검색이 되는 때만 대조한다
                print("이름 대조 중 (Google 검색)...", file=sys.stderr)
                name_fixes = check_names_with_fallback(
                    draft, notes, models=models, api_key=api_key
                )
                draft = apply_name_fixes(draft, name_fixes)
                for fix in name_fixes:
                    print(f"이름 고침: {fix['old']} -> {fix['new']}", file=sys.stderr)
            text = render_post(
                draft,
                style,
                model_used=model_used,
                research=(research or {}) if research_attempted else None,
                notes_mode=classify_notes(notes)[0],
            )
            html = render_post_html(draft, style)
        except Exception as exc:  # noqa: BLE001
            print(f"오류: {exc}", file=sys.stderr)
            return 1

    if args.revise is not None:
        review = left_review(latest.get("review"), draft)
    elif not args.format_mode:
        print("검수 중 (Google 검색)...", file=sys.stderr)
        review = review_draft_with_fallback(draft, models=models, api_key=api_key)
        for item in review:
            print(f"고치면 좋은 곳: {item['old']} => {item['new']} ({item['source']})", file=sys.stderr)

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        if target_path is not None:
            path = target_path
        else:
            path = output_path(out_dir, draft["title"], mode=mode)
        if replaced_path is not None and replaced_path.name != path.name:
            remove_draft_files(replaced_path)
        path.write_text(text, encoding="utf-8")
        html_path = path.with_suffix(".html")
        html_path.write_text(html, encoding="utf-8")
        preview_path = write_preview_html(
            out_dir, html, title=draft.get("title") or "미리보기"
        )
        save_latest(
            out_dir,
            topic=topic or draft["title"],
            mode=mode,
            notes=notes,
            draft=draft,
            version=version,
            text_path=path,
            changes_summary=changes_summary,
            model_used=model_used,
            research=research,
            name_fixes=name_fixes,
            review=review,
            requests=(
                [*saved_requests(latest), args.revise] if args.revise is not None else None
            ),
        )
    except OSError as exc:
        print(f"오류: 결과 파일을 저장할 수 없습니다: {exc}", file=sys.stderr)
        return 1

    # 같은 내용을 stdout에도 출력
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")
    print(f"\n저장됨: {path}", file=sys.stderr)
    print(f"html: {html_path}", file=sys.stderr)
    print(f"preview: {preview_path}", file=sys.stderr)
    print(f"latest: {latest_json_path(out_dir)}", file=sys.stderr)
    if model_used:
        print(f"model: {model_used}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
