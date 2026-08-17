from __future__ import annotations

import unittest

from camera_capture import countdown_seconds_remaining


class CameraCountdownTests(unittest.TestCase):
    def test_countdown_starts_at_five(self) -> None:
        self.assertEqual(
            countdown_seconds_remaining(
                started_at=100.0,
                duration_seconds=5,
                current_time=100.0,
            ),
            5,
        )

    def test_countdown_rounds_up_for_display(self) -> None:
        self.assertEqual(
            countdown_seconds_remaining(
                started_at=100.0,
                duration_seconds=5,
                current_time=102.2,
            ),
            3,
        )

    def test_countdown_never_becomes_negative(self) -> None:
        self.assertEqual(
            countdown_seconds_remaining(
                started_at=100.0,
                duration_seconds=5,
                current_time=110.0,
            ),
            0,
        )


if __name__ == "__main__":
    unittest.main()
