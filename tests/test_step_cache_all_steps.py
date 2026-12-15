"""Every step that replaces the movie must append a numbered cache step.

The design rule is: 输入视频后所有的操作都按序记录 — so not just 时间 bin / 滑动平均
(covered by test_step_cache.py) but also 自动裁剪无效边缘、图像行偏移校正、去除血管/伪影、
CaImAn 运动矫正 and 新增通道. These run through the real task queue, so the harness is a
real Tk app; each test then reads the manifest back from disk and compares the cached
pixels against the array the app is now displaying.
"""

import shutil
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import analysis_core as core
from NewLight_Analysis import NewLightApp
from ui_text_zh import MODEL_NAMES


class CachedStepTests(unittest.TestCase):
    """One Tk root and app for the whole class: a second tk.Tk() interp can fail to load ttk."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"Tk is unavailable: {exc}")
        cls.root.withdraw()
        cls.app = NewLightApp(cls.root)

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.app.root.winfo_exists():
                cls.app.on_close()
        except tk.TclError:
            pass
        try:
            if cls.root.winfo_exists():
                cls.root.destroy()
        except tk.TclError:
            pass

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="newlight_steps_"))
        self.app.step_cache_root = lambda: self.tmp
        self.app.step_cache = None
        self.app.step_cache_dir = None
        self.app.step_cache_current = None
        self.app.step_cache_selected = None
        self.app.step_cache_error = ""
        self.app.state.roi_masks = []
        self.app.state.roi_names = []
        self.app.state.roi_metadata = []
        self.app.state.converted_color_avi_path = ""
        self.app.vessel_mask = None
        self.app.deepcad_enabled_var.set(False)
        self.app.deepcad_weight_var.set("0.5")
        self.app.deepcad_denoised_movie = None
        self.app.deepcad_denoised_channels = ()
        self.app.deepcad_cache_movie_id = None
        self.app.deepcad_cache_invalid_start_frames = None
        self.movie = (np.arange(4 * 24 * 32, dtype=np.float32).reshape(4, 24, 32) * 1.37).astype(
            np.float32) + np.float32(0.25)
        self.set_movie(self.movie)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def pump_tasks(self, timeout=15.0):
        """Pump Tk until the task queue is idle *and* the UI log queue has been drained."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.root.update()
            controller = self.app.task_controller
            if (controller.current_task is None and not controller.pending_tasks
                    and self.app.ui_callback_queue.empty()):
                self.root.update()
                return
            time.sleep(0.01)
        self.fail("task queue did not become idle")

    def set_movie(self, movie, source_name="20260924_A09.avi"):
        self.app.state.movie = movie
        self.app.state.converted_channel_movies = ()
        self.app.state.channel_colors = ("gray",)
        self.app.state.source_path = str(self.tmp / source_name)
        self.app.state.baseline_image = movie.mean(axis=0)
        self.app.state.display_image = movie.mean(axis=0)
        self.app.setup_step_cache(
            source_path=self.app.state.source_path, channels=self.app.channel_movies() or (movie,),
            colors=self.app.channel_colors(), fs=float(self.app.state.fs),
        )
        self.pump_tasks()

    def entries(self):
        return self.app.step_cache_entries()

    def cached_channels(self, entry):
        return core.load_step_channels(self.app.step_cache_dir, entry)

    def assert_step_matches_state(self, step_id, label, expected):
        entry = self.entries()[step_id]
        assert int(entry["step"]) == step_id, entry
        assert entry["label"] == label, entry
        assert entry["parent"] == step_id - 1, entry
        np.testing.assert_array_equal(self.cached_channels(entry)[0], expected)
        return entry

    def test_auto_crop_appends_a_numbered_step_with_its_bounds(self):
        self.app.auto_crop_bounds = (4, 3, 30, 22)
        self.app.confirm_auto_crop_edges()
        self.pump_tasks()
        entry = self.assert_step_matches_state(1, "自动裁剪无效边缘", self.app.state.movie)
        self.assertEqual(entry["parameters"]["bounds"], [4, 3, 30, 22])
        self.assertEqual(self.app.state.movie.shape, (4, 19, 26))
        self.assertEqual(self.app.step_cache_current, 1)

    def test_image_shift_appends_a_numbered_step_with_the_measured_shift(self):
        with mock.patch.object(core, "estimate_interlacing_shift_from_movie", lambda *a, **k: 2):
            self.app.run_image_shift_from_values({"range": 4, "row_parity": "odd"})
            self.pump_tasks()
        entry = self.assert_step_matches_state(1, "图像行偏移校正", self.app.state.movie)
        self.assertEqual(entry["parameters"]["shift_px"], 2)
        self.assertEqual(entry["parameters"]["row_parity"], "odd")

    def test_a_zero_shift_does_not_claim_a_cache_step(self):
        with mock.patch.object(core, "estimate_interlacing_shift_from_movie", lambda *a, **k: 0):
            self.app.run_image_shift_from_values({"range": 4, "row_parity": "odd"})
            self.pump_tasks()
        self.assertEqual([int(e["step"]) for e in self.entries()], [0])
        self.assertEqual(list(self.app.step_cache_dir.glob("step_001_*")), [])

    def test_remove_vessels_appends_a_numbered_step(self):
        mask = np.zeros(self.movie.shape[1:], dtype=bool)
        mask[:6, :6] = True
        with mock.patch.object(core, "detect_vessels", lambda *a, **k: (mask, mask.astype(np.float32))):
            self.app.run_remove_vessels_from_values("去除血管/伪影", 90.0)
            self.pump_tasks()
        entry = self.assert_step_matches_state(1, "去除血管/伪影", self.app.state.movie)
        self.assertEqual(entry["parameters"]["threshold"], 90.0)
        self.assertEqual(entry["kind"], "处理")

    def test_caiman_motion_appends_a_numbered_step(self):
        corrected = self.movie * np.float32(0.5) + np.float32(3.25)
        preview = self.tmp / "caiman_preview.avi"
        preview.write_bytes(b"stub")
        with mock.patch.object(core, "run_caiman_motion",
                               lambda *a, **k: (corrected, "caiman log line", str(preview))):
            self.app.run_caiman_motion_from_values({"mode": "rigid", "max_shift": 6})
            self.pump_tasks()
        entry = self.assert_step_matches_state(1, MODEL_NAMES["caiman"], self.app.state.movie)
        self.assertEqual(entry["parameters"]["mode"], "rigid")
        self.assertEqual(entry["parameters"]["max_shift"], 6)

    def test_appending_a_channel_appends_a_step_holding_both_channels(self):
        green = self.movie
        red = (self.movie * np.float32(0.75) + np.float32(3.0)).astype(np.float32)
        self.app.append_channel_movies((red,), float(self.app.state.fs), "red.avi")
        self.pump_tasks()
        entry = self.entries()[1]
        self.assertEqual(int(entry["step"]), 1)
        self.assertEqual(entry["channel_count"], 2)
        self.assertEqual(len(entry["files"]), 2)
        self.assertEqual(entry["parameters"]["channel_count"], 2)
        channels_back = self.cached_channels(entry)
        np.testing.assert_array_equal(channels_back[0], green)
        np.testing.assert_array_equal(channels_back[1], red)

    def test_a_baked_denoise_is_recorded_on_the_shift_step(self):
        denoised = self.movie * np.float32(0.5) + np.float32(12.25)
        self.app.deepcad_enabled_var.set(True)
        self.app.deepcad_weight_var.set("0.7")
        self.app.deepcad_denoised_movie = denoised
        self.app.deepcad_denoised_channels = ()
        self.app.deepcad_cache_movie_id = id(self.app.state.movie)
        self.app.deepcad_cache_invalid_start_frames = self.app.state.invalid_start_frames
        self.assertTrue(self.app.deepcad_blend_is_active())
        with mock.patch.object(core, "estimate_interlacing_shift_from_movie", lambda *a, **k: 1):
            self.app.run_image_shift_from_values({"range": 4, "row_parity": "even"})
            self.pump_tasks()
        entry = self.entries()[1]
        self.assertEqual(entry["deepcad_weight"], 0.7)
        blended = core.blend_movies(self.movie, denoised, 0.7)
        expected = core.apply_interlacing_shift_movie(blended, 1, row_parity="even")
        self.assertTrue(np.array_equal(self.cached_channels(entry)[0], expected))
        self.assertTrue(np.array_equal(self.app.state.movie, expected))

    def test_a_baked_denoise_survives_the_auto_crop_step(self):
        denoised = self.movie * np.float32(0.5) + np.float32(12.25)
        self.app.deepcad_enabled_var.set(True)
        self.app.deepcad_weight_var.set("0.7")
        self.app.deepcad_denoised_movie = denoised
        self.app.deepcad_denoised_channels = ()
        self.app.deepcad_cache_movie_id = id(self.app.state.movie)
        self.app.deepcad_cache_invalid_start_frames = self.app.state.invalid_start_frames
        self.assertTrue(self.app.deepcad_blend_is_active())
        bounds = (4, 3, 30, 22)
        self.app.auto_crop_bounds = bounds
        self.app.confirm_auto_crop_edges()
        self.pump_tasks()
        entry = self.entries()[1]
        self.assertEqual(entry["deepcad_weight"], 0.7)
        self.assertEqual(entry["parameters"]["bounds"], list(bounds))
        blended = core.blend_movies(self.movie, denoised, 0.7)
        expected = core.crop_movie_bounds(blended, bounds)
        self.assertTrue(np.array_equal(self.cached_channels(entry)[0], expected))
        self.assertTrue(np.array_equal(self.app.state.movie, expected))
        self.assertFalse(np.array_equal(self.app.state.movie,
                                        core.crop_movie_bounds(self.movie, bounds)))

    def test_a_stale_result_claims_no_step_and_leaves_no_files(self):
        other = self.movie + np.float32(1.0)
        with mock.patch.object(self.app, "log") as logged:
            meta = self.app.prepare_cache_step("时间 Bin 均值", (other,), source_id=id(self.movie) + 999)
            self.pump_tasks()
        self.assertEqual(meta, {})
        self.assertEqual([int(e["step"]) for e in self.entries()], [0])
        self.assertEqual(list(self.app.step_cache_dir.glob("step_001_*")), [])
        messages = [str(call.args[0]) for call in logged.call_args_list if call.args]
        self.assertTrue(any("不写入缓存" in message for message in messages), messages)

    def test_discarding_an_abandoned_step_removes_only_its_files(self):
        written = self.app.prepare_cache_step("自动裁剪无效边缘", (self.movie * np.float32(2.0),))
        self.assertTrue((self.app.step_cache_dir / written["cache_files"][0]).exists())
        self.app.discard_cache_step(written)
        self.assertFalse((self.app.step_cache_dir / written["cache_files"][0]).exists())
        self.assertEqual([int(e["step"]) for e in self.entries()], [0])

    def test_the_numbering_chain_survives_several_different_operations(self):
        self.app.auto_crop_bounds = (2, 1, 30, 22)
        self.app.confirm_auto_crop_edges()
        self.pump_tasks()
        self.app.apply_movie_operation("时间 Bin 均值", lambda m: core.temporal_bin_mean_movie(m, 2))
        self.pump_tasks()
        mask = np.zeros(self.app.state.movie.shape[1:], dtype=bool)
        mask[:4, :4] = True
        with mock.patch.object(core, "detect_vessels", lambda *a, **k: (mask, mask.astype(np.float32))):
            self.app.run_remove_vessels_from_values("去除血管/伪影", 80.0)
            self.pump_tasks()
        entries = self.entries()
        self.assertEqual([int(e["step"]) for e in entries], [0, 1, 2, 3])
        self.assertEqual([e["parent"] for e in entries], [None, 0, 1, 2])
        self.assertEqual([e["label"] for e in entries[1:]],
                         ["自动裁剪无效边缘", "时间 Bin 均值", "去除血管/伪影"])
        for entry in entries:
            self.assertTrue((self.app.step_cache_dir / entry["files"][0]).exists(), entry["files"])
        np.testing.assert_array_equal(self.cached_channels(entries[-1])[0], self.app.state.movie)
        manifest = core.read_step_cache(self.app.step_cache_dir)
        self.assertEqual([int(e["step"]) for e in core.step_cache_entries(manifest)], [0, 1, 2, 3])


if __name__ == "__main__":
    unittest.main()
