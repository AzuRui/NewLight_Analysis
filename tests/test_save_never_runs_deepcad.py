"""保存 writes the pixels on screen and never starts a DeepCAD-RT run of its own.

The save path used to key off the checkbox alone: 保存 with the toggle on but no live overlay —
which is exactly the state after a cached step baked the denoise into its pixels, and also the
state while the preview is still running or when the GPU backend is missing — called
``run_deepcad_sources`` inside the save task. That made a pure I/O action need the backend,
denoised already-denoised pixels a second time, and then re-installed that second pass as the
preview overlay, so the picture changed after saving.

The rule these tests pin: ``save_current_movie`` takes one ``deepcad_blend_snapshot()`` on the
UI thread (the same criterion the display and every processing step use), blends with it when it
exists, logs instead of running when it does not, and leaves the overlay untouched either way.
"""

import numpy as np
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


def build_app(tmp_path, movie, channels=(), colors=("green", "red"), denoised=None,
              denoised_channels=(), weight=0.7, enabled=True):
    app = NewLightApp.__new__(NewLightApp)
    app.state = core.AnalysisState(
        movie=movie,
        converted_channel_movies=tuple(channels),
        channel_colors=tuple(colors[: len(channels)]) if channels else (),
        fs=10.0,
    )
    app.require_movie = lambda: True
    app.ask_current_movie_save_path = lambda: tmp_path / "session.tif"
    app.movie_output_bit_depth = lambda path: 16
    app.display_controls = lambda: (1.0, 99.0, 0.0, 100.0)
    app.projection_mode = Var("max")
    app.acceleration = lambda: 1.0
    app.current_frame = Var(0)
    app.apply_protocol = lambda **kwargs: None
    app.apply_protocol_values = lambda protocol: None
    app.push_history = lambda label, include_rois=False: None
    app.mark_movie_changed = lambda: None
    app.update_frame_controls = lambda: None
    app.update_channel_color_buttons = lambda: None
    app.prepare_cache_step = lambda *args, **kwargs: {}
    app.commit_cache_step = lambda *args, **kwargs: None
    app.discard_cache_step = lambda *args, **kwargs: None
    app.deepcad_enabled_var = Var(enabled)
    app.deepcad_weight_var = Var(str(weight))
    app.deepcad_denoised_movie = denoised
    app.deepcad_denoised_channels = tuple(denoised_channels)
    app.deepcad_cache_movie_id = id(movie)
    app.deepcad_cache_invalid_start_frames = app.state.invalid_start_frames
    app.deepcad_projection_cache = {}
    app.deepcad_last_preview_weight = None
    app.deepcad_running = False
    app.deepcad_running_token = None
    app.deepcad_last_error = ""
    app.deepcad_request_token = 0
    app._display_limits_cache = {}
    app._converted_frame_cache = (None, None, None)
    app._converted_projection_cache = {}
    app.redraw_calls = []
    app.redraw = lambda **kwargs: app.redraw_calls.append(kwargs)
    app.clear_channel_render_cache = lambda: None
    app.logs = []
    app.log = lambda *args, **kwargs: app.logs.append(str(args[0] if args else ""))

    def no_backend(*args, **kwargs):
        raise AssertionError("保存 must never call run_deepcad_sources")

    app.run_deepcad_sources = no_backend
    written = []
    app.save_movie_to_path = lambda movie, path, **kwargs: written.append((movie, path, kwargs))
    tasks = []
    app.enqueue_task = lambda label, worker, finish=None, **kwargs: tasks.append(
        (label, worker, finish)
    )
    return app, tasks, written


def cancel_event():
    event = mock.Mock()
    event.is_set.return_value = False
    return event


def raw_movie():
    return np.array([
        [[0.0, 10.0], [20.0, 30.0]],
        [[40.0, 50.0], [60.0, 70.0]],
    ], dtype=np.float32)


def test_save_with_the_toggle_on_but_no_overlay_writes_the_displayed_pixels(tmp_path):
    movie = raw_movie()
    app, tasks, written = build_app(tmp_path, movie, denoised=None)

    app.save_current_movie()

    assert len(tasks) == 1
    assert tasks[0][0] == "保存当前视频", tasks[0][0]
    tasks[0][2](tasks[0][1](cancel_event()))
    np.testing.assert_array_equal(written[0][0], movie)
    assert any("按屏幕现状保存" in line for line in app.logs), app.logs
    assert not any("已加入任务流" in line for line in app.logs), app.logs


def test_save_blends_a_live_overlay_without_calling_the_backend(tmp_path):
    movie = raw_movie()
    denoised = movie + np.float32(1000.0)
    app, tasks, written = build_app(tmp_path, movie, denoised=denoised, weight=0.7)

    app.save_current_movie()

    assert tasks[0][0] == "保存 DeepCAD-RT 混合视频", tasks[0][0]
    tasks[0][2](tasks[0][1](cancel_event()))
    np.testing.assert_array_equal(written[0][0], core.blend_movies(movie, denoised, 0.7))
    assert not any("按屏幕现状保存" in line for line in app.logs), app.logs
    assert any("DeepCAD-RT 混合视频已保存" in line for line in app.logs), app.logs


def test_a_stale_overlay_is_not_blended_at_save_time(tmp_path):
    movie = raw_movie()
    denoised = movie + np.float32(1000.0)
    app, tasks, written = build_app(tmp_path, movie, denoised=denoised, weight=0.7)
    app.deepcad_cache_movie_id = -1  # the preview belongs to a previous movie

    app.save_current_movie()
    tasks[0][2](tasks[0][1](cancel_event()))

    assert tasks[0][0] == "保存当前视频", tasks[0][0]
    np.testing.assert_array_equal(written[0][0], movie)
    assert any("按屏幕现状保存" in line for line in app.logs), app.logs


def test_gray_channel_save_blends_each_channel_from_the_overlay_only(tmp_path):
    green = np.stack([np.full((2, 2), value, dtype=np.float32) for value in (0, 10)])
    red = np.stack([np.full((2, 2), value, dtype=np.float32) for value in (100, 110)])
    movie = np.maximum(green, red)
    green_denoised = green + np.float32(5.0)
    red_denoised = red + np.float32(7.0)
    app, tasks, written = build_app(
        tmp_path,
        movie,
        channels=(green, red),
        colors=("gray", "gray"),
        denoised=core.blend_movies(movie, np.maximum(green_denoised, red_denoised), 0.5),
        denoised_channels=(green_denoised, red_denoised),
        weight=0.5,
    )

    app.save_current_movie()

    assert tasks[0][0] == "保存各通道视频", tasks[0][0]
    payload = tasks[0][1](cancel_event())
    tasks[0][2](payload)
    assert [str(path.name) for _, path, _ in written] == ["session_ch1.tif", "session_ch2.tif"]
    np.testing.assert_array_equal(written[0][0], core.blend_movies(green, green_denoised, 0.5))
    np.testing.assert_array_equal(written[1][0], core.blend_movies(red, red_denoised, 0.5))
    assert any("已分别保存各通道视频（含 DeepCAD-RT 混合像素）" in line for line in app.logs), app.logs


def test_pseudocolor_save_hands_the_overlay_to_the_encoder_without_running_the_backend(tmp_path):
    green = np.linspace(0.0, 100.0, 2 * 4 * 5, dtype=np.float32).reshape(2, 4, 5)
    red = np.linspace(100.0, 0.0, 2 * 4 * 5, dtype=np.float32).reshape(2, 4, 5)
    movie = np.maximum(green, red)
    app, tasks, _ = build_app(
        tmp_path,
        movie,
        channels=(green, red),
        colors=("green", "red"),
        denoised=np.zeros_like(movie),
        denoised_channels=(green + 1.0, red + 2.0),
        weight=0.4,
    )

    app.save_current_movie()

    assert tasks[0][0] == "保存伪彩视频（合成 + 各颜色单通道）", tasks[0][0]
    payload = tasks[0][1](cancel_event())
    tasks[0][2](payload)
    assert payload["weight"] == 0.4
    assert payload["path"].exists()
    assert [item.name for item in payload["channel_paths"]] == ["session_绿色.tif", "session_红色.tif"]


def test_saving_leaves_the_preview_overlay_exactly_as_it_was(tmp_path):
    movie = raw_movie()
    denoised = movie + np.float32(1000.0)
    app, tasks, _ = build_app(tmp_path, movie, denoised=denoised, weight=0.7)

    app.save_current_movie()
    tasks[0][2](tasks[0][1](cancel_event()))

    assert app.deepcad_denoised_movie is denoised
    assert app.deepcad_cache_movie_id == id(movie)
    assert app.deepcad_enabled_var.get() is True
    assert app.redraw_calls == []


def test_a_baked_step_resets_the_denoise_toggle(tmp_path):
    movie = raw_movie()
    denoised = movie + np.float32(1000.0)
    app, tasks, _ = build_app(tmp_path, movie, denoised=denoised, weight=0.7)

    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    assert app.deepcad_enabled_var.get() is True, "the toggle stays on until the task finishes"
    tasks[0][2](tasks[0][1](cancel_event()))

    assert app.deepcad_enabled_var.get() is False
    assert app.deepcad_denoised_movie is None
    assert app.deepcad_request_token == 1
    assert any("降噪开关已复位" in line for line in app.logs), app.logs
    assert any("DeepCAD-RT 混合像素" in line for line in app.logs), app.logs


def test_a_step_without_a_baked_blend_leaves_the_toggle_alone(tmp_path):
    movie = raw_movie()
    app, tasks, _ = build_app(tmp_path, movie, denoised=None)

    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    tasks[0][2](tasks[0][1](cancel_event()))

    assert app.deepcad_enabled_var.get() is True
    assert not any("降噪开关已复位" in line for line in app.logs), app.logs
