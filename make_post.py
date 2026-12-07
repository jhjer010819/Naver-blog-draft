#!/usr/bin/env python3
"""네이버 블로그 초안 생성기.

주제(와 선택적 메모)를 Gemini로 JSON 초안으로 받고,
style.yaml 규칙으로 스마트에디터용 일반 텍스트를 만듭니다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

# ---------------------------------------------------------------------------
# 경로 / 스키마
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
MODES = ("search", "home")
DEFAULT_MODE = "search"

POST_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "required": ["title", "title_candidates", "intro", "sections", "outro"],
    "properties": {
        "title": {"type": "STRING"},
        "title_candidates": {
            "type": "ARRAY",
            "description": "제목 규칙을 따른 제목 후보 3개",
            "items": {"type": "STRING"},
            "minItems": 3,
            "maxItems": 3,
        },
        "intro": {"type": "STRING"},
        "sections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["heading", "paragraphs", "bullets"],
                "properties": {
                    "heading": {"type": "STRING"},
                    "paragraphs": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                    },
                    "bullets": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"},
                    },
                },
            },
        },
        "outro": {"type": "STRING"},
    },
}

TITLE_CANDIDATES_SEPARATOR = "----------"


# ---------------------------------------------------------------------------
# 설정 / 프롬프트
# ---------------------------------------------------------------------------

def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"YAML 루트가 객체가 아닙니다: {path}")
    return data


def load_prompt_template(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def prompt_path_for_mode(mode: str, root: Path | None = None) -> Path:
    """모드별 프롬프트 파일 경로 (prompt_search.txt / prompt_home.txt)."""
    if mode not in MODES:
        raise ValueError(f"지원하지 않는 모드입니다: {mode} (허용: {', '.join(MODES)})")
    base = root if root is not None else ROOT
    return base / f"prompt_{mode}.txt"


def build_prompt(template: str, topic: str, notes: str | None) -> str:
    if notes and notes.strip():
        notes_block = f"참고 메모:\n{notes.strip()}\n"
    else:
        notes_block = ""
    return template.format(topic=topic, notes_block=notes_block)


# ---------------------------------------------------------------------------
# Gemini 호출
# ---------------------------------------------------------------------------

def generate_draft(
    topic: str,
    notes: str | None,
    *,
    model: str,
    prompt_template: str,
    api_key: str,
) -> dict[str, Any]:
    """Gemini에 structured JSON 초안을 요청하고 dict로 반환합니다."""
    from google import genai
    from google.genai import types

    prompt = build_prompt(prompt_template, topic, notes)
    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=POST_SCHEMA,
        ),
    )

    text = (response.text or "").strip()
    if not text:
        raise ValueError("Gemini 응답이 비어 있습니다.")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini 응답 JSON 파싱 실패: {exc}") from exc

    return normalize_draft(data)


def normalize_draft(data: Any) -> dict[str, Any]:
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
        normalized_sections.append(
            {
                "heading": heading.strip(),
                "paragraphs": [str(p).strip() for p in paragraphs if str(p).strip()],
                "bullets": [str(b).strip() for b in bullets if str(b).strip()],
            }
        )

    title = data["title"].strip()
    raw_candidates = data.get("title_candidates")
    if not isinstance(raw_candidates, list):
        raw_candidates = []
    title_candidates = [
        str(c).strip() for c in raw_candidates if str(c).strip()
    ]
    if not title_candidates:
        title_candidates = [title]
    elif len(title_candidates) > 3:
        title_candidates = title_candidates[:3]

    return {
        "title": title,
        "title_candidates": title_candidates,
        "intro": data["intro"].strip(),
        "sections": normalized_sections,
        "outro": data["outro"].strip(),
    }


def generate_draft_with_retry(
    topic: str,
    notes: str | None,
    *,
    model: str,
    prompt_template: str,
    api_key: str,
    max_attempts: int = 2,
) -> dict[str, Any]:
    """API/JSON 실패 시 1회 재시도 후 명확한 에러로 종료하도록 호출합니다."""
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return generate_draft(
                topic,
                notes,
                model=model,
                prompt_template=prompt_template,
                api_key=api_key,
            )
        except Exception as exc:  # noqa: BLE001 — 재시도 후 사용자용 메시지로 변환
            last_error = exc
            if attempt < max_attempts:
                print(
                    f"경고: 초안 생성 실패 (시도 {attempt}/{max_attempts}): {exc}",
                    file=sys.stderr,
                )
    assert last_error is not None
    raise RuntimeError(
        f"초안 생성에 실패했습니다 (재시도 {max_attempts}회 모두 실패): {last_error}"
    ) from last_error


# ---------------------------------------------------------------------------
# 렌더링 / 마크다운 정리
# ---------------------------------------------------------------------------

def clean_markdown(text: str) -> str:
    """스마트에디터용으로 마크다운 잔여물을 일반 텍스트로 정리합니다."""
    lines: list[str] = []
    for line in text.splitlines():
        # 제목 마크다운 (# ...) → 내용만
        stripped = re.sub(r"^#{1,6}\s+", "", line)
        lines.append(stripped)
    text = "\n".join(lines)

    # [텍스트](링크) → 텍스트 링크
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 \2", text)

    # 인라인 코드 백틱 제거
    text = text.replace("`", "")

    # 굵게/기울임 마커 제거 (쌍으로 감싼 경우와 단독 잔여물)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = text.replace("**", "").replace("__", "")

    # 연속 빈 줄 과다 정리 (3줄 이상 → 2줄)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def render_post(draft: dict[str, Any], style: dict[str, Any]) -> str:
    """JSON 초안 + style.yaml → 붙여넣기용 일반 텍스트.

    기본 규칙:
    - 소제목·Q&A(목록) 줄: Gemini 텍스트 그대로 (이모지 포함, 렌더러가 기호 추가 안 함)
    - 소제목 앞뒤 빈 줄, 문단 사이 빈 줄은 style.yaml
    - 이미지 위치 표시는 style에서 끈 경우 생략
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

    title = draft["title"].strip()
    if title:
        lines.append(title)
        append_blank(blank_between)

    intro = draft["intro"].strip()
    if intro:
        lines.append(intro)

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

        if image_enabled:
            append_blank(blank_between)
            lines.append(image_text)

    outro = draft["outro"].strip()
    if outro:
        ensure_trailing_blanks(blank_between)
        lines.append(outro)

    body = clean_markdown("\n".join(lines))

    candidates = draft.get("title_candidates")
    if not isinstance(candidates, list):
        candidates = []
    candidates = [str(c).strip() for c in candidates if str(c).strip()]
    if not candidates and title:
        candidates = [title]

    header = "\n".join(candidates) + f"\n\n{TITLE_CANDIDATES_SEPARATOR}\n\n"
    return header + body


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
) -> Path:
    day = (when or date.today()).strftime("%Y%m%d")
    return out_dir / f"{day}-{mode}-{slugify_title(title)}.txt"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gemini로 네이버 블로그 초안을 생성합니다.",
    )
    parser.add_argument("topic", help="블로그 글 주제")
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
        help="프롬프트 템플릿 파일 (생략 시 prompt_{mode}.txt)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print(
            "오류: 환경변수 GEMINI_API_KEY가 설정되어 있지 않습니다.",
            file=sys.stderr,
        )
        return 1

    prompt_path = args.prompt if args.prompt is not None else prompt_path_for_mode(args.mode)

    try:
        config = load_yaml(args.config)
        style = load_yaml(args.style)
        prompt_template = load_prompt_template(prompt_path)
    except Exception as exc:  # noqa: BLE001
        print(f"오류: 설정 파일을 읽을 수 없습니다: {exc}", file=sys.stderr)
        return 1

    model = config.get("model")
    if not model or not isinstance(model, str):
        print("오류: config.yaml에 model이 필요합니다.", file=sys.stderr)
        return 1

    notes: str | None = None
    if args.notes_text is not None:
        notes = args.notes_text
    elif args.notes is not None:
        try:
            notes = args.notes.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"오류: 메모 파일을 읽을 수 없습니다: {exc}", file=sys.stderr)
            return 1

    try:
        draft = generate_draft_with_retry(
            args.topic,
            notes,
            model=model,
            prompt_template=prompt_template,
            api_key=api_key,
        )
        text = render_post(draft, style)
    except Exception as exc:  # noqa: BLE001
        print(f"오류: {exc}", file=sys.stderr)
        return 1

    out_dir: Path = args.out_dir
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        path = output_path(out_dir, draft["title"], mode=args.mode)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"오류: 결과 파일을 저장할 수 없습니다: {exc}", file=sys.stderr)
        return 1

    # 같은 내용을 stdout에도 출력
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")
    print(f"\n저장됨: {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
