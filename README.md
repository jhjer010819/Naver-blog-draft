# 네이버 블로그 초안 생성기

주제(와 선택적 메모)를 넣으면 Gemini API로 JSON 초안을 받고, `style.yaml` 규칙을 코드로 적용해 **네이버 스마트에디터에 그대로 붙여넣을 수 있는 일반 텍스트**를 만듭니다.

## 설치

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## API 키 설정

Gemini API 키는 **환경변수로만** 읽습니다. 코드·설정 파일에 키를 넣지 마세요.

```bash
export GEMINI_API_KEY="your-api-key"   # Windows PowerShell: $env:GEMINI_API_KEY="your-api-key"
```

키는 [Google AI Studio](https://aistudio.google.com/apikey)에서 발급할 수 있습니다.

## 실행

```bash
python make_post.py "주말 브런치 집에서 만들기"                  # 기본: --mode search
python make_post.py "주말 브런치" --mode search --notes notes.txt
python make_post.py "주말 브런치" --mode home --out-dir ./drafts
```

| 모드 | 용도 | 프롬프트 |
|------|------|----------|
| `search` (기본) | 검색 유입 | `prompt_search.txt` |
| `home` | 홈·이웃 피드 | `prompt_home.txt` |

결과는 `drafts/YYYYMMDD-{mode}-제목일부.txt`에 저장되고, 같은 내용이 stdout에도 출력됩니다.

## 설정 파일

| 파일 | 역할 |
|------|------|
| `config.yaml` | Gemini 모델 이름 (`model`) |
| `prompt_search.txt` / `prompt_home.txt` | 모드별 말투·분량·금지사항 (`{topic}`, `{notes_block}`) |
| `style.yaml` | 문단·소제목 간격·이미지 표시 (소제목/Q&A 기호는 추가하지 않음) |

AI가 만든 JSON 구조:

```json
{
  "title": "...",
  "intro": "...",
  "sections": [
    { "heading": "...", "paragraphs": ["..."], "bullets": ["..."] }
  ],
  "outro": "..."
}
```

렌더링은 AI 없이 순수 코드로 하며, 마지막에 `**`, `__`, `#` 제목, 백틱, `[텍스트](링크)` 같은 마크다운 잔여물을 정리합니다.

## 실패 처리

API 오류나 JSON 파싱 실패 시 **1회 재시도**하고, 그래도 실패하면 명확한 메시지를 출력한 뒤 종료 코드 `1`로 끝냅니다.

## 테스트

```bash
pytest
```

Gemini 호출은 mock으로 처리하고, 렌더링·마크다운 정리·재시도·CLI 저장을 검증합니다.
