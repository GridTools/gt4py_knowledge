# entry: f
# expect: omitted
# judgement: omitted, rule: fstring
# status: current
def f(x: float) -> bool:
    return f"{x}" == f"{x}"
