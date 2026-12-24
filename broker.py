"""One disposable, loopback-only EMQX container on a Linux Docker host."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.request import Request, urlopen

IMAGE = "emqx/emqx:6.3.3"
PUBLISH = "packets.publish.received"
ACK = "packets.puback.sent"
COMP = "packets.pubcomp.sent"
CONNECT = "packets.connect.received"
FIELDS = [PUBLISH, ACK, COMP, CONNECT]


def docker(*args, **kwargs):
    return subprocess.check_output(["docker", *args], text=True, **kwargs).strip()


class Broker:
    def __init__(self):
        self.password = secrets.token_hex(16) + "A9"
        self.token = None
        self.container = None

    def __enter__(self):
        env = dict(os.environ, EMQX_DASHBOARD__DEFAULT_PASSWORD=self.password)
        self.container = docker("run", "-d", "--rm", "-p", "127.0.0.1::1883",
                                "-p", "127.0.0.1::8883", "-e", "EMQX_MQTT__MAX_PACKET_SIZE=2MB",
                                "-p", "127.0.0.1::18083", "-e", "EMQX_DASHBOARD__DEFAULT_PASSWORD",
                                "-e", "EMQX_TELEMETRY__ENABLE=false", IMAGE, env=env)
        try:
            info = json.loads(docker("inspect", self.container))[0]
            ports = info["NetworkSettings"]["Ports"]
            self.port = ports["1883/tcp"][0]["HostPort"]
            self.tls = ports["8883/tcp"][0]["HostPort"]
            self.api = "http://127.0.0.1:" + ports["18083/tcp"][0]["HostPort"] + "/api/v5/"
            self.image = info["Image"]
            cg = Path(f"/proc/{info['State']['Pid']}/cgroup").read_text()
            path = next(s[3:] for s in cg.splitlines() if s.startswith("0::"))
            self.cpu_file = Path("/sys/fs/cgroup") / path.lstrip("/") / "cpu.stat"
            self.cpu()
            for _ in range(60):
                try:
                    self.login()
                    self.wait_live(0)
                    self.metrics()
                    return self
                except OSError:
                    time.sleep(1)
            raise RuntimeError("EMQX is not ready after 60 attempts")
        except BaseException:
            self.close()
            raise

    def close(self):
        docker("stop", "-t", "10", self.container)

    def __exit__(self, *args):
        self.close()

    def cpu(self):
        items = dict(s.split() for s in self.cpu_file.read_text().splitlines())
        return int(items["usage_usec"]) / 1e6

    def login(self):
        body = json.dumps(dict(username="admin", password=self.password)).encode()
        request = Request(self.api + "login", body, {"Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            self.token = json.load(response)["token"]
            self.renew = time.monotonic() + 600

    def get(self, endpoint):
        if time.monotonic() > self.renew:
            self.login()
        req = Request(self.api + endpoint, headers={"Authorization": "Bearer " + self.token})
        with urlopen(req, timeout=10) as response:
            return json.load(response)

    def live(self):
        # Fetch the single-node gauge without a full node health query under load.
        return self.get("stats?aggregate=true")["live_connections.count"]

    def wait_live(self, expected, process=None, timeout=20):
        end = time.monotonic() + timeout
        while True:
            if process and process.poll() is not None:
                raise RuntimeError(f"Early exit {process.returncode} while waiting for {expected} connections")
            actual = self.live()
            if actual == expected:
                return
            if time.monotonic() > end:
                raise RuntimeError(f"Expected {expected} live connections, got {actual}")
            time.sleep(.2)

    def metrics(self, fields=FIELDS):
        data = self.get("metrics?aggregate=true")
        return {k: data[k] for k in fields}
