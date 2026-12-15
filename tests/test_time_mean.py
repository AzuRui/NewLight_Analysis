"""Numeric and protocol-mapping checks for the two temporal mean operations."""

import math

import numpy as np
import pytest

import analysis_core as core


def reference_bin_mean(movie, bin_frames):
    frames = movie.shape[0]
    out = np.empty((math.ceil(frames / bin_frames),) + movie.shape[1:], dtype=np.float32)
    for index in range(out.shape[0]):
        out[index] = movie[index * bin_frames : min(frames, index * bin_frames + bin_frames)].mean(0)
    return out


def reference_moving_average(movie, window):
    frames = movie.shape[0]
    half = (window - 1) // 2
    out = np.empty_like(movie)
    for frame in range(frames):
        picked = [movie[min(max(j, 0), frames - 1)] for j in range(frame - half, frame - half + window)]
        out[frame] = np.mean(np.asarray(picked, dtype=np.float64), axis=0)
    return out.astype(np.float32)


def test_temporal_bin_mean_keeps_the_spatial_grid_and_only_shortens_time():
    rng = np.random.default_rng(7)
    movie = rng.random((37, 6, 9)).astype(np.float32) * 100.0

    binned = core.temporal_bin_mean_movie(movie, bin_frames=5)

    assert binned.shape == (8, 6, 9)
    assert binned.dtype == np.float32
    assert binned.shape[1:] == movie.shape[1:]
    np.testing.assert_allclose(binned, reference_bin_mean(movie, 5), rtol=1e-6, atol=1e-4)
    # The trailing group holds fewer frames than the bin size and is still an average.
    np.testing.assert_allclose(binned[-1], movie[35:37].mean(0), rtol=1e-6, atol=1e-4)


def test_temporal_bin_mean_is_exact_for_divisible_counts_and_identity_for_one_frame():
    movie = np.arange(4 * 2 * 3, dtype=np.float32).reshape(4, 2, 3)

    binned = core.temporal_bin_mean_movie(movie, bin_frames=2)

    np.testing.assert_allclose(binned[0], movie[0:2].mean(0))
    np.testing.assert_allclose(binned[1], movie[2:4].mean(0))
    assert binned.shape == (2, 2, 3)
    np.testing.assert_array_equal(core.temporal_bin_mean_movie(movie, bin_frames=1), movie)


def test_temporal_bin_mean_preserves_the_intensity_scale():
    rng = np.random.default_rng(11)
    movie = (rng.random((400, 8, 8)).astype(np.float32) * 40.0 + 10.0)
    movie *= np.linspace(1.0, 0.6, movie.shape[0], dtype=np.float32)[:, None, None]

    binned = core.temporal_bin_mean_movie(movie, bin_frames=8)

    assert float(binned.mean()) == pytest.approx(float(movie.mean()), rel=1e-6)
    assert float(np.median(binned.std(0))) < float(np.median(movie.std(0)))


def test_temporal_bin_mean_rejects_wrong_dimensionality():
    with pytest.raises(ValueError, match="三维视频"):
        core.temporal_bin_mean_movie(np.zeros((4, 4), dtype=np.float32), bin_frames=2)


def test_frame_moving_average_is_centered_and_keeps_shape_and_frames():
    rng = np.random.default_rng(3)
    movie = rng.random((21, 5, 7)).astype(np.float32)

    smoothed = core.frame_moving_average_movie(movie, window=5)

    assert smoothed.shape == movie.shape
    assert smoothed.dtype == np.float32
    np.testing.assert_allclose(smoothed, reference_moving_average(movie, 5), rtol=1e-5, atol=1e-4)
    np.testing.assert_allclose(smoothed[10], movie[8:13].mean(0), rtol=1e-6, atol=1e-5)


def test_frame_moving_average_edges_replicate_instead_of_darkening():
    movie = np.full((9, 3, 3), 80.0, dtype=np.float32)

    smoothed = core.frame_moving_average_movie(movie, window=5)

    np.testing.assert_allclose(smoothed, movie, rtol=0, atol=1e-5)
    assert float(smoothed[0].min()) > 79.0
    assert float(smoothed[-1].min()) > 79.0


def test_frame_moving_average_window_one_is_identity_and_noise_is_reduced():
    rng = np.random.default_rng(5)
    signal = np.tile(np.linspace(0.0, 1.0, 600, dtype=np.float32)[:, None, None], (1, 4, 4))
    movie = (signal + rng.normal(0.0, 0.05, signal.shape).astype(np.float32)).astype(np.float32)

    np.testing.assert_array_equal(core.frame_moving_average_movie(movie, window=1), movie)
    smoothed = core.frame_moving_average_movie(movie, window=9)

    residual = smoothed - signal
    assert float(residual.std()) < float((movie - signal).std())
    assert float(smoothed.mean()) == pytest.approx(float(movie.mean()), rel=1e-4)


def test_frame_moving_average_even_window_takes_one_extra_later_frame():
    movie = np.arange(6, dtype=np.float32).reshape(6, 1, 1)

    smoothed = core.frame_moving_average_movie(movie, window=4)

    # half = (4 - 1) // 2 = 1, so the window is [t-1, t+2].
    np.testing.assert_allclose(smoothed[2, 0, 0], np.mean([1.0, 2.0, 3.0, 4.0]))
    np.testing.assert_allclose(smoothed[0, 0, 0], np.mean([0.0, 0.0, 1.0, 2.0]))
    np.testing.assert_allclose(smoothed[5, 0, 0], np.mean([4.0, 5.0, 5.0, 5.0]))


def test_time_bin_frame_bounds_maps_only_bins_inside_the_valid_range():
    # 10 frames with a 3-frame bin -> bins [0..2] [3..5] [6..8] [9].
    assert core.time_bin_frame_bounds(10, 3) == (4, 0, 0)
    assert core.time_bin_frame_bounds(10, 3, invalid_start_frames=2) == (4, 1, 0)
    assert core.time_bin_frame_bounds(10, 3, invalid_start_frames=3) == (4, 1, 0)
    assert core.time_bin_frame_bounds(10, 3, invalid_end_frames=2) == (4, 0, 2)
    assert core.time_bin_frame_bounds(10, 3, invalid_end_frames=1) == (4, 0, 1)
    assert core.time_bin_frame_bounds(9, 3, invalid_end_frames=0) == (3, 0, 0)
    assert core.time_bin_frame_bounds(9, 3, invalid_end_frames=2) == (3, 0, 1)


def test_time_bin_frame_bounds_rejects_a_bin_covering_the_movie():
    with pytest.raises(ValueError, match="必须小于视频总帧数"):
        core.time_bin_frame_bounds(10, 10)
    with pytest.raises(ValueError, match="无效帧范围"):
        core.time_bin_frame_bounds(10, 2, invalid_start_frames=6, invalid_end_frames=4)


def test_remap_protocol_for_time_bin_scales_rate_windows_and_triggers():
    protocol = {
        "frame_count": 1000,
        "fs": 30.0,
        "invalid_start_frames": 10,
        "invalid_end_frames": 5,
        "baseline_start_frame": 100,
        "baseline_duration_frames": 200,
        "current_frame": 637,
        "trigger_frames": np.array([29, 30, 31, 999], dtype=int),
    }

    adapted, notes = core.remap_protocol_for_time_bin(protocol, 10)

    assert adapted["frame_count"] == 100
    assert adapted["fs"] == pytest.approx(3.0)
    assert adapted["invalid_start_frames"] == 1
    assert adapted["invalid_end_frames"] == 1
    assert adapted["baseline_start_frame"] == 10
    assert adapted["baseline_duration_frames"] == 20
    assert adapted["current_frame"] == 63
    np.testing.assert_array_equal(adapted["trigger_frames"], [2, 3, 99])
    assert protocol["frame_count"] == 1000
    assert any("帧率按 Bin 换算" in note for note in notes)
    assert any("基线持续帧数已换算" in note for note in notes)


def test_remap_protocol_for_time_bin_keeps_seconds_and_falls_back_when_the_window_is_short():
    protocol = {
        "frame_count": 20,
        "fs": 15.0,
        "invalid_start_frames": 0,
        "invalid_end_frames": 0,
        "baseline_start_frame": 18,
        "baseline_duration_frames": 2,
        "current_frame": 0,
        "trigger_frames": np.array([], dtype=int),
    }

    adapted, _ = core.remap_protocol_for_time_bin(protocol, 4)

    assert adapted["frame_count"] == 5
    assert adapted["baseline_start_frame"] == 4
    assert adapted["baseline_duration_frames"] == 1
    np.testing.assert_array_equal(adapted["trigger_frames"], [])


def test_remap_protocol_for_time_bin_is_identity_for_one_frame_bins():
    protocol = {
        "frame_count": 12,
        "fs": 8.0,
        "invalid_start_frames": 1,
        "invalid_end_frames": 2,
        "baseline_start_frame": 3,
        "baseline_duration_frames": 4,
        "current_frame": 5,
        "trigger_frames": np.array([7], dtype=int),
    }

    adapted, notes = core.remap_protocol_for_time_bin(protocol, 1)

    assert notes == []
    for key, value in protocol.items():
        if isinstance(value, np.ndarray):
            np.testing.assert_array_equal(adapted[key], value)
        else:
            assert adapted[key] == value


def make_dispatch_app():
    from unittest import mock

    from NewLight_Analysis import NewLightApp

    app = NewLightApp.__new__(NewLightApp)
    app.require_movie = mock.Mock(return_value=True)
    app.acceleration = mock.Mock(return_value="cpu")
    app.apply_movie_operation = mock.Mock(return_value="task")
    return app


PROTOCOL_SAMPLE = {
    "frame_count": 100,
    "fs": 20.0,
    "invalid_start_frames": 5,
    "invalid_end_frames": 3,
    "baseline_start_frame": 10,
    "baseline_duration_frames": 40,
    "current_frame": 77,
    "trigger_frames": np.array([19, 20], dtype=int),
}


def test_bin_mean_action_passes_a_protocol_adapter_that_shortens_the_frame_axis():
    app = make_dispatch_app()

    task = app.run_preprocess_action("temporal_bin_mean", {"bin_frames": "4"})

    assert task == "task"
    call = app.apply_movie_operation.call_args
    movie = np.ones((10, 3, 4), dtype=np.float32)
    assert call.args[1](movie).shape == (3, 3, 4)
    adapted, notes = call.kwargs["protocol_adapter"](dict(PROTOCOL_SAMPLE))
    assert adapted["frame_count"] == 25
    assert adapted["fs"] == pytest.approx(5.0)
    assert adapted["invalid_start_frames"] == 2
    assert adapted["current_frame"] == 19
    assert any("帧率按 Bin 换算" in note for note in notes)


def test_bin_mean_action_clamps_a_one_frame_bin_to_two():
    app = make_dispatch_app()

    app.run_preprocess_action("temporal_bin_mean", {"bin_frames": "1"})

    movie = np.ones((9, 2, 2), dtype=np.float32)
    assert app.apply_movie_operation.call_args.args[1](movie).shape == (5, 2, 2)


def test_moving_average_action_keeps_the_frame_axis_and_needs_no_adapter():
    app = make_dispatch_app()

    task = app.run_preprocess_action("frame_moving_average", {"window": "5"})

    assert task == "task"
    call = app.apply_movie_operation.call_args
    assert "protocol_adapter" not in call.kwargs
    movie = np.ones((10, 3, 4), dtype=np.float32)
    smoothed = call.args[1](movie)
    assert smoothed.shape == movie.shape
    np.testing.assert_allclose(smoothed, movie, rtol=0, atol=1e-5)


class FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


def make_operation_app(movie):
    from unittest import mock

    from NewLight_Analysis import NewLightApp

    app = NewLightApp.__new__(NewLightApp)
    app.require_movie = mock.Mock(return_value=True)
    app.apply_protocol = mock.Mock()
    app.acceleration = mock.Mock(return_value="cpu")
    app.projection_mode = FakeVar("mean")
    app.current_frame = FakeVar(43)
    app.fs_var = FakeVar("10")
    app.invalid_start_frames_var = FakeVar("5")
    app.invalid_end_frames_var = FakeVar("3")
    app.baseline_start_var = FakeVar("10")
    app.baseline_duration_var = FakeVar("20")
    app.channel_movies = mock.Mock(return_value=())
    app.push_history = mock.Mock()
    app.mark_movie_changed = mock.Mock()
    app.clear_deepcad_cache = mock.Mock()
    app.update_frame_controls = mock.Mock()
    app.update_channel_color_buttons = mock.Mock()
    app.redraw = mock.Mock()
    app.log = mock.Mock()
    captured = {}

    def enqueue_task(label, worker, finish, **kwargs):
        captured["worker"] = worker
        captured["finish"] = finish
        captured["kwargs"] = kwargs
        return "task"

    app.enqueue_task = mock.Mock(side_effect=enqueue_task)
    app.state = type(
        "State",
        (),
        {
            "movie": movie,
            "fs": 10.0,
            "invalid_start_frames": 5,
            "invalid_end_frames": 3,
            "baseline_start_frame": 10,
            "baseline_duration_frames": 20,
            "trigger_frames": np.array([44, 45], dtype=int),
            "converted_channel_movies": (),
            "baseline_image": None,
            "dff_movie": None,
            "traces": None,
            "display_image": None,
        },
    )()
    return app, captured


def test_apply_movie_operation_baselines_the_binned_movie_with_the_remapped_window():
    movie = (np.arange(50, dtype=np.float32) % 7).reshape(50, 1, 1) + 1.0
    app, captured = make_operation_app(movie)

    task = app.apply_movie_operation(
        "时间 Bin 均值",
        lambda stack: core.temporal_bin_mean_movie(stack, 2),
        protocol_adapter=lambda protocol: core.remap_protocol_for_time_bin(protocol, 2),
    )

    assert task == "task"
    result = captured["worker"](no_cancel_event())
    binned = core.temporal_bin_mean_movie(movie, 2)
    assert result["movie"].shape == (25, 1, 1)
    # Bin coordinates: baseline start 10 -> 5, duration 20 -> 10 bins.
    np.testing.assert_allclose(result["baseline"], binned[5:15].mean(axis=0), rtol=1e-6, atol=1e-6)
    # The mean projection follows the same remapped baseline window.
    np.testing.assert_allclose(result["projection"], binned[5:15].mean(axis=0), rtol=1e-6, atol=1e-6)


def no_cancel_event():
    class _Event:
        def is_set(self):
            return False

    return _Event()


def test_saved_workflow_round_trips_the_new_time_mean_steps(tmp_path):
    import workflow_core

    steps = [
        {"function": "temporal_bin_mean", "name": "时间 Bin 均值", "parameters": {"bin_frames": 4}},
        {"function": "frame_moving_average", "name": "时间滑动平均", "parameters": {"window": 5}},
    ]
    path = tmp_path / "time_mean_workflow.json"

    workflow_core.save_workflow(path, steps)
    loaded = workflow_core.load_workflow(path)

    assert [step["function"] for step in loaded["steps"]] == ["temporal_bin_mean", "frame_moving_average"]
    assert loaded["steps"][0]["name"] == "时间 Bin 均值"
    assert loaded["steps"][1]["parameters"] == {"window": 5}


def test_apply_movie_operation_writes_the_remapped_protocol_back_to_the_panel():
    movie = (np.arange(50, dtype=np.float32) % 7).reshape(50, 1, 1) + 1.0
    app, captured = make_operation_app(movie)

    app.apply_movie_operation(
        "时间 Bin 均值",
        lambda stack: core.temporal_bin_mean_movie(stack, 2),
        protocol_adapter=lambda protocol: core.remap_protocol_for_time_bin(protocol, 2),
    )
    result = captured["worker"](no_cancel_event())
    captured["finish"](result)

    assert app.state.movie.shape == (25, 1, 1)
    assert app.state.fs == 5.0
    assert app.fs_var.get() == "5"
    assert app.state.invalid_start_frames == 3
    assert app.invalid_start_frames_var.get() == "3"
    assert app.state.invalid_end_frames == 2
    assert app.invalid_end_frames_var.get() == "2"
    assert app.state.baseline_start_frame == 5
    assert app.baseline_start_var.get() == "5"
    assert app.state.baseline_duration_frames == 10
    assert app.baseline_duration_var.get() == "10"
    np.testing.assert_array_equal(app.state.trigger_frames, [22])
    assert app.current_frame.get() == 21
    assert any("帧率按 Bin 换算" in call.args[0] for call in app.log.call_args_list)

