# Morning News Briefing Bot

건설, 기술(IT/AI), 경제 분야의 최신 뉴스만 자동으로 수집·분류·요약해 매일 아침 마크다운 리포트와 웹 대시보드를 생성하는 Python 뉴스 모니터링 봇입니다.

## 주요 기능

- **RSS 멀티 소스 수집**: Google 뉴스 한국어판 RSS + 주요 언론사(한국경제, 매일경제, 전자신문) RSS 동시 수집
- **분야별 키워드 분류**:
  - **건설**: `부동산`, `건설사`, `수주`, `스마트건설`, `인프라`
  - **기술**: `AI`, `반도체`, `로봇`, `디지털트윈`, `스타트업`
  - **경제**: `금리`, `환율`, `거시경제`, `투자`, `한국은행`
- **24시간 필터 & 중요도 랭킹**: 최근 24시간 내 기사만 선별하고 키워드 적합도·다중 보도량·주요 언론사·최신성 기반으로 분야별 상위 5건(총 15건) 추출
- **중복 차단 (`history.json`)**: 이미 브리핑에 노출된 기사 링크를 정규화하여 `history.json`에 기록해 재노출 방지
- **한국어 2줄 요약**: 기사 제목과 본문/요약문에서 핵심 문장을 추출해 2줄 요약 생성 (환경변수 `GEMINI_API_KEY` 설정 시 Gemini 기반 요약 자동 연동)
- **결과물 자동 생성**:
  - 날짜별 마크다운 아카이브: `reports/YYYY-MM-DD.md`
  - 단일 웹 대시보드: `index.html` (`전체 / 건설 / 기술 / 경제` 탭 필터, 실시간 검색, 다크모드 지원)

## 설치 및 실행

```powershell
# 1. 의존성 설치
py -m pip install -r requirements.txt

# 2. 뉴스 수집 및 대시보드 생성
py main.py

# (선택) history.json 무시하고 재수집 테스트
py main.py --ignore-history --dry-run
```

## 로컬 대시보드 미리보기

```powershell
py -m http.server 8765
```
브라우저에서 `http://localhost:8765` 접속 (또는 `index.html` 직접 열기).

## GitHub Pages + GitHub Actions로 외부에서 보기 (매일 오전 8시 자동 갱신)

`.github/workflows/daily-briefing.yml`이 이미 포함되어 있어, 이 폴더를 GitHub Public 저장소(`news-briefing-bot`)에 푸시하고 Pages만 켜면 PC가 꺼져 있어도 매일 오전 8시(KST) 자동 갱신됩니다.

1. GitHub 저장소 **Settings → Pages → Build and deployment**에서 `Source: Deploy from a branch`, `Branch: main / (root)` 선택 후 저장
2. GitHub 저장소 **Settings → Actions → General → Workflow permissions**에서 `Read and write permissions` 활성화
3. 약 1분 후 `https://<GitHub아이디>.github.io/news-briefing-bot/` 주소로 외부(스마트폰·타 PC)에서 접속

## 매일 아침 자동 실행 등록 (Windows 작업 스케줄러)

매일 오전 7시 30분에 자동 실행하려면 PowerShell에서 아래 명령을 실행하세요:

```powershell
$action = New-ScheduledTaskAction -Execute "D:\python\python.exe" -Argument "main.py" -WorkingDirectory "C:\Users\이상원\.gemini\antigravity\scratch\news-briefing-bot"
$trigger = New-ScheduledTaskTrigger -Daily -At 7:30AM
Register-ScheduledTask -TaskName "MorningNewsBriefingBot" -Action $action -Trigger $trigger -Description "매일 아침 건설/기술/경제 뉴스 브리핑 자동 생성"
```
