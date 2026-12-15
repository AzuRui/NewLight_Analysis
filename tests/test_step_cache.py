"""The ordered step cache must be lossless, numbered, and re-loadable.

Design under test (measured in step_cache_format/probe.log): every step is written as
a float32 *BigTIFF* with zlib compression, because MJPG AVI is lossy and uncompressed
float32 TIFF costs 6.3 GB per step on a real 1500x1024x1024 movie.
"""

import json
import numpy as np
import tifffile
from unittest import mock

import analysis_core as core
from NewLight_Analysis import NewLightApp


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


def fractional_movie():
    """Float32 with sub-integer values, like a DeepCAD-RT output — the hard case."""
    rng = np.random.default_rng(3)
    return (rng.random((4, 6, 7), dtype=np.float32) * 997.3 + rng.random((4, 6, 7), dtype=np.float32)).astype(
        np.float32
    )


def structured_movie():
    """A smooth field plus small noise, which is what recordings actually look like."""
    frames, height, width = 48, 128, 128
    y = np.linspace(-1.0, 1.0, height, dtype=np.float32)[:, None]
    x = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :]
    base = 400.0 + 120.0 * np.exp(-(x * x + y * y) / 0.6)
    rng = np.random.default_rng(5)
    stack = np.repeat(base[None, :, :], frames, axis=0).astype(np.float32)
    return stack + (rng.standard_normal(stack.shape) * 2.0).astype(np.float32)


def test_prune_orphan_step_files_keeps_referenced_artifacts(tmp_path):
    movie = fractional_movie()
    manifest = core.init_step_cache(tmp_path / "cache")
    entry = core.record_step_cache(tmp_path / "cache", manifest, step_id=0, label="载入原始数据",
                                   kind="load", channels=(movie,))
    keep = tmp_path / "cache" / entry["files"][0]
    stray = tmp_path / "cache" / "step_009_中断的写入.tif"
    stray.write_bytes(b"partial")
    unrelated = tmp_path / "cache" / "notes.txt"
    unrelated.write_text("keep me", encoding="utf-8")

    removed = core.prune_orphan_step_files(tmp_path / "cache", manifest)

    assert removed == ["step_009_中断的写入.tif"]
    assert keep.exists()
    assert not stray.exists()
    assert unrelated.exists()
    assert core.referenced_step_files(manifest) == {entry["files"][0]}
    assert core.prune_orphan_step_files(tmp_path / "missing", manifest) == []


def test_record_then_load_is_byte_exact(tmp_path):
    movie = fractional_movie()
    manifest = core.init_step_cache(tmp_path / "cache", source_path="x.avi", fs=10.0)
    entry = core.record_step_cache(
        tmp_path / "cache", manifest, step_id=0, label="载入原始数据", kind="load",
        channels=(movie,), colors=("gray",),
    )

    reloaded = core.load_step_channels(tmp_path / "cache", entry)

    assert len(reloaded) == 1
    np.testing.assert_array_equal(reloaded[0], movie)
    assert reloaded[0].dtype == np.float32
    # A cache file is an ordinary TIFF, so it also opens through the normal load path.
    np.testing.assert_array_equal(core.load_movie(str(tmp_path / "cache" / entry["files"][0]))[0], movie)


def test_compressible_steps_shrink_on_disk(tmp_path):
    movie = structured_movie()
    manifest = core.init_step_cache(tmp_path / "cache")
    entry = core.record_step_cache(
        tmp_path / "cache", manifest, step_id=0, label="载入原始数据", kind="load", channels=(movie,)
    )
    cached = tmp_path / "cache" / entry["files"][0]
    plain = tmp_path / "plain.tif"
    tifffile.imwrite(str(plain), movie, photometric="minisblack", bigtiff=True, metadata=None)

    assert cached.stat().st_size < plain.stat().st_size
    assert core.step_cache_total_bytes(tmp_path / "cache", manifest) == cached.stat().st_size


def test_step_artifacts_are_bigtiff_so_large_steps_can_be_compressed(tmp_path):
    movie = fractional_movie()
    manifest = core.init_step_cache(tmp_path / "cache")
    entry = core.record_step_cache(
        tmp_path / "cache", manifest, step_id=0, label="时间 Bin 均值", kind="处理", channels=(movie,)
    )
    path = tmp_path / "cache" / entry["files"][0]
    with tifffile.TiffFile(path) as handle:
        assert handle.is_bigtiff
        assert handle.pages[0].dtype == np.dtype("float32")


def test_step_names_carry_index_label_and_channel(tmp_path):
    green = fractional_movie()
    red = fractional_movie() * 2
    names = core.save_step_channels(tmp_path, 7, "时间 Bin 均值 bin=2", (green, red))
    assert names == [
        "step_007_时间_Bin_均值_bin=2_ch1.tif",
        "step_007_时间_Bin_均值_bin=2_ch2.tif",
    ]
    single = core.save_step_channels(tmp_path, 8, "滑动平均", (green,))
    assert single == ["step_008_滑动平均.tif"]


def test_step_cache_folder_is_named_after_the_source_movie():
    cache_dir = core.step_cache_dir_for_source(r"E:\data\20260924_A09.avi")
    assert cache_dir.name == "20260924_A09_NewLight缓存"
    assert cache_dir.parent.as_posix().endswith("data")
    override = core.step_cache_dir_for_source(r"E:\data\a.avi", root=r"F:\cache")
    assert override.as_posix() == "F:/cache/a_NewLight缓存"


def test_manifest_keeps_steps_in_execution_order_with_their_parameters(tmp_path):
    cache = tmp_path / "cache"
    movie = fractional_movie()
    manifest = core.init_step_cache(cache, source_path="a.avi", fs=12.5)
    core.record_step_cache(cache, manifest, step_id=0, label="载入原始数据", kind="load",
                           channels=(movie,), colors=("gray",))
    binned = core.temporal_bin_mean_movie(movie, 2)
    core.record_step_cache(cache, manifest, step_id=2, label="时间 Bin 均值", kind="处理",
                           channels=(binned,), parent=0, parameters={"bin_frames": 2},
                           workflow_step={"function": "temporal_bin_mean_movie", "name": "时间 Bin 均值",
                                          "parameters": {"bin_frames": 2}},
                           deepcad_weight=0.7, fs=12.5)

    stored = core.read_step_cache(cache)
    entries = core.step_cache_entries(stored)

    assert [int(e["step"]) for e in entries] == [0, 2]
    assert entries[1]["parent"] == 0
    assert entries[1]["parameters"] == {"bin_frames": 2}
    assert entries[1]["deepcad_weight"] == 0.7
    assert entries[1]["fs"] == 12.5
    assert entries[1]["frame_count"] == 2
    assert entries[1]["bytes"] > 0
    assert stored["format"] == core.STEP_CACHE_FORMAT
    assert json.loads((cache / "steps.json").read_text(encoding="utf-8"))["source_path"] == "a.avi"
    assert core.next_step_id(stored) == 3
    assert int(core.latest_step_entry(stored)["step"]) == 2
    np.testing.assert_array_equal(core.load_step_channels(cache, entries[0])[0], movie)


def test_duplicate_step_numbers_are_rejected(tmp_path):
    cache = tmp_path / "cache"
    manifest = core.init_step_cache(cache)
    movie = fractional_movie()
    core.record_step_cache(cache, manifest, step_id=0, label="a", kind="load", channels=(movie,))
    try:
        core.record_step_cache(cache, manifest, step_id=0, label="b", kind="处理", channels=(movie,))
    except ValueError as exc:
        assert "重复" in str(exc)
    else:
        raise AssertionError("duplicate step numbers must fail")


def test_read_step_cache_ignores_foreign_or_broken_manifests(tmp_path):
    assert core.read_step_cache(tmp_path / "missing") is None
    other = tmp_path / "other"
    other.mkdir()
    (other / "steps.json").write_text(json.dumps({"format": "something_else"}), encoding="utf-8")
    assert core.read_step_cache(other) is None
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "steps.json").write_text("{not json", encoding="utf-8")
    assert core.read_step_cache(broken) is None


def test_ensure_step_cache_writable_reports_a_reason_instead_of_raising(tmp_path):
    good = tmp_path / "good"
    assert core.ensure_step_cache_writable(good) == (True, "")
    blocker = tmp_path / "blocker"
    blocker.write_text("i am a file", encoding="utf-8")
    ok, reason = core.ensure_step_cache_writable(blocker / "sub")
    assert ok is False
    assert reason


def build_cache_app(tmp_path, movie, channels=None, colors=("gray",)):
    app = NewLightApp.__new__(NewLightApp)
    channels = tuple(channels) if channels is not None else (movie,)
    app.state = core.AnalysisState(
        movie=movie,
        converted_channel_movies=channels,
        channel_colors=colors[: len(channels)],
        fs=10.0,
        source_path=str(tmp_path / "20260924_A09.avi"),
    )
    app.require_movie = lambda: True
    app.apply_protocol = lambda **kwargs: None
    app.apply_protocol_values = lambda protocol: None
    app.projection_mode = Var("max")
    app.acceleration = lambda: 1.0
    app.current_frame = Var(0)
    app.deepcad_enabled_var = Var(False)
    app.deepcad_weight_var = Var("0.7")
    app.deepcad_denoised_movie = None
    app.deepcad_denoised_channels = ()
    app.deepcad_cache_movie_id = None
    app.deepcad_cache_invalid_start_frames = None
    app._display_limits_cache = {}
    app._converted_frame_cache = (None, None, None)
    app._converted_projection_cache = {}
    app.step_cache_dir = None
    app.step_cache = None
    app.step_cache_current = None
    app.step_cache_selected = None
    app.step_cache_error = ""
    app.ui_callback_logs = []
    app.post_ui_callback = lambda callback, *args: app.ui_callback_logs.append((callback, args))
    app.logs = []
    app.log = lambda *args, **kwargs: app.logs.append(str(args[0] if args else ""))
    app.drained = 0

    def drain():
        pending, app.ui_callback_logs = list(app.ui_callback_logs), []
        for callback, args in pending:
            callback(*args)
        app.drained += 1

    app.drain_logs = drain
    app.push_history = lambda label, include_rois=False: None
    app.mark_movie_changed = lambda: None
    app.clear_deepcad_cache = lambda: None
    app.update_frame_controls = lambda: None
    app.update_channel_color_buttons = lambda: None
    app.redraw = lambda **kwargs: None
    app.tasks = []
    app.enqueue_task = lambda label, worker, finish=None, **kwargs: app.tasks.append(
        (label, worker, finish)
    )
    return app


def run_next_task(app):
    label, worker, finish = app.tasks.pop(0)
    cancel_event = mock.Mock()
    cancel_event.is_set.return_value = False
    finish(worker(cancel_event))
    return label


def test_a_movie_operation_appends_an_ordered_cache_step(tmp_path):
    raw = fractional_movie()
    app = build_cache_app(tmp_path, raw)
    app.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)

    app.apply_movie_operation(
        "时间 Bin 均值",
        lambda m: core.temporal_bin_mean_movie(m, 2),
        workflow_step={"function": "temporal_bin_mean_movie", "name": "时间 Bin 均值",
                       "parameters": {"bin_frames": 2}},
    )
    run_next_task(app)
    app.drain_logs()

    entries = core.step_cache_entries(app.step_cache)
    assert [int(e["step"]) for e in entries] == [0, 1]
    assert entries[1]["label"] == "时间 Bin 均值"
    assert entries[1]["parent"] == 0
    assert entries[1]["workflow_step"]["parameters"] == {"bin_frames": 2}
    assert entries[1]["files"] == ["step_001_时间_Bin_均值.tif"]
    assert app.step_cache_current == 1
    cache_files = list((tmp_path / "20260924_A09_NewLight缓存").glob("step_*.tif"))
    assert len(cache_files) == 2
    assert any("已缓存第001步" in line for line in app.logs), app.logs
    np.testing.assert_array_equal(
        core.load_step_channels(app.step_cache_dir, entries[1])[0],
        core.temporal_bin_mean_movie(raw, 2),
    )


def test_switching_to_an_earlier_step_restores_those_exact_pixels(tmp_path):
    raw = fractional_movie()
    app = build_cache_app(tmp_path, raw)
    app.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)
    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    run_next_task(app)
    assert app.state.movie.shape[0] == 2

    app.make_step_cache_current(0)

    label, worker, finish = app.tasks.pop(0)
    assert label.startswith("切换到缓存步骤 000")
    cancel_event = mock.Mock()
    cancel_event.is_set.return_value = False
    finish(worker(cancel_event))
    np.testing.assert_array_equal(app.state.movie, raw)
    assert app.step_cache_current == 0
    assert app.step_cache_selected == 0
    assert app.state.converted_channel_movies[0].shape == raw.shape


def test_a_next_operation_after_switching_records_the_step_it_came_from(tmp_path):
    raw = fractional_movie()
    app = build_cache_app(tmp_path, raw)
    app.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)
    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    run_next_task(app)
    app.make_step_cache_current(0)
    label, worker, finish = app.tasks.pop(0)
    cancel_event = mock.Mock()
    cancel_event.is_set.return_value = False
    finish(worker(cancel_event))

    app.apply_movie_operation("滑动平均", lambda m: core.frame_moving_average_movie(m, 3))
    run_next_task(app)

    entries = core.step_cache_entries(app.step_cache)
    assert [int(e["step"]) for e in entries] == [0, 1, 2]
    assert [e["parent"] for e in entries] == [None, 0, 0]
    assert entries[2]["label"] == "滑动平均"


def test_unwritable_cache_folder_degrades_to_memory_only(tmp_path):
    raw = fractional_movie()
    app = build_cache_app(tmp_path, raw)
    app.state.source_path = str(tmp_path) + "\x00forbidden"

    app.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)
    app.drain_logs()

    assert app.step_cache is None
    assert app.step_cache_error
    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    run_next_task(app)
    assert app.state.movie.shape[0] == 2, "the operation itself must still succeed"
    assert core.step_cache_entries(app.step_cache) == []


def test_reopening_a_cache_folder_sweeps_uncommitted_files(tmp_path):
    raw = fractional_movie()
    app = build_cache_app(tmp_path, raw)
    app.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)
    app.drain_logs()
    stray = app.step_cache_dir / "step_009_中断的写入.tif"
    stray.write_bytes(b"partial")

    second = build_cache_app(tmp_path, raw)
    second.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)
    second.drain_logs()

    assert not stray.exists()
    assert [int(e["step"]) for e in second.step_cache_entries()] == [0]
    assert any("未入库" in line for line in second.logs), second.logs
    np.testing.assert_array_equal(
        core.load_step_channels(second.step_cache_dir, second.step_cache_entries()[0])[0], raw)


def test_step_rows_mark_the_current_step_and_show_its_cost(tmp_path):
    raw = fractional_movie()
    app = build_cache_app(tmp_path, raw)
    app.setup_step_cache(source_path=app.state.source_path, channels=(raw,), colors=("gray",), fs=10.0)
    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    run_next_task(app)
    core.step_cache_entries(app.step_cache)[-1]["deepcad_weight"] = 0.7

    rows = app.step_cache_rows()

    assert [row["step"] for row in rows] == [0, 1]
    assert "当前" in rows[1]["label"] and "当前" not in rows[0]["label"]
    assert "含降噪 0.7" in rows[1]["label"]
    assert rows[1]["frames"] == 2
    assert float(rows[1]["megabytes"]) >= 0.0
