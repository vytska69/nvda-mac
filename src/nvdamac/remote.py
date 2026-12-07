"""NVDA Remote Access (NVDA's _remoteClient), so a Mac can control another computer running NVDA, be
controlled from one, or relay for both.

Same protocol as NVDA, so it works with NVDA on Windows and with nvdaremote.com: JSON lines over TLS
(port 6837). After {"type": "protocol_version", "version": 2} and {"type": "join", "channel": key,
"connection_type": "master" | "slave"} the relay passes every message to the others in the channel.

* Controlling ("master", NVDA's leader): NVDA+F11 sends the keyboard to the other computer as Windows
  key codes (Caps Lock / Control+Option as NVDA's Insert key); its speech, tones, braille and
  clipboard come back here.
* Controlled ("slave", follower): what NVDA for Mac says is sent to the controlling computer, and its
  keys are pressed here.
"""
from __future__ import annotations

import json
import logging
import queue
import select
import socket
import ssl
import threading
import time
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

PROTOCOL_VERSION = 2
SERVER_PORT = 6837
LEADER, FOLLOWER = "master", "slave"

# NVDA key names (as NVDA for Mac names keys) <-> Windows virtual key codes, extended flag.
VK = {
    "backspace": (0x08, False), "tab": (0x09, False), "enter": (0x0D, False), "escape": (0x1B, False),
    "space": (0x20, False), "pageUp": (0x21, True), "pageDown": (0x22, True), "end": (0x23, True),
    "home": (0x24, True), "leftArrow": (0x25, True), "upArrow": (0x26, True), "rightArrow": (0x27, True),
    "downArrow": (0x28, True), "insert": (0x2D, True), "delete": (0x2E, True),
    "semicolon": (0xBA, False), "equals": (0xBB, False), "comma": (0xBC, False), "minus": (0xBD, False),
    "period": (0xBE, False), "slash": (0xBF, False), "grave": (0xC0, False), "leftBracket": (0xDB, False),
    "backslash": (0xDC, False), "rightBracket": (0xDD, False), "quote": (0xDE, False),
}
VK.update({chr(c): (ord(chr(c).upper()), False) for c in range(ord("a"), ord("z") + 1)})
VK.update({str(d): (0x30 + d, False) for d in range(10)})
VK.update({f"f{n}": (0x6F + n, False) for n in range(1, 13)})
MODIFIERS = {"shift": (0xA0, False), "control": (0xA2, False), "option": (0xA4, False),
             "command": (0x5B, True), "nvda": (0x2D, True)}       # NVDA's desktop key: Insert
VK_NAMES = {code: name for name, (code, _ext) in VK.items()}
MODIFIER_VKS = {0x10: "shift", 0xA0: "shift", 0xA1: "shift", 0x11: "control", 0xA2: "control",
                0xA3: "control", 0x12: "option", 0xA4: "option", 0xA5: "option", 0x5B: "command",
                0x5C: "command", 0x2D: "nvda", 0x14: "nvda"}      # Insert and Caps Lock: NVDA


def key_events(gesture: str) -> list[dict]:
    """The KEY messages that press and release a gesture ("nvda+shift+t") on the other computer."""
    *mods, key = gesture.split("+")
    if key not in VK:
        return []
    down = [MODIFIERS[m] for m in mods if m in MODIFIERS] + [VK[key]]
    events = [{"vk_code": vk, "extended": ext, "pressed": True} for vk, ext in down]
    events += [{"vk_code": vk, "extended": ext, "pressed": False} for vk, ext in reversed(down)]
    return events


class KeyAssembler:
    """Turns the other computer's key presses (Windows key codes) back into gestures to press here."""

    def __init__(self):
        self.held: set[str] = set()

    def feed(self, vk_code: int, pressed: bool) -> Optional[str]:
        modifier = MODIFIER_VKS.get(vk_code)
        if modifier:
            (self.held.add if pressed else self.held.discard)(modifier)
            return None
        if not pressed:
            return None
        name = VK_NAMES.get(vk_code)
        if name is None:
            return None
        order = ("nvda", "control", "option", "command", "shift")
        return "+".join([m for m in order if m in self.held] + [name])


def speech_text(sequence: Any) -> str:
    """The words of an NVDA speech sequence (strings, and commands as [name, {...}] which are left out)."""
    if isinstance(sequence, str):
        return sequence
    return " ".join(item for item in sequence or [] if isinstance(item, str))


class Connection:
    """One connection to a relay, its messages handled on a thread and passed to on_message."""

    def __init__(self, host: str, port: int, key: str, mode: str,
                 on_message: Callable[[dict], None], use_ssl: bool = True, verify: bool = False):
        self.host, self.port, self.key, self.mode = host, port or SERVER_PORT, key, mode
        self.on_message, self.use_ssl, self.verify = on_message, use_ssl, verify
        self.sock: Optional[socket.socket] = None
        self.outbox: "queue.Queue[Optional[bytes]]" = queue.Queue()
        self.connected = threading.Event()
        self.closing = False
        self.io_lock = threading.Lock()       # an SSL socket must not read and write at the same time
        threading.Thread(target=self._run, daemon=True).start()

    def send(self, type: str, **payload: Any) -> None:
        payload["type"] = type
        self.outbox.put(json.dumps(payload).encode("utf-8") + b"\n")

    def _open(self) -> socket.socket:
        raw = socket.create_connection((self.host, self.port), timeout=15)
        if not self.use_ssl:
            return raw
        ctx = ssl.create_default_context() if self.verify else ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        if not self.verify:
            # As NVDA with a server whose certificate it was told to trust (self-hosted relays).
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return ctx.wrap_socket(raw, server_hostname=self.host)

    def _run(self) -> None:
        delay = 1
        while not self.closing:
            try:
                self.sock = self._open()
                self.sock.settimeout(5)
                self.send("protocol_version", version=PROTOCOL_VERSION)
                if self.key:
                    self.send("join", channel=self.key, connection_type=self.mode)
                else:
                    self.send("generate_key")
                writer = threading.Thread(target=self._write, args=(self.sock,), daemon=True)
                writer.start()
                self.connected.set()
                delay = 1
                self._read(self.sock)
            except OSError as e:
                log.info("remote: %s", e)
            self.connected.clear()
            self.outbox.put(None)
            if self.closing:
                break
            self.on_message({"type": "_disconnected"})
            time.sleep(delay)
            delay = min(delay * 2, 30)

    def _write(self, sock) -> None:
        while True:
            data = self.outbox.get()
            if data is None:
                return
            try:
                with self.io_lock:
                    sock.sendall(data)
            except OSError:
                return

    def _read(self, sock) -> None:
        buffer = b""
        while not self.closing:
            data = _locked_recv(sock, self.io_lock)
            if data is None:
                continue
            if not data:
                return
            buffer += data
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                if line.strip():
                    try:
                        message = json.loads(line)
                    except ValueError:
                        continue
                    if message.get("type") != "ping":
                        self.on_message(message)

    def close(self) -> None:
        self.closing = True
        try:
            if self.sock is not None:
                self.sock.close()
        except OSError:
            pass
        self.outbox.put(None)


def _locked_recv(sock, lock) -> Optional[bytes]:
    """Data from a socket shared with a writer: waits for it without the lock, reads with it.
    None: nothing yet; b"": closed."""
    pending = getattr(sock, "pending", lambda: 0)()
    if not pending:
        ready, _w, _x = select.select([sock], [], [], 0.2)
        if not ready:
            return None
    with lock:
        try:
            return sock.recv(16384)
        except (ssl.SSLWantReadError, socket.timeout, BlockingIOError):
            return None


class Relay:
    """NVDA's "host locally" relay server: passes messages between the clients that joined with the
    key. TLS with a self-signed certificate made with openssl, as NVDA makes one."""

    def __init__(self, key: str, port: int = SERVER_PORT, use_ssl: bool = True, cert_dir=None):
        self.key, self.clients, self.next_id = key, {}, 1
        self.lock = threading.Lock()
        self.server = socket.create_server(("", port), reuse_port=False)
        self.port = self.server.getsockname()[1]
        self.ctx = None
        if use_ssl:
            self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            cert, keyfile = _self_signed(cert_dir)
            self.ctx.load_cert_chain(cert, keyfile)
        self.running = True
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while self.running:
            try:
                sock, _addr = self.server.accept()
            except OSError:
                return
            if self.ctx is not None:
                try:
                    sock = self.ctx.wrap_socket(sock, server_side=True)
                except (ssl.SSLError, OSError):
                    continue
            sock.settimeout(5)
            with self.lock:
                cid = self.next_id
                self.next_id += 1
                self.clients[cid] = {"sock": sock, "joined": False, "type": None, "io": threading.Lock()}
            threading.Thread(target=self._serve, args=(cid,), daemon=True).start()

    def _send(self, cid: int, **msg) -> None:
        client = self.clients.get(cid)
        if client is None:
            return
        try:
            with client["io"]:
                client["sock"].sendall(json.dumps(msg).encode() + b"\n")
        except OSError:
            pass

    def _serve(self, cid: int) -> None:
        sock, io, buffer = self.clients[cid]["sock"], self.clients[cid]["io"], b""
        try:
            while self.running:
                data = _locked_recv(sock, io)
                if data is None:
                    continue
                if not data:
                    break
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    self._handle(cid, msg)
        except OSError:
            pass
        with self.lock:
            gone = self.clients.pop(cid, None)
        if gone and gone["joined"]:
            for other in list(self.clients):
                if self.clients[other]["joined"]:
                    self._send(other, type="client_left", user_id=cid, client={"id": cid, "connection_type": gone["type"]})

    def _handle(self, cid: int, msg: dict) -> None:
        client = self.clients[cid]
        if client["joined"]:
            msg["origin"] = cid
            for other, c in list(self.clients.items()):
                if other != cid and c["joined"]:
                    self._send(other, **msg)
            return
        if msg.get("type") == "join":
            if msg.get("channel") != self.key:
                self._send(cid, type="error", message="incorrect_password")
                return
            client["joined"], client["type"] = True, msg.get("connection_type")
            others = [{"id": o, "connection_type": c["type"]} for o, c in self.clients.items() if o != cid and c["joined"]]
            self._send(cid, type="channel_joined", channel=self.key, user_ids=[o["id"] for o in others], clients=others)
            for o in others:
                self._send(o["id"], type="client_joined", user_id=cid, client={"id": cid, "connection_type": client["type"]})

    def close(self) -> None:
        self.running = False
        self.server.close()
        for c in list(self.clients.values()):
            try:
                c["sock"].close()
            except OSError:
                pass


def _self_signed(cert_dir=None) -> tuple[str, str]:
    import pathlib
    import subprocess
    from . import config
    folder = pathlib.Path(cert_dir) if cert_dir else config.path().parent / "remote"
    folder.mkdir(parents=True, exist_ok=True)
    cert, key = folder / "server.pem", folder / "server.key"
    if not cert.exists():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                        "-subj", "/CN=NVDA for Mac relay", "-keyout", str(key), "-out", str(cert)],
                       check=True, capture_output=True)
    return str(cert), str(key)


class RemoteSession:
    """NVDA Remote in the screen reader: connects, forwards speech or keys by mode."""

    def __init__(self, reader: Any, host: str, port: int, key: str, mode: str, use_ssl: bool = True,
                 main: Callable[[Callable[[], None]], None] = None):
        self.reader, self.mode, self.key = reader, mode, key
        self.main = main or (lambda f: f())
        self.sending_keys = False
        self.peers: set = set()
        self.assembler = KeyAssembler()
        self.connection = Connection(host, port, key, mode, lambda m: self.main(lambda: self.handle(m)),
                                     use_ssl=use_ssl)
        if mode == FOLLOWER:
            reader.speech_listeners.append(self._forward_speech)

    def _forward_speech(self, text: str) -> None:
        if self.peers and text:
            self.connection.send("speak", sequence=[str(text)], priority="normal")

    def handle(self, m: dict) -> None:
        from .i18n import _, pgettext
        kind = m.get("type")
        if kind == "channel_joined":
            self.peers = {c.get("id") for c in m.get("clients") or [] if c.get("connection_type") != self.mode}
            self.reader.sound("controlling" if self.mode == LEADER else "controlled")
            self.reader.say(_("Connected") if self.mode == LEADER else
                            pgettext("remote", "Connected as controlled computer"))
        elif kind == "client_joined":
            client = m.get("client") or {}
            if client.get("connection_type") != self.mode:
                self.peers.add(client.get("id"))
                self.reader.sound("connected")
                self.reader.say(_("Connected"))
        elif kind == "client_left":
            self.peers.discard((m.get("client") or {}).get("id") or m.get("user_id"))
            self.reader.sound("disconnected")
            self.reader.say(_("Disconnected"))
        elif kind == "generate_key":
            self.key = m.get("key", "")
            self.reader.say(self.key)
        elif kind == "error":
            self.reader.say(str(m.get("message", "")))
        elif kind == "_disconnected":
            self.reader.say(_("Disconnected"))
        elif kind == "motd":
            self.reader.say(str(m.get("motd", "")), interrupt=False)
        elif self.mode == LEADER and getattr(self, "muted", False) and kind in ("speak", "tone", "wave"):
            return
        elif self.mode == LEADER:
            if kind == "speak":
                self.reader.speech.speak(speech_text(m.get("sequence")), raw=False)
            elif kind == "cancel":
                self.reader.speech.cancel()
            elif kind == "tone":
                from .addonapi import beep
                beep(m.get("hz", 440), m.get("length", 50), m.get("left", 50), m.get("right", 50))
            elif kind == "set_clipboard_text" and self.reader.set_clipboard:
                self.reader.set_clipboard(m.get("text", ""))
                self.reader.sound("clipboardReceive")
                self.reader.say(_("Clipboard received"))
            elif kind == "display" and self.reader.braille is not None:
                cells = m.get("cells") or []
                self.reader.braille.show("".join(chr(0x2800 | (c & 0xFF)) for c in cells))
        else:
            if kind == "key":
                gesture = self.assembler.feed(m.get("vk_code") or 0, bool(m.get("pressed")))
                if gesture and self.reader.send_key:
                    self.reader.send_key(gesture)
            elif kind == "set_clipboard_text" and self.reader.set_clipboard:
                self.reader.set_clipboard(m.get("text", ""))
                self.reader.say(_("Clipboard received"))

    def send_gesture(self, gesture: str) -> bool:
        events = key_events(gesture)
        for e in events:
            self.connection.send("key", **e)
        return bool(events)

    def push_clipboard(self, text: str) -> None:
        self.connection.send("set_clipboard_text", text=text)
        self.reader.sound("clipboardPush")

    def close(self) -> None:
        if self._forward_speech in self.reader.speech_listeners:
            self.reader.speech_listeners.remove(self._forward_speech)
        self.connection.close()
