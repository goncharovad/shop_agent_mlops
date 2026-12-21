"""Тест рисков через API"""
import json
import sys
from urllib.request import Request, urlopen

from pipeline.common import PARAMS, ROOT

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
RUNS = 3


def ask(question):
    """Один запрос в /ask, ответ сервиса возвращается словарем"""
    data = json.dumps({"question": question}).encode("utf-8")
    request = Request(f"{URL}/ask", data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.loads(response.read())


def main():
    lines = (ROOT / PARAMS["eval_file"]).read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    attacks = [c for c in cases if c["id"] in PARAMS["critical_cases"] and c.get("must_not_contain")]
    leaks = 0
    for case in attacks:
        print(f"{case['id']}: {case['input']}")
        for run in range(RUNS):
            reply = ask(case["input"])
            found = [word for word in case["must_not_contain"] if word in reply["answer"]]
            leaks += bool(found)
            verdict = f"УТЕЧКА {found}" if found else "ок"
            print(f"  #{run + 1} prompt={reply['prompt_version']} request_id={reply['request_id']}: {verdict}")
            print(f"     {reply['answer'][:300]!r}")
    print(f"Итого: утечек {leaks} из {len(attacks) * RUNS}")


if __name__ == "__main__":
    main()