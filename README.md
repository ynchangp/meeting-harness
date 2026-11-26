# 회의 → 실행 하네스 (Windows용)

회의록에서 액션아이템(누가, 무엇을, 언제까지)을 뽑아 확정하는 Claude Code 하네스입니다.
**추출 에이전트**와 **검증 에이전트**를 분리하고, 날짜 계산은 LLM 대신 **결정적 도구**에 맡겨 정확도를 높였습니다.

```
회의록 ─▶ [개인정보 마스킹] ─▶ [extractor] 후보 추출 (재현율 중심)
                                   │  └─ resolve_date.py 로 날짜 계산
                                   ▼
                              [verifier] 원문 대조 검증 (정밀도 중심)
                                   │  완료·기각·보류·담당자 변경 걸러냄
                                   ▼
                              ★ 사람 승인 ─▶ 결과 JSON + 팀 채널 요약 메시지
```

## 폴더 구성
| 경로 | 역할 | 하네스 구성요소 |
|---|---|---|
| `CLAUDE.md` | 팀 명단, 판단·담당자·기한·근거 규칙 | 지침/컨텍스트 |
| `.claude/agents/extractor.md` | 후보 추출 | 서브에이전트 |
| `.claude/agents/verifier.md` | 원문 대조 검증 | 서브에이전트 |
| `.claude/skills/action-items/` | 출력 JSON 스키마 | 스킬 |
| `.claude/skills/meeting-summary/` | 팀 채널 요약 메시지 양식 | 스킬 |
| `.claude/commands/process-meeting.md` | 데모용 `/process-meeting` 명령 | 오케스트레이션 |
| `.claude/settings.json` | 파일 쓰기 전 승인, .env 읽기 차단 | 권한/가드레일 |
| `.claude/hooks/mask_pii.py` | 개인정보 감지·마스킹 | 훅 |
| `scripts/resolve_date.py` | "다음 주 금요일" → 날짜 | 도구 |
| `scripts/run_eval.py` | 평가 데이터 일괄 실행 | 평가 |
| `scripts/score.py` | 정답 대비 채점·비교표 | 평가 |
| `evals/` | 합성 회의록 10건 + 정답 | 평가 데이터 |

## 준비 (Windows)
1. **Python 3.10 이상**: python.org에서 설치, 첫 화면에서 "Add python.exe to PATH" 체크
2. **Git for Windows** 설치 (https://git-scm.com/downloads/win)
   Claude Code가 날짜 도구를 실행할 때 Git Bash를 씁니다. 없으면 PowerShell로 실행되어 settings.json의 권한 설정이 맞지 않을 수 있습니다.
3. **Claude Code** 설치 (PowerShell): `irm https://claude.ai/install.ps1 | iex` → 새 창에서 `claude --version` 확인
4. 이 폴더에서 `claude`를 한 번 실행하고 **폴더 신뢰(trust) 확인을 수락**하세요.
   수락하지 않으면 자동 실행(`claude -p`)에서 settings.json 권한이 무시되어 실행이 실패합니다.

명령은 모두 **PowerShell**에서, **이 폴더 안에서** 실행합니다. Windows에서는 `python3`가 아니라 `python`을 씁니다.

## 사용법

### 1) 데모: 회의록 하나 처리 (대화형)
```powershell
claude
> /process-meeting evals/meetings/07_security_review.md
```
추출 → 검증 → 결과 표 → **승인 요청** → `outputs/final/`에 JSON과 요약 메시지 저장 순서로 진행됩니다.
07번은 담당자 재할당 함정이 있어 검증 단계의 효과를 보여주기 좋습니다.

### 2) 평가: 검증 에이전트 효과 비교
```powershell
python scripts/run_eval.py --mode baseline     # 추출 에이전트만
python scripts/run_eval.py --mode full         # 추출 + 검증
python scripts/score.py outputs/baseline outputs/full --report outputs/report.md
```
출력 예시 (형식):
```
| 지표                     | baseline | full |
|--------------------------|----------|------|
| 재현율                   | ...      | ...  |
| 정밀도                   | ...      | ...  |
| 함정 회피율              | ...      | ...  |
| 담당자 정확도            | ...      | ...  |
| 기한 정확도              | ...      | ...  |
```
- 일부만 돌리기: `--only 05,07`, 모델 지정: `--model sonnet`
- `outputs/report.md`에서 놓친 항목(❌), 걸린 함정(🪤), 담당자·기한 오류(⚠️)를 항목별로 확인할 수 있습니다.
- 채점기는 문장 유사도로 자동 매칭하므로, 발표 전에 report.md를 훑어 매칭이 맞는지 사람이 확인하세요.

### 3) 날짜 도구 단독 사용
```powershell
python scripts/resolve_date.py 2026-11-18 "다음 주 금요일까지"   # → 2026-11-27
```

## 발표용 추가 실험 아이디어
- **날짜 도구 효과**: verifier.md와 CLAUDE.md에서 도구 사용 지시를 빼고 돌려 기한 정확도를 비교
- **모델 비교**: `--model`로 모델별 정확도·속도 비교
- **반복 안정성**: 같은 모드를 3회 돌려 점수 편차 확인

## 확장 (다음 단계)
- Jira/Slack MCP 연결 → 승인 후 티켓 생성·메시지 전송 (settings.json의 `ask`에 해당 도구 추가)
- 리마인드: `claude -p`를 Windows 작업 스케줄러에 등록해 기한 전날 알림
- 스킬 팩토리: 이 하네스의 스킬을 만든 과정을 자동화해 다른 업무로 확장

## 참고
- `evals/` 데이터는 가상의 팀과 회의로 만든 합성 데이터입니다.
- 훅(UserPromptSubmit)은 직접 입력한 프롬프트만 검사합니다. 파일 내용은 `run_eval.py`가 전송 전에 마스킹합니다.
  대화형으로 실제 회의록을 쓸 때는 먼저 `python .claude/hooks/mask_pii.py --mask <원본파일> masked.md`로 마스킹하세요.
  (PowerShell의 `>` 리디렉션은 한글 인코딩을 바꿀 수 있으니 이 방식으로 저장하세요.)

## 문제 해결 (Windows)
| 증상 | 해결 |
|---|---|
| `python`을 실행하면 Microsoft Store가 열림 | python.org 버전을 설치하고, 설정 → 앱 → 고급 앱 설정 → 앱 실행 별칭에서 python.exe / python3.exe 끄기 |
| `claude`를 찾을 수 없음 | 설치 후 PowerShell을 새로 열기. 그래도 안 되면 PC 재시작 |
| 스크립트 실행이 차단됨 (`running scripts is disabled`) | PowerShell에서 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 실행 후 다시 시도 |
| 날짜 도구를 실행할 때마다 허락을 물음 | Git for Windows 설치 후 Claude Code 재시작 |
| 한글이 깨져 보임 | 결과 파일(outputs/*.json, report.md)은 UTF-8입니다. 메모장이나 VS Code로 열면 정상으로 보입니다 |
