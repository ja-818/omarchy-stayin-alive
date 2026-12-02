"""Unit tests for bin/stayin-alive's pure parts. They never touch Hyprland or your config:
every path points into a temporary directory and hyprctl is replaced.

    python3 -m unittest discover -s tests
"""
import importlib.machinery
import importlib.util
import json
import os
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

    def test_native_app_from_process(self):
        name, cmd = self.sa.describe_window({"class": "nothing-here", "pid": os.getpid(),
                                             "title": "(3) Inbox - me@example.com"}, entries=[])
        self.assertEqual(name, "Nothing-here")
        self.assertTrue(cmd)
        name, _ = self.sa.describe_window({"class": "org.gnome.Nautilus", "pid": os.getpid()}, entries=[])
        self.assertEqual(name, "Nautilus")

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
        self.sa.set_flag("quit", "quit")
        self.sa.set_flag("launching", "busy", value="hide")
        self.sa.relaunch_dead(apps, [{"address": "0x1", "class": "run", "workspace": {"name": "1"}}])
        self.assertEqual(launched, ["dead"])
        self.assertEqual(self.sa.launching("dead"), "hide")

    def test_plugin_enabled_reads_shell_json(self):
        Path(self.sa.SHELL_CONFIG).parent.mkdir(parents=True, exist_ok=True)
        Path(self.sa.SHELL_CONFIG).write_text('{"bar": {"layout": {"tray": [{"id": "ja818.stayin-alive"}]}}}')
        self.assertTrue(self.sa.plugin_enabled())
        Path(self.sa.SHELL_CONFIG).write_text('{"bar": {"layout": {"tray": []}}}')
        self.assertFalse(self.sa.plugin_enabled())

    def test_lua_strings_are_quoted(self):
        self.sa.hide('0x1" }) os.execute("x')
        self.assertIn(r'"address:0x1\" }) os.execute(\"x"', self.dispatched[0])


if __name__ == "__main__":
    unittest.main()
