# entry: f
# expect: omitted
# judgement: omitted, rule: exceptions-effects
# status: current
def f(x: float) -> float:
    try:
        return x
    finally:
        pass
