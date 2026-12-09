"""Zero-dependency AC1 check: copy this file anywhere and run it."""
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
assert len(CHARSET) == 31
assert "I" not in CHARSET and "O" not in CHARSET
print("CHARSET=" + CHARSET + " len=" + str(len(CHARSET)) + " charset_ok=True")


def check_digit(body: str) -> str:
    total = sum(CHARSET.index(ch) * WEIGHTS[i] for i, ch in enumerate(body))
    return CHARSET[(31 - total % 31) % 31]


def validate(code: str) -> bool:
    if len(code) != 18 or any(ch not in CHARSET for ch in code):
        return False
    return code[17] == check_digit(code[:17])


CODES = (
    ("225QH3F09MN07MUPJ7", "7"), ("FQCEW659BPQD60FWTD", "D"), ("EJ7BG7FWWUHF6PL71K", "K"),
    ("225QH3F09MN07MUPJ8", "8"), ("FQCEW659BPQD60FWTF", "F"), ("EJ7BG7FWWUHF6PL71N", "N"),
)
for code, got in CODES:
    calc = check_digit(code[:17])
    print(f"code={code} calc={calc} got={got} ok={calc == got}")
