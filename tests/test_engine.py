"""Unit tests for bin/stayin-alive's pure parts. They never touch Hyprland or your config:
every path points into a temporary directory and hyprctl is replaced.

    python3 -m unittest discover -s tests
"""
import contextlib
import importlib.machinery
import io
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_engine(tmp):
    os.environ["XDG_CONFIG_HOME"] = os.path.join(tmp, "config")
    os.environ["XDG_RUNTIME_DIR"] = os.path.join(tmp, "run")
    os.environ["XDG_DATA_HOME"] = os.path.join(tmp, "data")
    os.environ["XDG_DATA_DIRS"] = os.path.join(tmp, "sysdata")
    loader = importlib.machinery.SourceFileLoader("stayin_alive", str(ROOT / "bin" / "stayin-alive"))
    spec = importlib.util.spec_from_loader("stayin_alive", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sa = load_engine(self.tmp.name)
        self.dispatched = []
        self.sa.dispatch = self.dispatched.append
        self.clients = []
        self.sa.clients = lambda: list(self.clients)

    def tearDown(self):
        self.tmp.cleanup()

    def desktop(self, name, body):
        d = Path(self.tmp.name, "data", "applications")
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.desktop").write_text("[Desktop Entry]\n" + body)

    def test_webapp_from_class(self):
        self.desktop("Slack", "Name=Slack\nExec=omarchy-launch-webapp https://app.slack.com/client\n")
        name, cmd = self.sa.describe_window({"class": "chrome-app.slack.com__client-Default"})
        self.assertEqual(name, "Slack")
        self.assertEqual(cmd, "omarchy-launch-webapp https://app.slack.com/client --profile-directory=Default")

    def test_webapp_other_profile(self):
        name, cmd = self.sa.describe_window({"class": "chrome-web.whatsapp.com__-WABusiness"}, entries=[])
        self.assertEqual(name, "Whatsapp (WABusiness)")
        self.assertEqual(cmd, "omarchy-launch-webapp https://web.whatsapp.com/ --profile-directory=WABusiness")

    def test_webapp_path_underscores(self):
        _, cmd = self.sa.describe_window({"class": "chrome-app.zoom.us__wc_home-Default"}, entries=[])
        self.assertIn("https://app.zoom.us/wc/home", cmd)

    def test_native_app_from_desktop_entry(self):
        self.desktop("signal", "Name=Signal\nExec=signal-desktop -- %U\nStartupWMClass=signal\n")
        name, cmd = self.sa.describe_window({"class": "signal", "pid": 1})
        self.assertEqual((name, cmd), ("Signal", "signal-desktop --"))

    def test_native_app_without_desktop_entry_has_no_launch(self):
        name, cmd = self.sa.describe_window({"class": "nothing-here", "pid": os.getpid(),
                                             "title": "(3) Inbox - me@example.com"}, entries=[])
        self.assertEqual((name, cmd), ("Nothing-here", ""))
        name, _ = self.sa.describe_window({"class": "org.gnome.Nautilus", "pid": os.getpid()}, entries=[])
        self.assertEqual(name, "Nautilus")

    def test_keep_never_records_process_arguments(self):
        # A focused app with no desktop entry, whose process was started with a secret argument.
        secret = "--token=hunter2-do-not-save"
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", secret])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.sa.hj = lambda *args: {"class": "secret-app", "pid": child.pid, "title": "Secret /home/me/private.pdf"}
        self.sa.save_apps([{"id": "a", "name": "A", "class": "^a$", "launch": "a"}])
        before = Path(self.sa.CONFIG).read_text()
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(self.sa.cmd_keep(), self.sa.KEEP_UNKNOWN)
        self.assertIn("by hand", said.getvalue())
        after = Path(self.sa.CONFIG).read_text()
        self.assertEqual(before, after)
        self.assertNotIn("hunter2", after)
        self.assertNotIn(sys.executable, after)

    def test_keep_records_desktop_entry_launch(self):
        self.desktop("signal", "Name=Signal\nExec=signal-desktop -- %U\nStartupWMClass=signal\n")
        self.sa.hj = lambda *args: {"class": "signal", "pid": os.getpid(), "title": "Signal"}
        self.assertEqual(self.sa.cmd_keep(), 0)
        self.assertEqual(self.sa.load_apps(), [
            {"id": "signal", "name": "Signal", "class": "^signal$", "launch": "signal-desktop --"}])

    def test_ids_are_unique_and_safe(self):
        apps = [{"id": "slack"}, {"id": "slack-2"}]
        self.assertEqual(self.sa.make_id("Slack", apps), "slack-3")
        self.assertEqual(self.sa.make_id("<b>WhatsApp</b> Business!", []), "b-whatsapp-b-business")
        self.assertEqual(self.sa.make_id("", []), "app")

    def test_load_apps_drops_bad_entries(self):
        Path(self.sa.CONFIG).parent.mkdir(parents=True)
        Path(self.sa.CONFIG).write_text(json.dumps({"apps": [
            {"id": "ok", "class": "^a$", "launch": "a"},
            {"id": "Bad Id", "class": "^b$", "launch": "b"},
            {"id": "badre", "class": "(", "launch": "c"},
            {"id": "noclass", "launch": "d"},
            "junk",
        ]}))
        self.assertEqual([a["id"] for a in self.sa.load_apps()], ["ok"])

    def test_load_apps_survives_garbage(self):
        Path(self.sa.CONFIG).parent.mkdir(parents=True)
        Path(self.sa.CONFIG).write_text("{not json")
        self.assertEqual(self.sa.load_apps(), [])
        Path(self.sa.CONFIG).write_text('{"apps": {"x": 1}}')
        self.assertEqual(self.sa.load_apps(), [])

    def test_old_config_is_moved_once(self):
        old = Path(self.sa.LEGACY_CONFIG)
        old.parent.mkdir(parents=True)
        old.write_text(json.dumps({"apps": [{"id": "ok", "class": "^a$", "launch": "a"}]}))
        self.assertEqual([a["id"] for a in self.sa.load_apps()], ["ok"])
        self.assertFalse(old.exists())
        self.assertTrue(Path(self.sa.CONFIG).exists())
        old.write_text('{"apps": []}')  # a stray old file never overwrites the current list
        self.assertEqual([a["id"] for a in self.sa.load_apps()], ["ok"])

    def test_list_is_owner_only_from_creation(self):
        old_umask = os.umask(0o022)
        self.addCleanup(os.umask, old_umask)
        created = []
        real_mkstemp = self.sa.tempfile.mkstemp

        def watching_mkstemp(*args, **kwargs):
            fd, path = real_mkstemp(*args, **kwargs)
            created.append(os.stat(path).st_mode & 0o777)  # the mode it has before any data is written
            return fd, path
        self.sa.tempfile.mkstemp = watching_mkstemp
        self.addCleanup(setattr, self.sa.tempfile, "mkstemp", real_mkstemp)

        self.sa.save_apps([{"id": "a", "class": "^a$", "launch": "a"}])
        directory = os.path.dirname(self.sa.CONFIG)
        self.assertEqual(created, [0o600])
        self.assertEqual(os.stat(self.sa.CONFIG).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(directory).st_mode & 0o777, 0o700)  # created by us: owner-only
        self.assertEqual(os.listdir(directory), ["stayin-alive.json"])  # no temporary file left

    def test_existing_list_is_tightened_and_directory_never_loosened(self):
        directory = Path(self.sa.CONFIG).parent
        directory.mkdir(parents=True)
        os.chmod(directory, 0o750)
        Path(self.sa.CONFIG).write_text('{"apps": []}')
        os.chmod(self.sa.CONFIG, 0o644)
        self.sa.tighten()
        self.assertEqual(os.stat(self.sa.CONFIG).st_mode & 0o777, 0o600)
        os.chmod(self.sa.CONFIG, 0o664)
        self.sa.save_apps([])
        self.assertEqual(os.stat(self.sa.CONFIG).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(directory).st_mode & 0o777, 0o750)

    def test_migrated_list_is_owner_only(self):
        old = Path(self.sa.LEGACY_CONFIG)
        old.parent.mkdir(parents=True)
        old.write_text('{"apps": []}')
        os.chmod(old, 0o644)
        self.sa.load_apps()
        self.assertEqual(os.stat(self.sa.CONFIG).st_mode & 0o777, 0o600)

    def test_failed_save_leaves_list_and_no_temporary_file(self):
        self.sa.save_apps([{"id": "a", "class": "^a$", "launch": "a"}])
        before = Path(self.sa.CONFIG).read_text()
        real_dump = self.sa.json.dump
        self.sa.json.dump = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
        self.addCleanup(setattr, self.sa.json, "dump", real_dump)
        with self.assertRaises(OSError):
            self.sa.save_apps([])
        self.assertEqual(Path(self.sa.CONFIG).read_text(), before)
        self.assertEqual(os.listdir(Path(self.sa.CONFIG).parent), ["stayin-alive.json"])

    def test_launching_flag_expires(self):
        self.sa.set_flag("launching", "x", value="hide")
        self.assertEqual(self.sa.launching("x"), "hide")
        old = time.time() - self.sa.LAUNCH_GRACE - 5
        os.utime(self.sa.flag("launching", "x"), (old, old))
        self.assertEqual(self.sa.launching("x"), "")
        self.assertFalse(os.path.exists(self.sa.flag("launching", "x")))

    def test_state_dir_is_private(self):
        self.sa.state_dir()
        self.assertEqual(os.stat(self.sa.STATE).st_mode & 0o777, 0o700)

    def test_status(self):
        self.sa.save_apps([{"id": "a", "name": "A", "class": "^a$", "launch": "a"},
                           {"id": "b", "name": "B", "class": "^b$", "launch": "b"},
                           {"id": "c", "name": "C", "class": "^c$", "launch": "c"}])
        self.sa.set_flag("quit", "c")
        self.clients = [{"address": "0x1", "class": "a", "workspace": {"name": self.sa.HIDDEN}}]
        self.assertEqual(self.sa.status(), {"apps": [
            {"id": "a", "name": "A", "state": "running", "hidden": True},
            {"id": "b", "name": "B", "state": "starting", "hidden": False},
            {"id": "c", "name": "C", "state": "quit", "hidden": False},
        ]})

    def test_hide_new_windows_only_for_hidden_launches(self):
        apps = [{"id": "a", "class": "^a$", "launch": "a"}, {"id": "b", "class": "^b$", "launch": "b"}]
        self.sa.set_flag("launching", "a", value="hide")
        self.sa.set_flag("launching", "b", value="show")
        cl = [{"address": "0x1", "class": "a", "workspace": {"name": "1"}},
              {"address": "0x2", "class": "b", "workspace": {"name": "1"}}]
        self.sa.hide_new_windows(apps, cl)
        self.assertEqual(len(self.dispatched), 1)
        self.assertIn('"address:0x1"', self.dispatched[0])
        self.assertIn('"special:stayin-alive"', self.dispatched[0])
        self.assertEqual(self.sa.launching("a"), "")
        self.assertEqual(self.sa.launching("b"), "show")

    def test_relaunch_skips_quit_launching_and_running(self):
        launched = []
        self.sa.launch = lambda app: launched.append(app["id"])
        apps = [{"id": i, "class": f"^{i}$", "launch": i} for i in ("run", "quit", "busy", "dead")]
        running = [{"address": "0x1", "class": "run", "workspace": {"name": "1"}}]
        self.sa.set_flag("quit", "quit")
        self.sa.set_flag("launching", "busy", value="hide")
        self.sa.relaunch_dead(apps, running)
        self.assertEqual(launched, [], "waits while another app is still opening")
        self.sa.set_flag("launching", "busy", False)
        running.append({"address": "0x2", "class": "busy", "workspace": {"name": "special:stayin-alive"}})
        self.sa.relaunch_dead(apps, running)
        self.assertEqual(launched, ["dead"])
        self.assertEqual(self.sa.launching("dead"), "hide")

    def test_relaunch_starts_one_app_at_a_time(self):
        # Web apps started together race the browser's single-instance lock (two browsers on one profile).
        launched = []
        self.sa.launch = lambda app: launched.append(app["id"])
        apps = [{"id": i, "class": f"^{i}$", "launch": i} for i in ("slack", "gmail", "calendar")]
        running = []
        for expected in ("slack", "gmail", "calendar"):
            self.sa.relaunch_dead(apps, running)
            self.assertEqual(launched[-1], expected)
            self.sa.relaunch_dead(apps, running)  # its window isn't open yet: nothing more starts
            self.assertEqual(launched.count(expected), 1)
            self.assertEqual(len(launched), len(running) + 1)
            self.sa.set_flag("launching", expected, False)  # what hide_new_windows does when it opens
            running.append({"address": f"0x{len(running)}", "class": expected, "workspace": {"name": "1"}})
        self.sa.relaunch_dead(apps, running)
        self.assertEqual(launched, ["slack", "gmail", "calendar"])

    def test_plugin_enabled_reads_shell_json(self):
        Path(self.sa.SHELL_CONFIG).parent.mkdir(parents=True, exist_ok=True)
        Path(self.sa.SHELL_CONFIG).write_text('{"bar": {"layout": {"tray": [{"id": "ja818.stayin-alive"}]}}}')
        self.assertTrue(self.sa.plugin_enabled())
        Path(self.sa.SHELL_CONFIG).write_text('{"bar": {"layout": {"tray": []}}}')
        self.assertFalse(self.sa.plugin_enabled())

    def close_with_focus_moving(self, kept, enabled=True):
        """Run `close` while focus moves to another window right after the first read."""
        reads = iter([{"address": "0xaaa", "class": "first", "workspace": {"id": 3, "name": "3"}}])
        self.sa.hj = lambda *args: next(reads, {"address": "0xbbb", "class": "second"})
        self.sa.save_apps([{"id": "first", "class": "^first$", "launch": "first"}] if kept else [])
        self.sa.plugin_enabled = lambda: enabled
        self.assertEqual(self.sa.cmd_close(), 0)
        return self.dispatched

    def test_close_closes_the_window_it_read(self):
        sent = self.close_with_focus_moving(kept=False)
        self.assertEqual(sent, ['hl.dsp.window.close({ window = "address:0xaaa" })'])

    def test_close_hides_the_kept_window_it_read(self):
        sent = self.close_with_focus_moving(kept=True)
        self.assertEqual(sent[0], 'hl.dsp.window.move({ workspace = "special:stayin-alive", follow = false, '
                                  'window = "address:0xaaa" })')
        self.assertTrue(all("0xbbb" not in d for d in sent))
        self.assertFalse(any("window.close" in d for d in sent))

    def test_close_with_plugin_off_closes_the_window_it_read(self):
        sent = self.close_with_focus_moving(kept=True, enabled=False)
        self.assertEqual(sent, ['hl.dsp.window.close({ window = "address:0xaaa" })'])

    def test_close_ignores_a_missing_or_odd_address(self):
        for win in ({}, {"address": ""}, {"address": 'x" }) os.exit() --'}, {"address": None}):
            self.sa.hj = lambda *args, w=win: w
            self.assertEqual(self.sa.cmd_close(), 0)
        self.assertEqual(self.dispatched, [])

    def test_lua_strings_are_quoted(self):
        self.sa.hide('0x1" }) os.execute("x')
        self.assertIn(r'"address:0x1\" }) os.execute(\"x"', self.dispatched[0])


if __name__ == "__main__":
    unittest.main()
