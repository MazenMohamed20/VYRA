"""Start the real application, offscreen, against a video and check it lives.

    QT_QPA_PLATFORM=offscreen python tools/smoke_ui.py [video] [out.png]

This is the wiring test: Qt application, engine thread, frame reports, the
window updating, the tray-less close path, and a clean shutdown.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from vyra.app import VYRAApp, sanitise_qt_environment  # noqa: E402
from vyra.config import Config  # noqa: E402


def main() -> int:
    video = sys.argv[1] if len(sys.argv) > 1 else "/downloads/vyra-media/pointing.mp4"
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "/downloads/ui-smoke.png")

    config_dir = Path("/tmp/vyra-smoke")
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "config.json"

    config = Config()
    config.first_run_done = True
    config.tray_enabled = False
    config.show_overlay = True
    config.save(config_path)

    sanitise_qt_environment()
    QApplication(sys.argv[:1])

    app = VYRAApp(config_path=config_path, source_path=video, dry_run=True)

    reports = {"count": 0, "last": None}
    original = app._on_report

    def counting(report):
        reports["count"] += 1
        reports["last"] = report
        original(report)

    app._on_report = counting

    def capture_and_quit():
        window = app.main_window
        if window is not None:
            window.grab().save(str(out))
        app.quit()

    QTimer.singleShot(3000, capture_and_quit)

    code = app.run()

    print(f"exit code        : {code}")
    print(f"frames received  : {reports['count']}")
    last = reports["last"]
    if last is not None:
        print(f"last gesture     : {last.stable.value}")
        print(f"last action      : {last.action.value}")
        print(f"last fps         : {last.fps:.1f}")
        print(f"pointer target   : {last.target}")
        print(f"frames in engine : {getattr(last.stats, 'frames', 0)}")
    print(f"screenshot       : {out}")

    ok = reports["count"] > 20 and last is not None and last.stats.frames > 20
    print("SMOKE OK" if ok else "SMOKE FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
