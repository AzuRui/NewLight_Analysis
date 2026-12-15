"""Movie operations must read the pixels the preview shows.

DeepCAD-RT was a render-layer blend only, so a time-domain step (时间 Bin 均值、
滑动平均) re-read ``state.movie`` — the raw frames — and the denoising was silently
dropped. These tests pin the corrected rule: when the DeepCAD-RT overlay is active,
the next operation's input is the blended movie/channel, and the blend is baked into
that step's result.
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


def build_app(movie, channels=(), colors=("green", "red"), denoised=None, denoised_channels=(),
              weight=1.0, enabled=True):
    app = NewLightApp.__new__(NewLightApp)
    app.state = core.AnalysisState(
        movie=movie,
        converted_channel_movies=tuple(channels),
        channel_colors=tuple(colors[: len(channels)]) if channels else (),
        fs=10.0,
    )
    app.require_movie = lambda: True
    app.apply_protocol = lambda **kwargs: None
    app.apply_protocol_values = lambda protocol: None
    app.projection_mode = Var("max")
    app.acceleration = lambda: 1.0
    app.current_frame = Var(0)
    app.deepcad_enabled_var = Var(enabled)
    app.deepcad_weight_var = Var(str(weight))
    app.deepcad_denoised_movie = denoised
    app.deepcad_denoised_channels = tuple(denoised_channels)
    app.deepcad_cache_movie_id = id(movie)
    app.deepcad_cache_invalid_start_frames = app.state.invalid_start_frames
    app.deepcad_projection_cache = {}
    app._display_limits_cache = {}
    app._converted_frame_cache = (None, None, None)
    app._converted_projection_cache = {}
    app.logs = []
    app.log = lambda *args, **kwargs: app.logs.append(str(args[0] if args else ""))
    tasks = []
    app.enqueue_task = lambda label, worker, finish=None, **kwargs: tasks.append((label, worker, finish))
    return app, tasks


def run_operation(app, tasks, func):
    app.apply_movie_operation("测试处理", func)
    assert len(tasks) == 1, "apply_movie_operation must enqueue exactly one task"
    cancel_event = mock.Mock()
    cancel_event.is_set.return_value = False
    return tasks[0][1](cancel_event)


def make_raw_and_denoised():
    raw = np.array([
        [[0.0, 10.0], [20.0, 30.0]],
        [[40.0, 50.0], [60.0, 70.0]],
        [[80.0, 90.0], [100.0, 110.0]],
        [[120.0, 130.0], [140.0, 150.0]],
    ], dtype=np.float32)
    denoised = raw + np.float32(1000.0)
    return raw, denoised


def test_temporal_bin_mean_reads_deepcad_blended_pixels():
    raw, denoised = make_raw_and_denoised()
    app, tasks = build_app(raw, denoised=denoised, weight=1.0)

    result = run_operation(app, tasks, lambda m: core.temporal_bin_mean_movie(m, 2))

    np.testing.assert_array_equal(result["movie"], core.temporal_bin_mean_movie(denoised, 2))
    assert not np.array_equal(result["movie"], core.temporal_bin_mean_movie(raw, 2))
    assert result["deepcad_weight"] == 1.0


def test_moving_average_reads_partial_deepcad_blend():
    raw, denoised = make_raw_and_denoised()
    app, tasks = build_app(raw, denoised=denoised, weight=0.4)

    result = run_operation(app, tasks, lambda m: core.frame_moving_average_movie(m, 3))

    blended = core.blend_movies(raw, denoised, 0.4)
    np.testing.assert_allclose(result["movie"], core.frame_moving_average_movie(blended, 3), rtol=0, atol=0)
    assert not np.allclose(result["movie"], core.frame_moving_average_movie(raw, 3))


def test_each_channel_is_blended_before_the_operation_runs():
    green = np.stack([np.full((2, 2), value, dtype=np.float32) for value in (0, 10, 20, 30)])
    red = np.stack([np.full((2, 2), value, dtype=np.float32) for value in (100, 110, 120, 130)])
    raw_movie = np.maximum(green, red)
    green_denoised = green + np.float32(5.0)
    red_denoised = red + np.float32(7.0)
    app, tasks = build_app(
        raw_movie,
        channels=(green, red),
        denoised=core.blend_movies(raw_movie, np.maximum(green_denoised, red_denoised), 0.5),
        denoised_channels=(green_denoised, red_denoised),
        weight=0.5,
    )

    result = run_operation(app, tasks, lambda m: core.temporal_bin_mean_movie(m, 2))

    blended_green = core.blend_movies(green, green_denoised, 0.5)
    blended_red = core.blend_movies(red, red_denoised, 0.5)
    np.testing.assert_array_equal(result["channels"][0], core.temporal_bin_mean_movie(blended_green, 2))
    np.testing.assert_array_equal(result["channels"][1], core.temporal_bin_mean_movie(blended_red, 2))
    np.testing.assert_array_equal(
        result["movie"], core.two_photon_analysis_movie(tuple(result["channels"]))
    )


def test_operation_reads_raw_pixels_when_deepcad_toggle_is_off():
    raw, denoised = make_raw_and_denoised()
    app, tasks = build_app(raw, denoised=denoised, weight=1.0, enabled=False)

    result = run_operation(app, tasks, lambda m: core.temporal_bin_mean_movie(m, 2))

    np.testing.assert_array_equal(result["movie"], core.temporal_bin_mean_movie(raw, 2))
    assert result["deepcad_weight"] == 0.0


def test_operation_reads_raw_pixels_when_deepcad_cache_is_stale():
    raw, denoised = make_raw_and_denoised()
    app, tasks = build_app(raw, denoised=denoised, weight=1.0)
    app.deepcad_cache_movie_id = -1  # denoise belongs to a previous movie

    result = run_operation(app, tasks, lambda m: core.temporal_bin_mean_movie(m, 2))

    np.testing.assert_array_equal(result["movie"], core.temporal_bin_mean_movie(raw, 2))
    assert result["deepcad_weight"] == 0.0


def test_finish_logs_that_the_denoise_was_baked_into_the_step():
    raw, denoised = make_raw_and_denoised()
    app, tasks = build_app(raw, denoised=denoised, weight=0.7)
    app.push_history = lambda label, include_rois=False: None
    app.mark_movie_changed = lambda: None
    app.update_frame_controls = lambda: None
    app.update_channel_color_buttons = lambda: None
    app.redraw = lambda **kwargs: None
    cleared = []
    app.clear_deepcad_cache = lambda: cleared.append(True)

    app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
    cancel_event = mock.Mock()
    cancel_event.is_set.return_value = False
    tasks[0][2](tasks[0][1](cancel_event))

    assert cleared, "the step result already contains the blend, so the overlay must be cleared"
    assert any("DeepCAD-RT 混合像素" in line for line in app.logs), app.logs
    assert any("处理完成：时间 Bin 均值" == line for line in app.logs), app.logs
