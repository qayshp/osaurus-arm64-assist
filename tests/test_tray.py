"""Tray status and menu interactions."""

import ctypes
from itertools import cycle
import os
import struct
import unittest
from unittest import mock

from osaurus_arm64_assist import __version__, tray, tray_icons

MF_BYPOSITION, MF_DISABLED = 0x400, 2


class TrayMenuTests(unittest.TestCase):
    def setUp(self):
        with mock.patch.object(tray.TrayIndicator, "_run"):
            self.indicator = tray.TrayIndicator()
        self.addCleanup(self.indicator.close)
        self.api = self.indicator._api = mock.Mock()
        self.api.CreatePopupMenu.side_effect = cycle((100, 200))

    def test_advanced_selection_queues_one_action_and_reflects_current_state(self):
        self.indicator.update("ready", advanced=True)
        self.api.TrackPopupMenu.return_value = tray.TOGGLE_EXPERIMENTS

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_has_calls([
            mock.call(100, tray.MF_GRAYED, 0, "NPU Hybrid — Ready · no model loaded"),
            mock.call(200, tray.MF_CHECKED, tray.TOGGLE_EXPERIMENTS, "Show experimental models"),
            mock.call(200, 0, tray.TOGGLE_PREVIEW, "Follow main previews"),
            mock.call(100, tray.MF_POPUP, 200, "Advanced"),
        ])
        self.api.DestroyMenu.assert_called_once_with(100)
        self.assertTrue(self.indicator.take_toggle_request())
        self.assertFalse(self.indicator.take_toggle_request())
        self.assertFalse(self.indicator.take_quit_request())

    def test_dismissing_menu_does_not_queue_a_change(self):
        self.api.TrackPopupMenu.return_value = 0
        self.indicator._menu(50, (300, 400))
        self.assertFalse(self.indicator.take_toggle_request())
        self.assertFalse(self.indicator.take_quit_request())

    def test_last_reply_is_a_single_disabled_row_above_advanced(self):
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor & friends",
                              last_reply="Hexagon → CPU · load 19.89 s")
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.assertEqual(self.api.AppendMenuW.call_args_list[:6], [
            mock.call(100, tray.MF_GRAYED, 0, "NPU Hybrid — Loaded · Raptor && friends"),
            mock.call(100, tray.MF_GRAYED, 0, "Last reply — Hexagon → CPU · load 19.89 s"),
            mock.call(100, 0, tray.UNLOAD_MODEL, "Unload model"),
            mock.call(200, 0, tray.TOGGLE_EXPERIMENTS, "Show experimental models"),
            mock.call(200, 0, tray.TOGGLE_PREVIEW, "Follow main previews"),
            mock.call(100, tray.MF_POPUP, 200, "Advanced"),
        ])

    def test_loaded_model_shows_memory_free_ram_and_unload(self):
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor",
                              memory={"available_physical_bytes": 8 * 1024 ** 3,
                                      "available_commit_bytes": 12 * 1024 ** 3},
                              worker={"pid": 7, "working_set_bytes": 4 * 1024 ** 3})
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Model memory — 4.0 GiB")
        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Free RAM — 8.0 GiB")
        self.api.AppendMenuW.assert_any_call(100, 0, tray.UNLOAD_MODEL, "Unload model")

    def test_ready_menu_shows_free_ram_without_unload(self):
        self.indicator.update("ready", advanced=False,
                              memory={"available_physical_bytes": 6 * 1024 ** 3,
                                      "available_commit_bytes": 9 * 1024 ** 3})
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Free RAM — 6.0 GiB")
        labels = [call.args[3] for call in self.api.AppendMenuW.call_args_list if len(call.args) > 3]
        self.assertNotIn("Unload model", labels)

    def test_unload_selection_queues_one_request_and_shows_pending(self):
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor")
        self.api.TrackPopupMenu.return_value = tray.UNLOAD_MODEL

        self.indicator._menu(50, (300, 400))

        self.assertTrue(self.indicator.take_unload_request())
        self.assertFalse(self.indicator.take_unload_request())
        self.api.TrackPopupMenu.return_value = 0
        self.indicator._menu(50, (300, 400))
        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Unloading model…")

    def test_low_memory_row_and_tooltip_follow_the_configured_floor(self):
        self.indicator.update("ready", advanced=False,
                              memory={"available_physical_bytes": 512 * 1024 ** 2,
                                      "available_commit_bytes": 4 * 1024 ** 3},
                              memory_floor_bytes=1024 * 1024 ** 2)
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Low memory — free 512 MiB")
        self.api.LoadIconW.return_value = 321
        self.indicator._publish(50)
        _, data = self.api.Shell_NotifyIconW.call_args.args
        self.assertEqual(data._obj.szTip, "NPU Hybrid — Ready · low memory")

    def test_free_memory_at_the_floor_is_not_a_warning(self):
        self.indicator.update("ready", advanced=False,
                              memory={"available_physical_bytes": 1024 ** 3},
                              memory_floor_bytes=1024 ** 3)
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        labels = [call.args[3] for call in self.api.AppendMenuW.call_args_list
                  if len(call.args) > 3 and isinstance(call.args[3], str)]
        self.assertFalse(any(label.startswith("Low memory") for label in labels))

    def test_low_memory_needs_both_facts(self):
        self.assertFalse(tray.low_memory(None, 1024))
        self.assertFalse(tray.low_memory({"available_physical_bytes": 1}, None))
        self.assertFalse(tray.low_memory({"available_physical_bytes": True}, 1024))
        self.assertTrue(tray.low_memory({"available_physical_bytes": 1}, 1024))

    def test_busy_row_sits_above_free_ram(self):
        self.indicator.update("ready", advanced=False, busy=True,
                              memory={"available_physical_bytes": 6 * 1024 ** 3})
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Busy — a reply is running")

    def test_unload_result_replaces_the_pending_label_with_a_notice(self):
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor")
        self.indicator.finish_unload("busy")
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor")
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Unload skipped — model was busy")
        self.assertFalse(self.indicator._unload_pending)

    def test_retry_or_replaced_worker_clears_the_previous_failure(self):
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor", worker={"pid": 7})
        self.indicator.finish_unload("failed")
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor", worker={"pid": 8})
        self.api.TrackPopupMenu.return_value = 0
        self.indicator._menu(50, (300, 400))
        self.assertNotIn("Unload failed — see the helper log", [c.args[3] for c in self.api.AppendMenuW.call_args_list])

        self.indicator.finish_unload("busy")
        self.api.TrackPopupMenu.return_value = tray.UNLOAD_MODEL
        self.indicator._menu(50, (300, 400))
        self.api.AppendMenuW.reset_mock()
        self.api.TrackPopupMenu.return_value = 0
        self.indicator._menu(50, (300, 400))
        self.assertNotIn("Unload skipped — model was busy", [c.args[3] for c in self.api.AppendMenuW.call_args_list])

    def test_unknown_unload_failure_names_the_log(self):
        self.indicator.update("ready", advanced=False)
        self.indicator.finish_unload("TypeError")
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Unload failed — see the helper log")

    def test_loading_a_model_again_hides_the_old_unload_notice(self):
        self.indicator.update("ready", advanced=False)
        self.indicator.finish_unload("unloaded")
        self.indicator.update("model_loaded", advanced=False, loaded_model="Raptor")
        self.api.TrackPopupMenu.return_value = 0

        self.indicator._menu(50, (300, 400))

        labels = [call.args[3] for call in self.api.AppendMenuW.call_args_list
                  if len(call.args) > 3 and isinstance(call.args[3], str)]
        self.assertNotIn("Model unloaded", labels)

    def test_format_bytes_uses_binary_units(self):
        self.assertEqual(tray.format_bytes(4 * 1024 ** 3), "4.0 GiB")
        self.assertEqual(tray.format_bytes(1536 * 1024 ** 2), "1.5 GiB")
        self.assertEqual(tray.format_bytes(512 * 1024 ** 2), "512 MiB")
        self.assertIsNone(tray.format_bytes(None))

    def test_quit_selection_queues_one_request_for_the_watcher(self):
        self.api.TrackPopupMenu.return_value = tray.QUIT_HELPER
        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, 0, tray.QUIT_HELPER, "Quit Helper")
        self.assertTrue(self.indicator.take_quit_request())
        self.assertFalse(self.indicator.take_quit_request())
        self.assertFalse(self.indicator.take_toggle_request())

    def test_menu_shows_the_installed_version_above_update_controls(self):
        self.indicator.update_release("current", None)
        self.api.TrackPopupMenu.return_value = 0

        with mock.patch.object(tray, "__version__", "9.9.9"):
            self.indicator._menu(50, (300, 400))

        labels = [call.args[3] for call in self.api.AppendMenuW.call_args_list
                  if len(call.args) > 3 and isinstance(call.args[3], str)]
        self.assertIn("Version 9.9.9", labels)
        self.assertLess(labels.index("Version 9.9.9"), labels.index("Check for updates"))

    def test_version_row_is_visible_in_each_update_state(self):
        for state, offered in (("idle", None), ("checking", None), ("current", None),
                               ("available", "0.1.7"), ("downloading", "0.1.7"),
                               ("preview_waiting", "52")):
            with self.subTest(state=state):
                self.indicator.update_release(state, offered)
                self.api.TrackPopupMenu.return_value = 0
                self.api.AppendMenuW.reset_mock()
                with mock.patch.object(tray, "__version__", "9.9.9"):
                    self.indicator._menu(50, (300, 400))
                self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Version 9.9.9")

    def test_installed_build_number_is_independent_of_channel_and_offer(self):
        with mock.patch.object(tray.TrayIndicator, "_run"):
            indicator = tray.TrayIndicator(build_number=51)
        self.addCleanup(indicator.close)
        indicator._api = self.api
        self.api.TrackPopupMenu.return_value = 0
        for preview, state, offer in ((True, "preview_waiting", "52"), (False, "available", "9.9.9")):
            with self.subTest(preview=preview):
                indicator.update_preview(preview)
                indicator.update_release(state, offer)
                self.api.AppendMenuW.reset_mock()
                indicator._menu(50, (300, 400))
                self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, f"Version {__version__} · Build 51")

    def test_update_menu_queues_the_displayed_version(self):
        self.indicator.update_release("available", "0.1.7")
        self.api.TrackPopupMenu.return_value = tray.INSTALL_UPDATE
        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, 0, tray.INSTALL_UPDATE, "Install update 0.1.7")
        self.assertEqual(self.indicator.take_update_request(), ("install", "0.1.7"))
        self.assertIsNone(self.indicator.take_update_request())

    def test_preview_menu_shows_opt_in_and_waits_for_automatic_install(self):
        self.indicator.update_preview(True)
        self.indicator.update_release("preview_waiting", "52")
        self.api.TrackPopupMenu.return_value = tray.TOGGLE_PREVIEW
        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(200, tray.MF_CHECKED, tray.TOGGLE_PREVIEW, "Follow main previews")
        self.assertTrue(self.indicator.take_preview_toggle())
        self.assertFalse(self.indicator.take_preview_toggle())
        self.assertIsNone(self.indicator.take_update_request())

    def test_update_menu_shows_progress_without_queuing_duplicate_install(self):
        self.indicator.update_release("downloading", "0.1.7")
        self.api.TrackPopupMenu.return_value = tray.INSTALL_UPDATE
        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_any_call(100, tray.MF_GRAYED, 0, "Preparing verified update…")
        self.assertIsNone(self.indicator.take_update_request())

    def test_update_available_tooltip_preserves_helper_readiness(self):
        self.indicator.update("ready", advanced=False)
        self.indicator.update_release("available", "0.1.7")
        self.api.LoadIconW.return_value = 321
        self.indicator._publish(50)

        _, data = self.api.Shell_NotifyIconW.call_args.args
        self.assertEqual(data._obj.szTip, "NPU Hybrid — Ready · Update 0.1.7 available")

    def test_publish_uses_the_icon_and_tooltip_for_current_state(self):
        self.indicator._icons = {"egg": 101, "hatchling": 102, "attention": 103}
        self.api.Shell_NotifyIconW.return_value = True

        for status, icon, label in [
            ("waiting", 101, "Waiting for Osaurus"),
            ("starting", 101, "Starting"),
            ("stopping", 101, "Stopping"),
            ("ready", 102, "Ready"),
            ("model_loaded", 102, "Ready — model loaded"),
            ("error", 103, "Needs attention"),
        ]:
            with self.subTest(status=status):
                self.indicator.update(status, advanced=False)
                self.indicator._publish(50)
                _, data = self.api.Shell_NotifyIconW.call_args.args
                self.assertEqual(data._obj.hIcon, icon)
                self.assertEqual(data._obj.szTip, f"NPU Hybrid — {label}")
        self.api.LoadIconW.assert_not_called()

    def test_publish_uses_stock_icon_if_custom_artwork_is_unavailable(self):
        self.api.LoadIconW.return_value = 321
        self.indicator._publish(50)
        self.api.LoadIconW.assert_called_once_with(None, 32512)
        _, data = self.api.Shell_NotifyIconW.call_args.args
        self.assertEqual(data._obj.hIcon, 321)


@unittest.skipUnless(os.name == "nt", "Windows-only Win32 popup menu check")
class TrayWin32MenuTests(unittest.TestCase):
    def setUp(self):
        self.api = tray._WindowsApi()
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.GetMenuItemCount.restype = ctypes.c_int
        self.user32.GetMenuItemCount.argtypes = [tray.HANDLE]
        self.user32.GetMenuStringW.restype = ctypes.c_int
        self.user32.GetMenuStringW.argtypes = [tray.HANDLE, tray.UINT, ctypes.POINTER(ctypes.c_wchar), ctypes.c_int, tray.UINT]
        self.user32.GetMenuState.restype = tray.UINT
        self.user32.GetMenuState.argtypes = [tray.HANDLE, tray.UINT, tray.UINT]

    def _rows(self, menu):
        count = self.user32.GetMenuItemCount(menu)
        self.assertGreater(count, 0)
        rows = []
        for index in range(count):
            text = ctypes.create_unicode_buffer(256)
            self.user32.GetMenuStringW(menu, index, text, len(text), MF_BYPOSITION)
            rows.append((text.value, self.user32.GetMenuState(menu, index, MF_BYPOSITION)))
        return rows

    def test_real_popup_menu_shows_disabled_version_row_above_update_controls(self):
        for build, suffix in ((None, ""), (51, " · Build 51")):
            with self.subTest(build=build):
                self._check_version_row(build, f"Version {__version__}{suffix}")

    def _check_version_row(self, build, expected):
        with mock.patch.object(tray.TrayIndicator, "_run"):
            indicator = tray.TrayIndicator(build_number=build)
        self.addCleanup(indicator.close)
        indicator._api = self.api
        indicator.update("ready", advanced=False)
        indicator.update_release("current", None)
        rows = []

        def inspect_menu(menu, flags, x, y, reserved, hwnd, rect):
            rows.extend(self._rows(menu))
            return 0

        self.api.TrackPopupMenu = inspect_menu
        indicator._menu(None, (300, 400))

        self.assertTrue(rows)
        labels = [text for text, _ in rows]
        self.assertEqual(labels.count(expected), 1)
        index = labels.index(expected)
        self.assertNotEqual(rows[index][1] & (tray.MF_GRAYED | MF_DISABLED), 0)
        check_index = labels.index("Check for updates")
        self.assertLess(index, check_index)
        self.assertEqual(rows[check_index][1] & (tray.MF_GRAYED | MF_DISABLED), 0)


class TrayArtworkTests(unittest.TestCase):
    def test_each_shape_is_sixteen_pixels_square_and_uses_the_palette(self):
        for shape, rows in tray_icons.ARTWORK.items():
            with self.subTest(shape=shape):
                self.assertEqual(len(rows), 16)
                self.assertTrue(all(len(row) == 16 for row in rows))
                self.assertLessEqual(set("".join(rows)), set(tray_icons.PALETTE))

    def test_icon_resource_is_a_32_bit_dib_with_a_mask(self):
        resource = tray_icons.icon_resource("egg")
        header = struct.unpack("<IiiHHIIiiII", resource[:40])
        self.assertEqual(header[0], 40)
        self.assertEqual(header[1:3], (16, 32))
        self.assertEqual(len(resource), 40 + 16 * 16 * 4 + 16 * 4)


if __name__ == "__main__":
    unittest.main()
