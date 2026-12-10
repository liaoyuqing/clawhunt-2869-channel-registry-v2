"""Zero-dependency AC1 check: copy this file anywhere and run it."""
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
# GB 32100-2016 Annex A: weighted factor W_i = 3^(i-1) mod 31, i = 1..17
WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
assert len(CHARSET) == 31
assert "I" not in CHARSET and "O" not in CHARSET
print("CHARSET=" + CHARSET + " len=" + str(len(CHARSET)) + " charset_ok=True")


CODES = (
    ("91330100225QH3F09B", "B"), ("91440300MN07MUPJFM", "M"), ("91350100QCEW659BP2", "2"),
    ("91330100225QH3F09C", "C"), ("91440300MN07MUPJFN", "N"), ("91350100QCEW659BP3", "3"),
)


def check_digit(body: str) -> str:
    total = sum(CHARSET.index(ch) * WEIGHTS[i] for i, ch in enumerate(body))
    return CHARSET[(31 - total % 31) % 31]


def check_digit_formula(body: str) -> str:
    weights = tuple(pow(3, i, 31) for i in range(17))
    total = sum(CHARSET.index(ch) * weights[i] for i, ch in enumerate(body))
    return CHARSET[(31 - total % 31) % 31]

formula = tuple(pow(3, i, 31) for i in range(17))
print("W=" + ",".join(str(w) for w in formula))
agree = sum(1 for a, b in zip(formula, WEIGHTS) if a == b)
codes_agree = sum(1 for code, _ in CODES if check_digit(code[:17]) == check_digit_formula(code[:17]))
print(f"cross_check={agree}/17 agree codes={codes_agree}/6")

for code, got in CODES:
    calc = check_digit(code[:17])
    print(f"code={code} calc={calc} got={got} ok={calc == got}")
