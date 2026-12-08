import numpy as np

from app.analysis import structure as st


def zigzag(points, steps=6):
    xs = []
    for a, b in zip(points, points[1:]):
        xs.extend(np.linspace(a, b, steps, endpoint=False))
    xs.append(points[-1])
    return np.array(xs)


def test_swings_labels_uptrend():
    c = zigzag([100, 110, 105, 115, 108, 120, 112, 125])
    sw = st.find_swings(c + 0.1, c - 0.1, 2, 2)
    labels = [s.label for s in sw if s.label]
    assert "HH" in labels and "HL" in labels and "LL" not in labels
    assert st.structure_bias(sw)[0] == "bullish"


def test_bos_then_choch():
    c = zigzag([100, 110, 105, 115, 108, 120, 112, 100, 95])
    sw = st.find_swings(c + 0.1, c - 0.1, 2, 2)
    ev = st.structure_events(c, sw, right=2)
    kinds = [(e.kind, e.direction) for e in ev]
    assert ("BOS", "bullish") in kinds
    assert ("CHoCH", "bearish") in kinds


def test_fvg_detection():
    h = np.array([10, 11, 15, 16, 16.5]); l = np.array([9, 10, 12, 14, 15.5]); c = np.array([10, 11, 14, 15, 16])
    fvg = st.fair_value_gaps(h, l, c)
    assert fvg and fvg[0]["direction"] == "bullish" and fvg[0]["bottom"] == 10 and fvg[0]["top"] == 12


def test_sweep_detection():
    c = zigzag([100, 110, 104, 112, 106, 111])
    h, l = c + 0.2, c - 0.2
    sw = st.find_swings(h, l, 2, 2)
    low_lvl = min(s.price for s in sw if s.kind == "low")
    h = np.append(h, 107.0); l = np.append(l, low_lvl - 1); c = np.append(c, 106.5)
    r = st.detect_sweep(h, l, c, sw)
    assert r and r["direction"] == "bullish"


def test_fibonacci_levels_inside_leg():
    h = np.linspace(100, 200, 50); l = h - 1
    f = st.fibonacci(h, l)
    assert f["leg"] == "up" and 99 < f["levels"]["0.618"] < 200
