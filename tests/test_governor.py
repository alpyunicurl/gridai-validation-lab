"""Known-issue regression, not a held-out or blinded evaluation."""
import sys
from pathlib import Path
import math
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "v4"))
from model import Model, Params

def main():
    p = Params(guard=False)
    for mode in ("GFM", "GFL"):
        m = Model(p, mode, .8)
        for speed in (-.003, .002):
            y = m.initial.copy()
            y[1] = speed
            y[2] += .01
            derivative = m.observe(y, 0.)["dy"][2]
            expected = (m.Pm0 - p.kg * speed - y[2]) / p.tg
            if not math.isclose(derivative, expected, rel_tol=1e-12, abs_tol=1e-12):
                raise AssertionError(f"{mode}: {derivative=} != {expected=}")
    print("PASS: 4 governor equation checks in two modes")

if __name__ == "__main__":
    main()
