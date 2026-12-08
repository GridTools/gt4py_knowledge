# entry: f
# expect: reject-type
# judgement: type-def, rule: class
# status: current
@dataclass
class P:
    x: float
def f(p: P) -> float:
    return p.x
