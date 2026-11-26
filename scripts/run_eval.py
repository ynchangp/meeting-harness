#!/usr/bin/env python3
"""평가용 회의록 전체를 하네스로 처리해 결과 JSON을 저장한다.

사용법 (meeting-harness 폴더에서):
  python scripts/run_eval.py --mode baseline   # 추출 에이전트만
  python scripts/run_eval.py --mode full       # 추출 + 검증 에이전트
  python scripts/run_eval.py --mode full --only 05,07 --model sonnet

결과: outputs/<mode>/<회의ID>.json, 원본 응답 로그: outputs/<mode>/logs/
Claude Code CLI(claude)가 설치·로그인되어 있어야 한다.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_TOOLS = ["Read", "Bash(python scripts/resolve_date.py:*)"]

# 마스킹 함수 불러오기
_spec = importlib.util.spec_from_file_location("mask_pii", ROOT / ".claude/hooks/mask_pii.py")
mask_pii = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mask_pii)


def agent_prompt(name: str) -> str:
    text = (ROOT / ".claude/agents" / f"{name}.md").read_text(encoding="utf-8")
    return re.sub(r"^---.*?---\s*", "", text, count=1, flags=re.S)  # frontmatter 제거


def call_claude(prompt: str, system: str, model: str | None) -> str:
    # Windows에서는 claude.exe / claude.cmd 를 정확히 찾기 위해 shutil.which 사용
    claude_bin = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not claude_bin:
        raise RuntimeError("claude 명령을 찾을 수 없습니다. 'claude --version'이 되는지 확인하세요.")
    cmd = [claude_bin, "-p", prompt, "--append-system-prompt", system,
           "--output-format", "text", "--allowedTools", *ALLOWED_TOOLS]
    if model:
        cmd += ["--model", model]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=ROOT, timeout=900)
    if r.returncode != 0:
        raise RuntimeError(f"claude 실행 실패 (code {r.returncode}): {r.stderr[:500]}")
    return r.stdout


def extract_json(text: str) -> dict:
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)


def process(path: Path, mode: str, model: str | None, log_dir: Path) -> dict:
    transcript = mask_pii.mask(path.read_text(encoding="utf-8"))
    date = re.search(r"\d{4}-\d{2}-\d{2}", transcript).group(0)
    meeting = f"회의 날짜: {date}\n\n<회의록>\n{transcript}\n</회의록>"

    out1 = call_claude(f"{meeting}\n\n위 회의록에서 액션아이템을 추출해 JSON만 출력하라.",
                       agent_prompt("extractor"), model)
    (log_dir / f"{path.stem}_extractor.txt").write_text(out1, encoding="utf-8")
    extracted = extract_json(out1)
    if mode == "baseline":
        return extracted

    out2 = call_claude(
        f"{meeting}\n\n<추출 결과>\n{json.dumps(extracted, ensure_ascii=False, indent=2)}\n</추출 결과>\n\n"
        "추출 결과를 회의록과 대조해 검증하고 최종 JSON만 출력하라.",
        agent_prompt("verifier"), model)
    (log_dir / f"{path.stem}_verifier.txt").write_text(out2, encoding="utf-8")
    return extract_json(out2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "full"], required=True)
    ap.add_argument("--only", help="처리할 회의 ID, 쉼표 구분 (예: 01,07)")
    ap.add_argument("--model", help="claude 모델 별칭 (예: sonnet, opus)")
    args = ap.parse_args()

    out_dir = ROOT / "outputs" / args.mode
    log_dir = out_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    only = set(args.only.split(",")) if args.only else None

    files = sorted((ROOT / "evals/meetings").glob("*.md"))
    for f in files:
        mid = f.name[:2]
        if only and mid not in only:
            continue
        print(f"[{args.mode}] {f.name} 처리 중...", flush=True)
        try:
            result = process(f, args.mode, args.model, log_dir)
        except Exception as e:  # 한 건 실패해도 계속
            print(f"  실패: {e}", file=sys.stderr)
            continue
        (out_dir / f"{mid}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  → 액션아이템 {len(result.get('action_items', []))}개")
    print(f"\n완료. 채점: python scripts/score.py outputs/{args.mode}")


if __name__ == "__main__":
    main()
