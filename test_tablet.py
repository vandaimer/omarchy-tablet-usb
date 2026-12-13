import io
import unittest
from unittest.mock import patch, MagicMock
import tablet as app

LIST = """List of devices attached
a device usb:1-1 model:Galaxy_Tab transport_id:5
b device usb:1-2 model:<img_src=x> transport_id:6
c unauthorized usb:1-3 transport_id:7
emulator-5554 device model:Phone transport_id:8
host:5555 device model:Wireless transport_id:9"""


class Tests(unittest.TestCase):
    def test_only_wired(self):
        choices = app.devices(LIST)
        self.assertEqual(list(choices.values()), ["5", "6"])
        self.assertNotIn("<", str(choices))
        self.assertIn("Galaxy Tab", str(choices))

    def test_adb_usb_without_port(self):
        listing = "abc device model:Tab transport_id:10"
        self.assertFalse(app.devices(listing))
        self.assertEqual(list(app.devices(listing, "abc").values()), ["10"])

    def test_size(self):
        self.assertEqual(app.mode("1200x1920"), "1600x1000")
        self.assertEqual(app.mode(""), "1600x1000")

    def test_cancel(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, "RUNTIME", app.Path(tmp)), \
                patch.object(app, "STOP", app.Path(tmp)/"stop"), \
                patch.object(app, "run", return_value=LIST), \
                patch.object(app, "menu", return_value="Cancelar"), patch.object(app, "session") as session:
            app.main()
            session.assert_not_called()

    def test_no_setup_when_installed(self):
        with patch.object(app.shutil, "which", return_value="/usr/bin/wayvnc"), patch.object(app,"menu") as menu:
            self.assertTrue(app.ensure_wayvnc())
            menu.assert_not_called()

    def test_cancel_install(self):
        with patch.object(app.shutil, "which", return_value=None), patch.object(app,"menu",return_value="Cancelar"), patch.object(app.sp,"run") as run:
            self.assertFalse(app.ensure_wayvnc())
            run.assert_not_called()

    def test_session(self):
        import tempfile
        for fail in (True,False):
            calls=[]
            def run(*args, **kw):
                calls.append(args)
                if "get-state" in args:
                    return "device"
                if "am" in args:
                    return "Error: no activity" if fail else "Starting: Intent"
                return ""
            with tempfile.TemporaryDirectory() as tmp, patch.object(app,"RUNTIME",app.Path(tmp)), \
                 patch.object(app, "run",run), patch.object(app,"monitors",side_effect=[set(),{app.OUTPUT}]), \
                 patch.object(app.socket,"socket") as sock, patch.object(app.time,"sleep"), \
                 patch.object(app,"ensure_wayvnc",return_value=True), patch.object(app.sp,"Popen") as proc, \
                 patch.object(app.Path,"is_socket",return_value=True), patch.object(app,"watch") as watch:
                listener=sock.return_value.__enter__.return_value
                listener.getsockname.return_value=("127.0.0.1",45000)
                listener.fileno.return_value=7
                proc.return_value.poll.return_value=None
                if fail:
                    with self.assertRaises(RuntimeError):
                        app.session("5")
                    watch.assert_not_called()
                else:
                    app.session("5")
                    watch.assert_called_once()
                proc.return_value.terminate.assert_called_once()
                listener.bind.assert_called_once_with(("127.0.0.1",0))
                command=proc.call_args.args[0]
                self.assertIn("fd:7",command)
                self.assertEqual(command[command.index("-o")+1],app.OUTPUT)
                self.assertIn("-d",command)
                self.assertIn((app.ADB,"-t","5","reverse","--no-rebind","tcp:45000","tcp:45000"),calls)
                self.assertIn(("hyprctl","output","remove",app.OUTPUT),calls)
                self.assertEqual(calls[-1],(app.ADB,"-t","5","reverse","--remove","tcp:45000"))
                launch=next(c for c in calls if "am" in c)
                self.assertEqual(launch[-3:],("vnc://127.0.0.1:45000","-p","com.gaurav.avnc"))
                self.assertFalse(any(x in c for c in calls for x in ["push","install","app_process"]))

    def test_unplug(self):
        server=MagicMock()
        server.poll.return_value=None
        with patch.object(app,"run",return_value="offline"), patch.object(app,"STOP") as stop:
            stop.exists.return_value=False
            app.watch(("adb","-t","5"),server,"ctl")

    def test_disconnect_after_connect(self):
        server=MagicMock()
        server.poll.return_value=None
        with patch.object(app,"run",side_effect=["device",'[{"id":"1"}]',"offline"]), \
                patch.object(app,"notify") as notify, patch.object(app,"monitors",return_value={app.OUTPUT}), \
                patch.object(app.time,"sleep"), patch.object(app,"STOP") as stop:
            stop.exists.return_value=False
            app.watch(("adb","-t","5"),server,"ctl")
            notify.assert_called_once()
