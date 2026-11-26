#!/usr/bin/env python3
"""개인정보(주민번호, 전화번호, 이메일, 카드번호) 감지·마스킹.

두 가지 방식으로 쓴다.
1) Claude Code 훅 (인자 없이 실행): 입력한 프롬프트에 개인정보가 있으면 전송을 막는다.
2) 전처리 도구: python .claude/hooks/mask_pii.py --mask <원본파일> <저장할파일>
   (저장할파일을 생략하면 화면에 출력)

Windows에서도 한글이 깨지지 않도록 입출력을 모두 UTF-8로 처리한다.
"""
import json
import re
import sys

PATTERNS = [
    ("주민등록번호", re.compile(r"\b\d{6}-?[1-4]\d{6}\b"), "[주민번호]"),
    ("카드번호", re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{4}\b"), "[카드번호]"),
    ("전화번호", re.compile(r"\b01[016789]-?\d{3,4}-?\d{4}\b"), "[전화번호]"),
    ("이메일", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[이메일]"),
]


def find(text):
    return [name for name, pat, _ in PATTERNS if pat.search(text)]


def mask(text):
    for _, pat, repl in PATTERNS:
        text = pat.sub(repl, text)
    return text


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    if len(sys.argv) in (3, 4) and sys.argv[1] == "--mask":
        with open(sys.argv[2], encoding="utf-8") as f:
            masked = mask(f.read())
        if len(sys.argv) == 4:
            with open(sys.argv[3], "w", encoding="utf-8") as f:
                f.write(masked)
            print(f"마스킹 완료: {sys.argv[3]}")
        else:
            sys.stdout.write(masked)
        sys.exit(0)

    # 훅 모드: stdin으로 {"prompt": "..."} JSON을 받는다 (UTF-8)
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        sys.exit(0)
    found = find(data.get("prompt", ""))
    if found:
        print(
            f"개인정보로 보이는 내용이 있어 전송을 막았습니다: {', '.join(found)}\n"
            "마스킹 후 다시 입력하세요: python .claude/hooks/mask_pii.py --mask <파일>",
            file=sys.stderr,
        )
        sys.exit(2)  # 종료코드 2 = 프롬프트 차단
    sys.exit(0)
