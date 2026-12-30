"""Real cache/Qt viewport regressions for scoped waveform queries."""
import csv
from threading import Event
import fast_blf_core as core
import pytest
from gui import plot_view
from make_plot_perf_fixture import generate
from tests.test_export_formula import app, _wait


class QueryRecorder:
    def __init__(self, session):
        self.session = session
        self.scopes = []

    def __getattr__(self, name):
        return getattr(self.session, name)

    def view_keys(self, t0, t1, width, keys):
        self.scopes.append((width, set(keys)))
        return self.session.view_keys(t0, t1, width, keys)

    def view(self, t0, t1, width):
        self.scopes.append((width, None))
        return self.session.view(t0, t1, width)

    def view_keys_packed(self, t0, t1, width, keys):
        self.scopes.append((width, set(keys)))
        return self.session.view_keys_packed(t0, t1, width, keys)

    def view_packed(self, t0, t1, width):
        self.scopes.append((width, None))
        return self.session.view_packed(t0, t1, width)


def test_scoped_native_views_preserve_extrema_and_active_signals(tmp_path):
    manifest = generate(tmp_path / "fixture", 64)
    keys = [f"ch1/{m['name']}/{s['name']}" for m in manifest["catalog"] for s in m["signals"]]
    cfg = {"blf_paths": [str(tmp_path / "fixture/plot_perf.blf")],
           "dbc_by_channel": {1: str(tmp_path / "fixture/plot_perf.dbc")},
           "selected": {"1": {m["name"]: [s["name"] for s in m["signals"]] for m in manifest["catalog"]}},
           "time_format": "relative_s", "cache_dir": str(tmp_path / "cache")}
    session = core.open_plot_session(cfg)
    try:
        session.add_signals(keys)
        bounds = session.time_bounds()
        t0, t1 = bounds["t_min"], bounds["t_max"]
        subset = keys[::4]
        small = session.view_keys(t0, t1, 32, subset + ["unknown", subset[0]])
        assert not small["truncated"]
        assert {row["key"] for row in small["series"]} == set(subset)
        assert len(small["t"]) <= 32
        for row in small["series"]:
            assert min(row["min"]) == -300 and max(row["max"]) == 300
        assert session.view_keys(t0, t1, 32, [])["series"] == []
        full = session.view(t0, t1, 32)
        assert {row["key"] for row in full["series"]} == set(keys)
    finally:
        session.close()


def test_scrolling_queries_and_paints_only_exposed_lanes_and_exports_all(app, tmp_path):
    manifest = generate(tmp_path / "fixture", 2048)
    keys = [f"ch1/{m['name']}/{s['name']}" for m in manifest["catalog"] for s in m["signals"]]
    cfg = {"blf_paths": [str(tmp_path / "fixture/plot_perf.blf")],
           "dbc_by_channel": {1: str(tmp_path / "fixture/plot_perf.dbc")},
           "selected": {"1": {m["name"]: [s["name"] for s in m["signals"]] for m in manifest["catalog"]}},
           "time_format": "relative_s", "cache_dir": str(tmp_path / "cache")}
    session = QueryRecorder(core.open_plot_session(cfg))
    session.add_signals(keys)
    ws = plot_view.PreviewWorkspace()
    ws.resize(1000, 510)
    ws.show()
    app.processEvents()
    canvas = ws.canvas
    try:
        ws.set_session(session, session.info(), session.stats(keys), cfg, keys, settings={"mode": "lanes"})
        canvas.fit_all()
        _wait(app, lambda: 0 < len(canvas.waveform_viewport_keys()) < len(keys)
              and set(canvas.waveform_viewport_keys()).issubset(canvas._cache), 5, "initial viewport")
        initial = set(canvas.waveform_viewport_keys())
        assert session.scopes[-1][1] == initial
        assert set(canvas._cache) == initial
        assert set(canvas.active_keys()) == set(keys)

        painted = []
        draw = canvas._draw_series
        canvas._draw_series = lambda painter, key: (painted.append(key), draw(painter, key))[1]
        canvas._backing_pixmap = None  # inspect the static rebuild, not a cached blit
        canvas.update()
        _wait(app, lambda: bool(painted), 5, "paint")
        assert set(painted).issubset(initial)

        # Numeric readouts for unexposed lanes are bounded point queries,
        # and the covered waveforms remain limited to the actual viewport.
        offscreen = next(key for key in keys if key not in initial)
        canvas.set_ab_mode(True)
        _wait(app, lambda: canvas._cursor_a is not None and canvas._reading(offscreen, canvas._cursor_a).value is not None,
              5, "offscreen point readout")
        assert any(width <= 9 and offscreen in scope for width, scope in session.scopes if scope is not None)
        # Formula oracle for the actual neighbouring frames. A second display
        # cache would reproduce the same downsampling error on both surfaces.
        for key in (offscreen, keys[0]):
            msg, word = divmod(keys.index(key), 4)
            for time in (canvas._cursor_a, canvas._cursor_b):
                tick = (time - (msg * 10000 // 6) / 1e6) * 100
                start = int(tick)

                def physical(index):
                    raw = (index * 17 + msg * 997 + word * 313) % 12001 - 6000
                    return raw * (0.001 if word % 2 else 0.01)

                expected = physical(start) + (tick - start) * (physical(start + 1) - physical(start))
                assert canvas._reading(key, time).value == pytest.approx(expected, abs=1e-5)
        canvas.set_ab_mode(False)

        painted.clear()
        bar = ws.scroll.verticalScrollBar()
        assert bar.maximum() > 0
        bar.setValue(bar.maximum())
        _wait(app, lambda: not set(canvas.waveform_viewport_keys()).intersection(initial)
              and set(canvas.waveform_viewport_keys()).issubset(canvas._cache), 5, "scrolled viewport")
        scrolled = set(canvas.waveform_viewport_keys())
        assert scrolled and set(canvas._cache) == scrolled
        assert any(scope == scrolled and width > 9 for width, scope in session.scopes)
        app.processEvents()
        painted.clear()
        canvas._backing_pixmap = None
        canvas.update()
        _wait(app, lambda: bool(painted), 5, "scrolled paint")
        assert set(painted).issubset(scrolled)

        target = tmp_path / "window.csv"
        ws.export_window_csv(str(target))
        with target.open(encoding="utf-8-sig") as stream:
            header = next(csv.reader(stream))
        assert all(f"{key}_min" in header for key in keys)
        painted.clear()
        assert not canvas.grab_full_waveform().isNull()
        assert set(painted) == set(keys)
        assert set(canvas._cache) == scrolled

        # Overlay and common-unit layouts must refill any newly exposed keys.
        ws.apply_mode("multi_axis")
        _wait(app, lambda: set(canvas._cache) == set(keys), 5, "overlay scope")
        ws.apply_mode("unit_lanes")
        _wait(app, lambda: set(canvas.waveform_viewport_keys()).issubset(canvas._cache), 5, "unit lanes scope")
        assert set(canvas.active_keys()) == set(keys)
    finally:
        ws.close()
        app.processEvents()


def test_late_numeric_readouts_do_not_reposition_floating_controls(app, monkeypatch):
    ws = plot_view.PreviewWorkspace()
    ws.resize(1000, 510)
    ws.show()
    app.processEvents()
    try:
        payload = {"ab_enabled": True, "cursor_a": 1.0, "cursor_b": 2.0,
                   "dt": 1.0, "freq_hz": 1.0,
                   "rows": [{"key": "offscreen", "val_a": None, "val_b": None}]}
        positioned = []
        original = ws._position_floating_overlays
        monkeypatch.setattr(ws, "_position_floating_overlays", lambda: (positioned.append(True), original())[1])
        ws._on_cursor_float_updated(payload)
        assert ws.cursor_float_strip.isVisible()
        assert positioned == [True]
        geometry = ws.cursor_float_strip.geometry()

        # Async results arrive with the same times and new numeric values.
        # They must still update the panels, but need no float geometry work.
        payload["rows"] = [{"key": "offscreen", "val_a": 3.0, "val_b": 6.0, "delta": 3.0}]
        ws._on_cursor_float_updated(payload)
        assert positioned == [True]
        assert ws.cursor_float_strip.geometry() == geometry
        payload["cursor_b"] = 2.5
        ws._on_cursor_float_updated(payload)
        assert positioned == [True, True]
    finally:
        ws.close()
        app.processEvents()

def test_session_cursor_uses_real_samples_across_layouts(app, tmp_path):
    fixture = tmp_path / "fixture"
    catalog = generate(fixture, 5000)["catalog"]
    message = catalog[0]["name"]
    key = f"ch1/{message}/Voltage"
    cfg = {"blf_paths": [str(fixture / "plot_perf.blf")],
           "dbc_by_channel": {1: str(fixture / "plot_perf.dbc")},
           "selected": {"1": {message: ["Voltage"]}},
           "time_format": "relative_s", "cache_dir": str(tmp_path / "cache")}
    session = core.open_plot_session(cfg)
    canvas = plot_view.PlotCanvas()
    try:
        session.add_signals([key])
        canvas.set_session(session, session.info(), session.stats([key]), initial_keys=[key])
        canvas.set_ab_mode(True)
        for width in (1599, 1663):
            canvas.resize(width, 600)
            for lo, hi, a, b in ((0, 42, 10.5, 31.5), (4, 10, 5.5, 8.5)):
                canvas.set_view_window(lo, hi, coarse=False)
                canvas.set_cursor_time("a", a)
                canvas.set_cursor_time("b", b)
                _wait(app, lambda: canvas._reading(key, b).value is not None
                      and canvas._reading(key, a).value is not None, 5, "numeric A/B")
                expected = [((round(t * 100) * 17) % 12001 - 6000) * .01 for t in (a, b)]
                row = canvas._cursor_data_payload()["rows"][0]
                assert [row["val_a"], row["val_b"]] == pytest.approx(expected)
                assert row["delta"] == pytest.approx(expected[1] - expected[0])

        # A one-pixel render must not replace an accepted point with the view mean.
        canvas.set_cursor_time("a", 5.5)
        _wait(app, lambda: not canvas._point_readouts.pending, 5, "resized canvas")
        canvas._request_view(1, force=True)
        assert canvas._reading(key, 5.5).value == pytest.approx(33.5)
        assert canvas.cache_for(key).means[0] != pytest.approx(33.5)

        canvas.set_cursor_time("a", 5.5075)
        _wait(app, lambda: canvas._reading(key, 5.5075).value is not None, 5, "line")
        assert canvas._reading(key, 5.5075).value == pytest.approx(33.6275, abs=1e-5)
        canvas.set_series_line_style(key, "step")
        _wait(app, lambda: canvas._reading(key, 5.5075).value is not None, 5, "step")
        assert canvas._reading(key, 5.5075).value == pytest.approx(33.50)
        canvas.set_series_line_style(key, "scatter")
        _wait(app, lambda: canvas._reading(key, 5.5075).value is not None, 5, "nearest")
        assert canvas._reading(key, 5.5075).value == pytest.approx(33.67)
    finally:
        canvas.close_session()
        canvas.close()
        app.processEvents()

def test_numeric_gaps_and_latest_only_mailbox(app):
    from gui import plot_viewport
    from gui.plot_enum_query import EnumSampleQuery

    # A step needs a predecessor. A declared acquisition gap has no reading.
    row = {"key": "sig", "mean": [], "right": (2., 40.)}
    sample = plot_view.PlotCanvas._sample_at_time
    assert plot_viewport._point_value(row, 1., "step", sample) is None
    assert plot_viewport._point_value(row, 1., "line", sample) == 40.
    row.update(left=(0., 10.), gaps=[(0., 2.)])
    assert plot_viewport._point_value(row, 1., "line", sample) is None
    assert plot_viewport._point_value(None, 1., "line", sample) is None

    started, release = Event(), Event()
    query = EnumSampleQuery(immediate=True)
    accepted = []

    def blocked(keys, times):
        started.set()
        assert release.wait(5)
        return {"sig": [-1.]}

    query.changed.connect(lambda: accepted.append(query.value("sig", 2.)))
    try:
        query.set_source(blocked)
        query.request(["sig"], [1.], mode="line", offset=0.)
        _wait(app, started.is_set, 5, "blocked cursor request")
        query.set_source(lambda keys, times: {"sig": [20.]})
        query.request(["sig"], [2.], mode="line", offset=0.)
        release.set()
        _wait(app, lambda: not query.pending, 5, "latest cursor request")
        assert accepted == [20.]
        assert query.value("sig", 1.) is None
    finally:
        release.set()
