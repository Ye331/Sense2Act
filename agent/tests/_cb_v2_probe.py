"""件 6 matcher v2 探针:对 live 回归 fixture 跑 confirm/hard_contradiction。

用法: PYTHONUTF8=1 python tests/_cb_v2_probe.py
只读探测(定标用,不入测试门);分歧条目人工判读后沉淀进测试断言。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")
from sense2act.corpus_bound import (confirm, envelope_corpus,  # noqa: E402
                                    hard_contradiction, reconcile)

FIX = Path("tests/fixtures/corpus_bound_live.json")


class _Fake:
    def __init__(self, d):
        self._d = d

    def model_dump(self, by_alias=False):
        return self._d


def main():
    data = json.loads(FIX.read_text(encoding="utf-8"))
    total = agree_final = 0
    for case in data:
        env = _Fake(case["envelope"])
        corpus = envelope_corpus(env)
        print(f"=== {case['case']}")
        for c in case["claims"]:
            conf = confirm(c["text"], corpus)
            veto = hard_contradiction(c["text"], corpus)
            final = (not veto) and (c["model_cb"] or conf)
            total += 1
            agree_final += final == c["model_cb"]
            if final != c["model_cb"]:
                kind = "veto" if veto else "漏标补上" if conf else "确认失败"
                print(f"  [DIFF] model={c['model_cb']} final={final} "
                      f"({kind}) | {c['text'][:70]}")
    print(f"总计: reconcile 终态与模型一致 {agree_final}/{total}"
          f"(差额=代码修正量:补漏标/硬否决)")


if __name__ == "__main__":
    main()
