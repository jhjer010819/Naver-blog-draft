# 네이버 블로그 초안 생성기

> **글 쓰는 봇은 [GUIDE.md](GUIDE.md)만 읽습니다.** 이 문서는 설치·실행·유지보수용입니다.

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
| `search` (기본) | 검색 유입 | GUIDE.md "3. 검색용 글" |
| `home` | 홈·이웃 피드 | GUIDE.md "4. 홈판용 글" |

`new`·`revise`도 GUIDE.md의 "2. 말투"와 모드 부분을 그대로 읽어 씁니다.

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
| `GUIDE.md` | 말투·모드별 글 규칙·넘기는 형식. `## 2.`~`## 4.` 제목은 코드가 찾아 읽으므로 바꾸지 않습니다 |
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

## 시키는 법

**Claude에게 시키기 (휴대폰 OK)** — 이 저장소를 붙인 Claude Code 세션에 이렇게 보내면 됩니다.

| 하고 싶은 것 | 보내는 말 예시 |
|---|---|
| 새 글 | `검색 / 주제: 닌텐도 스위치 협동게임 3인` + `메모: 겪은 일 몇 줄` (홈판이면 `홈판`) |
| 일부 수정 | `수정: 공동사업자 Q&A 빼줘. 나머지는 그대로` (이전 글이면 `수정(겨울방학): …`) |
| 제목만 다시 | `제목만: 더 입말스럽게` |
| 발행 끝 | `발행했어` (최근 글) · `발행했어: 겨울방학` (파일명 일부로 지정) |
| **완성된 글에 서식만** (기본) | `서식만: 검색` + 글 전체 (글자·순서 그대로. AI를 안 써서 요금이 없음, 형식은 GUIDE.md) |

**직접 실행** — 저장소 **Actions → Draft blog post → Run workflow**

- `action`: `new`(새 글) / `revise`(수정) / `titles`(제목만) / `done`(발행한 글 삭제, `request`에 파일명 일부, 비우면 최근 글) / `format`(직접 쓴 글에 서식만, `text`에 글 전체 · 웹 입력칸은 줄바꿈이 사라질 수 있어 Claude에게 시키는 쪽을 권장)
- `mode`: `search`(통합검색용) / `home`(홈판용) · `topic`: 주제 · `notes`: 메모 · `request`: 수정 요청
- `target`: 고칠 글 파일명 일부 (revise/titles, 비우면 최근 글) · `research`: 웹 검색 자료조사 (기본 켜짐)

**팁** (제미니로 쓰는 `new`·`revise`용)

- 메모에는 **내 경험·현장 정보**를 적습니다. 정보는 자료조사가 채워 줍니다.
- 메모는 길이에 따라 두 방식으로 쓰입니다. 헤더의 `메모:` 줄에 어느 쪽이었는지 나옵니다.
  - **힌트** (짧은 메모): 자료조사로 내용을 채웁니다.
  - **뼈대** (300자 이상이거나 5줄 이상): 주신 구성·사실에 살을 붙이고 잇기만 합니다. 새 숫자·서류·절차는 덧붙이지 않고, 자료조사는 메모와 어긋나는지 확인하는 데만 씁니다.
  - 메모 맨 앞에 `뼈대:` 또는 `힌트:`를 붙이면 길이와 상관없이 그 방식으로 씁니다.
- 함께 볼 글을 정해 주고 싶으면 메모에 글 주소를 적거나 `내부링크: 글번호·글번호`처럼 적습니다. 적힌 글만 그 순서대로(최대 5개) 들어갑니다. 안 적으면 1~2개를 알아서 고릅니다.
- 글 구성까지 바꾸고 싶으면 메모에 `[글 구성 요청] 도입 → 게임 소개 → 상황별 안내`처럼 적고 **새 글**로 돌립니다. (`revise`는 웹 검색을 다시 하지 않습니다.)
- 수정 요청 끝에는 꼭 **"나머지는 그대로 유지"**를 붙입니다. 고칠 문장은 `"원래 문장" → "바꿀 문장"`처럼 따옴표로 지정합니다.

## 결과물 활용

| 파일 (`drafts/`) | 쓰는 법 |
|---|---|
| `날짜-모드-제목.txt` | 맨 위 게시판·모델·버전·자료조사 여부 → 제목 후보 3개 → `----------` 아래가 본문 (끝에 함께 볼 글 안내 문구 + URL) |
| `preview.html` | 브라우저로 열고 **본문 서식 복사** → 네이버에 붙여넣기 (굵게·형광펜 유지) |
| `글이름.json` / `latest.json` | 글마다의 원본 상태 / 최근 글 (수정할 때 자동으로 씀) |

**발행 순서**: 제목 고르기 → 본문 붙여넣기 → `[내 경험: …]` 채우기 → 맨 위에 `확인할 것:` 줄이 있으면 그 값만 확인 → 사진 → 발행 → `발행했어`

**사실 확인**: 확인이 안 된 날짜·세부 수치·이름은 묻지 않고 범용 문구로 바꾸거나 뺍니다. 직접 겪은 일은 그대로 씁니다. 틀리면 독자가 손해 보는 것(가격, 마감일, 신청 자격·서류, 건강)만, 그것도 메모와 자료조사가 서로 다를 때만 `.txt` 맨 위에 `확인할 것:` 줄로 나옵니다.

**초안 파일 관리**: `drafts/`에는 작업 중인 글만, 글 하나당 파일 하나가 남습니다. 수정하면 같은 파일을 덮어쓰고(헤더에 `버전: N`), 같은 주제로 새 글을 다시 만들면 이전 초안을 대체합니다. 발행하면 `done`으로 지웁니다. 이전 버전·지운 글은 모두 Git 이력에 남아 있어 "어제 버전으로 돌려줘"로 되살릴 수 있습니다. 발행한 글의 원본은 블로그입니다.

## 유지보수

| 바꾸고 싶은 것 | 고칠 파일 |
|---|---|
| 말투·글 구성·넘기는 형식 | `GUIDE.md` (이 파일 하나만) |
| 문단 간격·구분선 | `style.yaml` |
| Gemini 모델 순서 | `config.yaml` (앞에서부터 시도, 실패 시 다음) |

- **같은 지적을 두 번 하게 되면 규칙 파일에 넣습니다.** Claude에게 "이거 규칙에 넣어줘"라고 하면 됩니다.
- **예시 문장은 모델이 그대로 베껴 씁니다.** 특정 표현이 반복되면 예시에서 빼세요. (예: `..^^`, `판교에 사는`)
- 규칙 수정은 작업 브랜치 → PR → **`main`에 합쳐야** 다음 실행부터 반영됩니다 (Actions는 항상 `main`으로 실행).
- 코드 수정 후에는 `pytest`로 확인합니다.

**문제가 생기면**

- `자료조사: 실패 - 메모만 사용` → Gemini 한도 문제입니다. 메모만으로 초안이 나오니 그대로 쓰거나, 한도가 풀린 뒤 다시 돌립니다.
- Actions 마지막 단계(`Commit and push`)만 실패 → GitHub 쪽 일시 오류인 경우가 많습니다. 실행 화면의 **Summary**에 글이 남아 있으니 거기서 보거나, 잠시 뒤 다시 돌립니다.
- 모델 종료(404) 경고 → `config.yaml`에서 해당 모델을 지우고 새 모델을 넣습니다.
- `Node.js 20 is deprecated` 경고 → 무시해도 됩니다.
