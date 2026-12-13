"""One explicitly selected Android USB transport, one temporary Hyprland output."""
import fcntl
import logging
import json
import os
from pathlib import Path
import re
import tempfile
import shutil
import signal
import subprocess as sp
import sys
import time
import socket
from contextlib import ExitStack

ADB = shutil.which("adb") or str(Path.home() / "Android/Sdk/platform-tools/adb")
OUTPUT = "TABLET-USB"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
STOP = RUNTIME / "tablet-usb.stop"


def run(*args, check=True, timeout=5):
    return sp.run(args, capture_output=True, text=True, timeout=timeout, check=check).stdout.strip()


def notify(message):
    run("omarchy-notification-send", "Tablet USB", message, check=False)


def menu(title, choices):
    return run("omarchy-menu-select", title, *choices, timeout=None, check=False)


def devices(listing, wired_serial=None):
    options = {}
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) < 3 or fields[1] != "device":
            continue
        tags = dict(item.split(":", 1) for item in fields[2:] if ":" in item)
        tid = tags.get("transport_id", "")
        if not tags.get("usb") and fields[0] != wired_serial:
            continue
        if not re.fullmatch(r"[0-9]+", tid):
            continue
        model = re.sub(r"[^a-zA-Z0-9 .+-]", " ", tags.get("model", "Android"))[:50]
        options[f"Usar {model} como segunda tela (USB {tid})"] = tid
    return options


def mode(size):
    matches = re.findall(r"(\d{3,5})x(\d{3,5})", size)
    if not matches:
        return "1600x1000"
    w, h = sorted(map(int, matches[-1]), reverse=True)
    if h < 480 or w > 3*h:
        return "1600x1000"
    width = min(w, 1600)
    return f"{width}x{2*round(width*h/w/2)}"


def monitors():
    return {item["name"] for item in json.loads(run("hyprctl", "-j", "monitors", "all"))}


def ensure_wayvnc():
    if shutil.which("wayvnc"):
        return True
    install = "Instalar WayVNC no computador e conectar"
    if menu("Tablet USB · AVNC", [install, "Cancelar"]) != install:
        return False
    cmd = ["/usr/bin/pacman", "-S", "--needed", "--noconfirm", "extra/wayvnc"]
    run("omarchy-shell", "-q", "omarchy.polkit", "expect", " ".join(cmd),
        "Instalar o WayVNC no computador para a segunda tela USB", check=False)
    result = sp.run(["pkexec", *cmd], capture_output=True, text=True)
    if result.returncode or not shutil.which("wayvnc"):
        logging.error("pacman: %s", result.stderr[-1000:])
        raise RuntimeError("WayVNC não instalado. Confira a autorização e a conexão do computador.")
    return True


def close_server(server):
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(3)
        except sp.TimeoutExpired:
            server.kill()
            server.wait()


def start_server(cleanup, folder, listener):
    control = folder / "ctl"
    config = folder / "config"
    config.write_text("# Local USB display only\n")
    log = cleanup.enter_context((RUNTIME / "tablet-usb-wayvnc.log").open("w"))
    fd = listener.fileno()
    server = sp.Popen(["wayvnc", "-C", str(config), "-S", str(control),
                       "-o", OUTPUT, "-f", "60", "-d", "-r", "-R", "-e",
                       f"fd:{fd}"], pass_fds=(fd,), stdout=log, stderr=sp.STDOUT,
                      stdin=sp.DEVNULL)
    cleanup.callback(close_server, server)
    for _ in range(60):
        if server.poll() is not None:
            break
        if control.is_socket():
            return server, control
        time.sleep(.1)
    raise RuntimeError("O WayVNC não iniciou. Consulte tablet-usb-wayvnc.log em $XDG_RUNTIME_DIR.")


def open_avnc(adb, port):
    result = run(*adb, "shell", "am", "start", "-W", "-a", "android.intent.action.VIEW",
                 "-d", f"vnc://127.0.0.1:{port}", "-p", "com.gaurav.avnc",
                 timeout=15, check=False)
    if "Error:" in result or "Exception" in result or "Starting:" not in result:
        raise RuntimeError("O Android não conseguiu abrir o AVNC. Desbloqueie o tablet e tente novamente.")


def watch(adb, server, control):
    deadline = time.monotonic() + 60
    connected = False
    while not STOP.exists():
        if server.poll() is not None:
            if server.returncode or not connected:
                raise RuntimeError("O WayVNC encerrou a conexão antes de concluir a sessão.")
            return
        if run(*adb, "get-state", check=False, timeout=3) != "device":
            return
        if OUTPUT not in monitors():
            return
        if not connected:
            clients = run("wayvncctl", "-S", str(control), "-j", "client-list", check=False)
            entries = json.loads(clients) if clients else []
            if isinstance(entries, dict):
                entries = entries.get("data", [])
            if entries:
                connected = True
                logging.info("AVNC connected")
                notify("AVNC conectado por USB. Clique no ícone do tablet para desconectar.")
            elif time.monotonic() >= deadline:
                raise RuntimeError("O AVNC não conectou em 60 segundos. A tela foi removida.")
        for _ in range(10):
            if STOP.exists() or server.poll() is not None:
                break
            time.sleep(.1)


def session(tid):
    adb = (ADB, "-t", tid)
    if not ensure_wayvnc():
        return
    if run(*adb, "get-state", check=False) != "device":
        raise RuntimeError("Reconecte o tablet por USB e selecione o aparelho novamente.")
    resolution = mode(run(*adb, "shell", "wm", "size", check=False))
    if OUTPUT in monitors():
        raise RuntimeError("Já existe uma saída TABLET-USB. Confira os monitores do Hyprland.")
    with ExitStack() as cleanup:
        folder = Path(cleanup.enter_context(tempfile.TemporaryDirectory(dir=RUNTIME)))
        listener = cleanup.enter_context(socket.socket())
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        endpoint = f"tcp:{port}"
        run(*adb, "reverse", "--no-rebind", endpoint, endpoint)
        cleanup.callback(run, *adb, "reverse", "--remove", endpoint, check=False)
        run("hyprctl", "output", "create", "headless", OUTPUT)
        cleanup.callback(run, "hyprctl", "output", "remove", OUTPUT, check=False)
        run("hyprctl", "eval", 'hl.monitor({output="TABLET-USB",mode="'
            + resolution + '@60",position="auto",scale=1})', check=False)
        for _ in range(20):
            time.sleep(.15)
            if OUTPUT in monitors():
                break
        else:
            raise RuntimeError("Não foi possível criar o monitor virtual.")
        server, control = start_server(cleanup, folder, listener)
        listener.close()
        open_avnc(adb, port)
        watch(adb, server, control)


def main():
    with (RUNTIME / "tablet-usb.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            action = "Desconectar segunda tela"
            if menu("Tablet USB", [action, "Cancelar"]) == action:
                STOP.touch()
            return
        STOP.unlink(missing_ok=True)
        listing = run(ADB, "devices", "-l")
        choices = devices(listing)
        # Some ADB USB backends omit the physical port in the long listing.
        if not choices:
            serial = run(ADB, "-d", "get-serialno", check=False)
            if serial and serial != "unknown":
                choices = devices(listing, serial)
        if not choices:
            return notify("Conecte o tablet por USB, desbloqueie e autorize a depuração USB.")
        selected = menu("Tablet USB", [*choices, "Cancelar"])
        if selected in choices and not STOP.exists():
            logging.basicConfig(filename=RUNTIME / "tablet-usb.log", level=logging.INFO,
                                filemode="w", format="%(asctime)s %(message)s")
            session(choices[selected])


if __name__ == "__main__":
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        main()
    except RuntimeError as error:
        logging.error("%s",error)
        notify(str(error))
    except (OSError, sp.SubprocessError, ValueError) as error:
        logging.error("Failure: %s %s",type(error).__name__, getattr(error, "stderr", ""))
        notify("Falha na conexão. Confira o ADB, o Hyprland e o WayVNC.")
        print(type(error).__name__, file=sys.stderr)
        sys.exit(1)
