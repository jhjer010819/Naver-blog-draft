# 네이버 블로그 초안 생성기

> 사용법·결과물 활용·유지보수 요약은 [GUIDE.md](GUIDE.md)를 보세요.

주제(와 선택적 메모)를 넣으면 Gemini API로 JSON 초안을 받고, `style.yaml` 규칙을 코드로 적용해 **네이버 스마트에디터에 그대로 붙여넣을 수 있는 일반 텍스트·HTML**을 만듭니다.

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

GitHub Actions로 실행할 때는 저장소 **Settings → Secrets and variables → Actions**에 `GEMINI_API_KEY` Secret을 추가하세요.

## GitHub Actions로 실행

워크플로 `.github/workflows/draft.yml`은 **수동 실행(`workflow_dispatch`) 전용**입니다. `drafts/` 커밋이 푸시되어도 다시 돌지 않습니다.

### 웹에서

1. 저장소 **Actions** 탭 → **Draft blog post**
2. **Run workflow**
3. 입력값 예시
   - `action`: `new` / `revise` / `titles`
   - `mode`: `home` 또는 `search` (`new`일 때)
   - `topic`: 주제 (`new`일 때)
   - `notes`: 메모 (선택)
   - `request`: 수정 요청 (`revise` / `titles`일 때)
4. 실행이 끝나면 Job Summary에서 txt 전체 확인, `main`의 `drafts/`에 결과가 커밋됩니다.

### CLI (`gh`)

```bash
# 새 글
gh workflow run draft.yml \
  -f action=new \
  -f mode=home \
  -f topic='주말 브런치 집에서 만들기' \
  -f notes='냉장고에 사워도우와 달걀'

# 최근 글 수정
gh workflow run draft.yml \
  -f action=revise \
  -f request='도입을 더 짧게'

# 제목 후보만
gh workflow run draft.yml \
  -f action=titles \
  -f request='더 입말스럽게'
```

메모·글 전체·수정 요청에 따옴표나 줄바꿈이 있으면 파일로 넘깁니다. 명령어 안에 바로 적으면 큰따옴표가 사라집니다.

```bash
gh workflow run draft.yml -f action=new -f mode=search -f topic='주제' -F notes=@notes.txt
gh workflow run draft.yml -f action=format -f mode=search -F text=@post.txt
```

실행 상태 확인:

```bash
gh run list --workflow=draft.yml
gh run view --log
```

## 로컬 실행

```bash
python make_post.py "주말 브런치 집에서 만들기"                  # 기본: --mode search
python make_post.py "주말 브런치" --mode search --notes-text "메모"
python make_post.py "주말 브런치" --mode home --out-dir ./drafts
python make_post.py --revise "도입을 짧게"
python make_post.py --revise "더 입말스럽게" --titles-only
python make_post.py --revise "도입 짧게" --target "겨울방학"      # 최근 글 말고 다른 글 수정
python make_post.py "주말 브런치" --no-research                  # 자료조사 건너뛰기
python make_post.py --done                                      # 발행한 최근 글 삭제
python make_post.py --done "겨울방학"                           # 파일명 일부로 지정해 삭제
python make_post.py --format-file 내글.txt --mode home         # 완성된 글에 서식만 입힘 (글자는 그대로, API 키 필요 없음)
```

### 자료조사 단계

새 글을 만들 때는 두 번 호출합니다.

1. **자료조사**: Gemini + Google 검색 그라운딩으로 주제를 조사합니다 (대상·절차·일정·서류·주의점, 메모 내용 확인).
2. **초안 작성**: 메모(경험·현장 정보) + 자료조사 결과로 초안을 씁니다. 메모만 옮겨 적지 않고 빠진 정보를 채웁니다.

- 자료조사가 실패해도(한도 등) 경고만 남기고 메모만으로 초안을 만듭니다. txt 헤더에 `자료조사: 실패 - 메모만 사용`이 찍힙니다.
- 성공하면 txt 헤더(구분선 위)에 `자료조사: 웹 검색 반영`이 찍힙니다. 출처는 따로 남기지 않습니다.
- **이름 대조**: 초안을 다 쓴 뒤 제품·게임 모드·제도 이름을 한국 공식 페이지와 한 번 더 맞춰 보고, 다르면 공식 이름으로 바꿉니다. 메모에 직접 쓴 이름은 바꾸지 않습니다. 바꾼 것은 글의 `.json`에 `name_fixes`로 남고, 실패하면 초안은 그대로 둡니다.
- **검수**: `new`가 끝나면 독자가 따라 했다가 손해 볼 문장만 공식 안내와 맞춰 봅니다. 두 번 검수해서 겹친 지적만 한 번 더 확인하고, 남은 것(많아야 3개)을 글의 `.json`에 `review`로 적습니다. **글은 고치지 않습니다.** 칠판 뷰어의 "초안 보기"에 고칠 곳으로 나오고, `revise`로 고치면 해결된 것은 빠집니다. 실패하면 건너뜁니다.
- 조사 결과는 `latest.json`의 `research`에 저장되어 `--revise` 때 다시 씁니다.
- Actions에서는 `research` 입력(기본 켜짐)으로 끌 수 있습니다.


| 모드 | 용도 | 프롬프트 |
|------|------|----------|
| `search` (기본) | 검색 유입 | `prompt_search.txt` |
| `home` | 홈·이웃 피드 | `prompt_home.txt` |

공통 말투는 `style_voice.txt`이고, 요청 시 `style_voice` + 모드 프롬프트 순으로 합칩니다.

결과는 `drafts/`에 저장됩니다.

| 파일 | 내용 |
|------|------|
| `YYYYMMDD-{mode}-제목.txt` | 게시판·제목 후보·본문 텍스트 (수정 시 같은 파일 덮어씀, 헤더에 `버전: N`) |
| `YYYYMMDD-{mode}-제목.html` | 에디터 붙여넣기용 HTML 조각 |
| `preview.html` | 브라우저 미리보기(최신) |
| `latest.json` | 최근 글 JSON (수정용) |

## 설정 파일

| 파일 | 역할 |
|------|------|
| `config.yaml` | Gemini 모델 목록 (`models`, 앞에서부터 시도) |
| `style_voice.txt` | 공통 말투 |
| `prompt_search.txt` / `prompt_home.txt` | 모드별 규칙 |
| `style.yaml` | 문단·소제목 간격·섹션 구분선·이미지 표시 |

## 실패 처리

`config.yaml`의 `models`를 앞에서부터 시도합니다.

- **다음 모델로 전환**: 429(한도), 500/503(서버), 시간 초과
- **경고 후 다음 모델**: 404 또는 `no longer available`(종료된 모델) — config에서 해당 항목을 지우라는 경고 출력
- **같은 모델 1회 재시도 후 실패**: 400(잘못된 요청), JSON 파싱 실패

사용한 모델 이름은 txt 헤더(`모델: ...`)와 Actions Job Summary에 남깁니다.

## 테스트

```bash
pytest
```

Gemini 호출은 mock으로 처리하고, 렌더링·마크다운 정리·재시도·CLI 저장을 검증합니다.
