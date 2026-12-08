# entry: f
# expect: omitted
# judgement: omitted, rule: set
# status: current
def f(x: float) -> bool:
    return {x} == {x}
