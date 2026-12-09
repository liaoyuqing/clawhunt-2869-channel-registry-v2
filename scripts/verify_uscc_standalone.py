"""Zero-dependency AC1 check: copy this file anywhere and run it."""
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)


def check_digit(body: str) -> str:
    total = sum(CHARSET.index(ch) * WEIGHTS[i] for i, ch in enumerate(body))
    return CHARSET[(31 - total % 31) % 31]


def validate(code: str) -> bool:
    if len(code) != 18 or any(ch not in CHARSET for ch in code):
        return False
    return code[17] == check_digit(code[:17])


CODES = (
    "225QH3F09MN07MUPJ7", "FQCEW659BPQD60FWTD", "EJ7BG7FWWUHF6PL71K",
    "225QH3F09MN07MUPJ8", "FQCEW659BPQD60FWTF", "EJ7BG7FWWUHF6PL71N",
)
for code in CODES:
    print(validate(code))
