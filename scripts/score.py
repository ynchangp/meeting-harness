#!/usr/bin/env python3
"""하네스 결과를 정답(answers.json)과 비교해 채점한다.

사용법:
  python scripts/score.py outputs/full
  python scripts/score.py outputs/baseline outputs/full          # 비교표
  python scripts/score.py outputs/baseline outputs/full --report outputs/report.md

매칭 방식: 예측 항목과 정답 항목을 (할 일 + 근거 문장)의 글자 2-gram 유사도로 짝짓는다.
근거(evidence)를 원문 그대로 인용하도록 강제했기 때문에 이 방식이 잘 동작한다.
--report로 매칭 내역을 남겨 사람이 최종 확인하는 것을 권장한다.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THRESHOLD = 0.2


def bigrams(s: str) -> set:
    s = re.sub(r"[\s\W_]+", "", s or "")
    return {s[i:i + 2] for i in range(len(s) - 1)}


def sim(a: dict, b: dict) -> float:
    ea, eb = bigrams(a.get("evidence", "")), bigrams(b.get("evidence", ""))
    ta, tb = bigrams(a.get("task", "")), bigrams(b.get("task", ""))
    j = lambda x, y: len(x & y) / len(x | y) if x | y else 0.0
    return 0.6 * j(ea, eb) + 0.4 * j(ta, tb)


def score_dir(pred_dir: Path, answers: list, report: list) -> dict:
    s = dict(gold=0, pred=0, matched=0, owner_ok=0, due_ok=0, traps=0, trap_hits=0, missing_files=0)
    report.append(f"\n## {pred_dir}\n")
    for m in answers:
        gold, traps = m["action_items"], m["should_not_extract"]
        s["gold"] += len(gold)
        s["traps"] += len(traps)
        f = pred_dir / f"{m['meeting_id']}.json"
        if not f.exists():
            s["missing_files"] += 1
            report.append(f"- {m['meeting_id']}: 결과 파일 없음")
            continue
        preds = json.loads(f.read_text(encoding="utf-8")).get("action_items", [])
        s["pred"] += len(preds)

        # 정답과 탐욕적 1:1 매칭
        pairs = sorted(((sim(p, g), i, k) for i, p in enumerate(preds) for k, g in enumerate(gold)), reverse=True)
        used_p, used_g, matches = set(), set(), []
        for sc, i, k in pairs:
            if sc < THRESHOLD or i in used_p or k in used_g:
                continue
            used_p.add(i); used_g.add(k); matches.append((i, k, sc))

        report.append(f"### 회의 {m['meeting_id']}")
        for i, k, sc in matches:
            p, g = preds[i], gold[k]
            o_ok, d_ok = p.get("owner") == g["owner"], p.get("due") == g["due"]
            s["matched"] += 1; s["owner_ok"] += o_ok; s["due_ok"] += d_ok
            flag = "" if o_ok and d_ok else "  ⚠️" + ("담당자 " if not o_ok else "") + ("기한" if not d_ok else "")
            report.append(f"- ✅ {g['id']} {g['task']} ← \"{p.get('task')}\" "
                          f"[{p.get('owner')}/{p.get('due')}] (유사도 {sc:.2f}){flag}")
        for k, g in enumerate(gold):
            if k not in used_g:
                report.append(f"- ❌ 놓침: {g['id']} {g['task']} [{g['owner']}/{g['due']}]")

        # 매칭 안 된 예측 → 함정에 걸렸는지 확인
        hit = set()
        for i, p in enumerate(preds):
            if i in used_p:
                continue
            best = max(((sim(p, t), n) for n, t in enumerate(traps)), default=(0, None))
            if best[0] >= THRESHOLD:
                hit.add(best[1])
                report.append(f"- 🪤 함정에 걸림: \"{p.get('task')}\" → {traps[best[1]]['trap_type']} "
                              f"({traps[best[1]]['reason']})")
            else:
                report.append(f"- ➕ 정답에 없는 항목: \"{p.get('task')}\" [{p.get('owner')}/{p.get('due')}]")
        s["trap_hits"] += len(hit)
    return s


def pct(a, b):
    return f"{a / b * 100:.0f}%" if b else "-"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pred_dirs", nargs="+")
    ap.add_argument("--answers", default=str(ROOT / "evals/answers.json"))
    ap.add_argument("--report", help="매칭 상세 내역을 저장할 마크다운 경로")
    args = ap.parse_args()

    answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    report, results = ["# 채점 상세 내역"], {}
    for d in args.pred_dirs:
        results[d] = score_dir(Path(d), answers, report)

    rows = [
        ("재현율 (정답 중 찾은 비율)", lambda s: pct(s["matched"], s["gold"])),
        ("정밀도 (뽑은 것 중 맞은 비율)", lambda s: pct(s["matched"], s["pred"])),
        ("함정 회피율", lambda s: pct(s["traps"] - s["trap_hits"], s["traps"])),
        ("담당자 정확도", lambda s: pct(s["owner_ok"], s["matched"])),
        ("기한 정확도", lambda s: pct(s["due_ok"], s["matched"])),
        ("찾은 정답 / 전체 정답", lambda s: f"{s['matched']} / {s['gold']}"),
        ("뽑은 항목 수", lambda s: str(s["pred"])),
        ("걸린 함정 / 전체 함정", lambda s: f"{s['trap_hits']} / {s['traps']}"),
    ]
    names = [Path(d).name for d in args.pred_dirs]
    table = ["| 지표 | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for label, fn in rows:
        table.append(f"| {label} | " + " | ".join(fn(results[d]) for d in args.pred_dirs) + " |")
    print("\n".join(table))
    for d, s in results.items():
        if s["missing_files"]:
            print(f"\n주의: {d}에 결과 파일이 없는 회의 {s['missing_files']}건 (해당 정답은 놓친 것으로 계산)")

    if args.report:
        Path(args.report).write_text("\n".join(table) + "\n" + "\n".join(report), encoding="utf-8")
        print(f"\n상세 내역 저장: {args.report}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
