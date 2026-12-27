import copy
import unittest

import _load  # noqa: F401  (저장소 폴더를 경로에 넣는다)
from krcommon import glance, krx

# 아무것도 남지 않는 자료와 모두 남는 자료: glance 가 읽는 값만 담는다
NOTHING = {
    "oos": {"trades": 24, "avg_R_net": -0.295, "ci": [-0.671, 0.119]},
    "table": [{"trades": 97, "avg_R_net": -0.493, "p_holm": 1.0}, {"trades": 35, "avg_R_net": -0.1, "p_holm": 1.0},
              {"trades": 0, "avg_R_net": None, "p_holm": 1.0}],
    "costs": {"avg_R": -0.311, "avg_R_net": -0.535, "cost_share_of_gross": 0.57},
    "pbo": {"pbo": 0.2841, "loss_share": 1.0},
    "dsr": {"best_sharpe": -0.2069, "dsr": 0.0001, "level": 0.95},
    "rw": {"rows": [{"t": -1.944}], "tested": 48, "rejected": 0, "d1": 3.358},
    "spa": {"rows": [{}], "reject": False, "p": {"consistent": 1.0}, "level": 0.05},
    "mcs": {"rows": [{}], "no_trade_in": True, "rules_in": 37, "tested": 48},
    "haircut": {"best": {"sharpe": -0.2069, "sharpe_year": -3.271}, "tested": 48},
    "planted": {"edges": [0.0, 0.2], "reps": 240, "base_sessions": 62,
                "lengths": [{"sessions": 62, "rows": [{"rw": 17}, {"rw": 53}]}, {"sessions": 250, "rows": [{"rw": 9}, {"rw": 204}]}]},
}
SOMETHING = {
    "oos": {"trades": 300, "avg_R_net": 0.2, "ci": [0.05, 0.35]},
    "table": [{"trades": 97, "avg_R_net": 0.3, "p_holm": 0.001}, {"trades": 35, "avg_R_net": 0.1, "p_holm": 0.4}],
    "costs": {"avg_R": 0.4, "avg_R_net": 0.2, "cost_share_of_gross": 0.2},
    "pbo": {"pbo": 0.01, "loss_share": 0.02},
    "dsr": {"best_sharpe": 0.3, "dsr": 0.99, "level": 0.95},
    "rw": {"rows": [{"t": 5.1}], "tested": 2, "rejected": 1, "d1": 2.2},
    "spa": {"rows": [{}], "reject": True, "p": {"consistent": 0.001}, "level": 0.05},
    "mcs": {"rows": [{}], "no_trade_in": False, "rules_in": 1, "tested": 2},
    "haircut": {"best": {"sharpe": 0.3, "sharpe_year": 4.74, "cut_holm": 0.12, "hsr_year_holm": 4.17}, "tested": 2},
    "planted": {"edges": [0.0, 0.2], "reps": 240, "base_sessions": 250, "lengths": [{"sessions": 250, "rows": [{"rw": 9}, {"rw": 204}]}]},
}
KEYS = ["oos", "table", "costs", "pbo", "dsr", "rw", "spa", "mcs", "haircut", "planted"]


def by(lab, en=False):
    return {r["key"]: r for r in glance.rows(lab, en)}


class Glance(unittest.TestCase):
    def test_one_line_per_check_in_both_languages(self):
        for lab in (NOTHING, SOMETHING):
            for en in (False, True):
                rs = glance.rows(lab, en)
                self.assertEqual([r["key"] for r in rs], KEYS)          # 판정에 쓰는 두 줄이 앞
                self.assertEqual(sorted(r["no"] for r in rs), list(range(1, 11)))
                self.assertEqual(set(glance.METHOD), {r["key"] for r in rs})
                if en:
                    self.assertTrue("".join(glance.lines(lab, True)).isascii())
                    self.assertLessEqual(max(map(len, glance.lines(lab, True))), 100)

    def test_answers_when_nothing_is_left(self):
        r = by(NOTHING)
        self.assertEqual([r[k]["a"] for k in KEYS], ["말할 수 없음", "없음", "이익의 57%", "절반 이상 잃음", "처음부터 0 이하", "없음",
                                                     "말할 수 없음", "안 빠짐", "깎을 것 없음", "대개 놓침"])
        self.assertFalse(any(x["found"] for x in r.values()))
        self.assertIn("규칙 2개 중 0개", r["table"]["n"])                 # 거래가 없던 규칙은 세지 않는다
        self.assertEqual(r["rw"]["n"], "가장 큰 t -1.94, 문턱 +3.36")
        self.assertEqual(r["planted"]["n"], "62 거래일 22%, 250 거래일 85%")

    def test_answers_when_an_edge_is_left(self):
        r = by(SOMETHING)
        self.assertEqual([r[k]["a"] for k in KEYS], ["벌었음", "2개", "이익의 20%", "절반 넘게 벌었음", "남음", "1개", "있음", "빠짐",
                                                     "12% 깎임", "대개 알아봄"])
        self.assertEqual([k for k in KEYS if r[k]["found"]], ["oos", "table", "pbo", "dsr", "rw", "spa", "mcs"])

    def test_edges_of_each_answer(self):
        def a(key, **kw):
            lab = copy.deepcopy(SOMETHING)
            lab[key].update(kw)
            r = by(lab)[key]
            return r["a"], r["found"]
        self.assertEqual(a("oos", ci=[-0.3, -0.1]), ("잃었음", False))
        self.assertEqual(a("oos", ci=[0.0, 0.3]), ("말할 수 없음", False))
        self.assertEqual(a("oos", ci=None), ("말할 수 없음", False))
        self.assertEqual(a("oos", trades=0), ("거래 없음", None))
        self.assertEqual(a("pbo", loss_share=0.5), ("절반 이상 잃음", False))
        self.assertEqual(a("pbo", pbo=0.06), ("말할 수 없음", False))      # 벌었어도 순위가 흔들리면 남는다고 하지 않는다
        self.assertEqual(a("dsr", dsr=0.94), ("말할 수 없음", False))
        lab = copy.deepcopy(SOMETHING)
        lab["table"][0]["p_holm"] = 0.2
        self.assertEqual(by(lab)["table"]["a"], "2개, 우연일 수 있음")
        lab["planted"]["lengths"][0]["rows"][1]["rw"] = 150
        self.assertEqual(by(lab)["planted"]["a"], "놓칠 때도 많음")

    def test_checks_that_could_not_run_or_did_not_exist(self):
        lab = dict(NOTHING, **{k: None for k in ("pbo", "dsr", "rw", "spa", "mcs", "haircut", "planted")})
        r = by(lab)
        self.assertEqual({r[k]["a"] for k in KEYS[3:]}, {"계산 안 함"})
        old = {k: NOTHING[k] for k in ("oos", "table", "costs")}         # 검정이 생기기 전의 lab.json
        self.assertEqual([x["key"] for x in glance.rows(old)], ["oos", "table", "costs"])
        plain = {k: v for k, v in NOTHING.items() if k != "planted"}
        self.assertEqual(by(plain)["planted"]["a"], "시험 안 함")
        empty = by({"oos": {"trades": 0}, "table": [], "costs": {"avg_R": None}})
        self.assertEqual([empty[k]["a"] for k in empty], ["거래 없음", "거래 없음"])

    def test_columns_line_up(self):
        for x, r in zip(glance.lines(NOTHING), glance.rows(NOTHING)):
            self.assertTrue(x.endswith("  " + r["n"]), x)
        starts = {krx.text_width(x[:-len(r["n"])]) for x, r in zip(glance.lines(NOTHING), glance.rows(NOTHING))}
        self.assertEqual(len(starts), 1)


if __name__ == "__main__":
    unittest.main()
