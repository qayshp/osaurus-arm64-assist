"""The advanced-menu choice is queued for the supervisor to apply."""

import unittest
from unittest import mock

from osaurus_arm64_assist import tray


class TrayMenuTests(unittest.TestCase):
    def setUp(self):
        with mock.patch.object(tray.TrayIndicator, "_run"):
            self.indicator = tray.TrayIndicator()
        self.addCleanup(self.indicator.close)
        self.api = self.indicator._api = mock.Mock()
        self.api.CreatePopupMenu.side_effect = (100, 200)

    def test_advanced_selection_queues_one_action_and_reflects_current_state(self):
        self.indicator.update("ready", advanced=True)
        self.api.TrackPopupMenu.return_value = tray.TOGGLE_EXPERIMENTS

        self.indicator._menu(50, (300, 400))

        self.api.AppendMenuW.assert_has_calls([
            mock.call(100, tray.MF_GRAYED, 0, "NPU Hybrid — Ready"),
            mock.call(200, tray.MF_CHECKED, tray.TOGGLE_EXPERIMENTS, "Show experimental models"),
            mock.call(100, tray.MF_POPUP, 200, "Advanced"),
        ])
        self.api.DestroyMenu.assert_called_once_with(100)
        self.assertTrue(self.indicator.take_toggle_request())
        self.assertFalse(self.indicator.take_toggle_request())

    def test_dismissing_menu_does_not_queue_a_change(self):
        self.api.TrackPopupMenu.return_value = 0
        self.indicator._menu(50, (300, 400))
        self.assertFalse(self.indicator.take_toggle_request())


if __name__ == "__main__":
    unittest.main()
