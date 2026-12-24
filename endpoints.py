"""Neutral MQTT publisher and a loopback TCP relay for controlled disconnects."""
from contextlib import contextmanager
import json
import os
import select
import socket
import threading
import time

import paho.mqtt.client as mqtt

from benchmark import check, now

HOST = "127.0.0.1"


@contextmanager
def producer(port):
    ready = threading.Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5,
                         reconnect_on_failure=False)
    client.on_connect = lambda c, u, f, r, p: None if r.is_failure else ready.set()
    client.max_inflight_messages_set(64)
    client.connect(HOST, int(port))
    client.loop_start()
    try:
        check(ready.wait(5), "Producer CONNACK timeout")
        yield client
    finally:
        client.disconnect()
        client.loop_stop()


def send(client, topic, payload, qos=1):
    token = client.publish(topic, payload, qos=qos)
    check(token.rc == mqtt.MQTT_ERR_SUCCESS, f"Publisher enqueue failed {token.rc}")
    return token


def confirm(token):
    token.wait_for_publish(timeout=10)
    check(token.is_published(), "Producer did not finish writing or receiving its ACK")


def pace(start, index, rate):
    remaining = start + index / rate - now()
    if remaining > 0:
        time.sleep(remaining)


class SubscriberExit(RuntimeError):
    pass


class JsonStream:
    """Read consecutive pretty-printed top-level objects and timestamp their last byte."""
    def __init__(self, pipe, topic):
        self.pipe, self.topic = pipe, topic
        self.buf = bytearray()
        self.arrival = None

    def receive(self, timeout=8):
        deadline = now() + timeout
        while True:
            end = self.buf.find(b"\n}\n")
            if end != -1:
                data = json.loads(self.buf[:end+3])
                del self.buf[:end+3]
                check(data["topic"] == self.topic and data["packet"]["qos"] == 1,
                      "Unexpected topic or QoS")
                return data["payload"], self.arrival
            check(len(self.buf) < 100_000, "Missing end of clean JSON output")
            if not select.select([self.pipe], [], [], max(0, deadline - now()))[0]:
                raise TimeoutError("Waiting for clean subscriber output")
            chunk = os.read(self.pipe.fileno(), 65536)
            self.arrival = now()
            if not chunk:
                raise SubscriberExit("Subscriber closed stdout before the expected delivery")
            self.buf.extend(chunk)


class Relay:
    """Forward one MQTT subscriber. A cut shuts down the current transport only."""
    def __init__(self, port):
        self.upstream = (HOST, int(port))
        self.server = socket.create_server((HOST, 0), family=socket.AF_INET)
        self.port = str(self.server.getsockname()[1])
        self.server.settimeout(.15)
        self.stopping = threading.Event()
        self.active = None
        self.count = 0
        self.thread = threading.Thread(target=self._accept, daemon=True)

    def _accept(self):
        while not self.stopping.is_set():
            try:
                downstream, _ = self.server.accept()
            except socket.timeout:
                continue
            with downstream, socket.create_connection(self.upstream, timeout=5) as upstream:
                self.count += 1
                self.active = upstream
                peers = (downstream, upstream)
                try:
                    while not self.stopping.is_set():
                        ready, _, _ = select.select(peers, [], [], .1)
                        if ready:
                            src = ready[0]
                            data = src.recv(65536)
                            if not data:
                                break
                            (upstream if src is downstream else downstream).sendall(data)
                except (ConnectionError, OSError):
                    pass
                finally:
                    self.active = None

    def cut(self):
        current = self.active
        check(current is not None, "Missing subscriber transport")
        start = now()
        current.shutdown(socket.SHUT_RDWR)
        return start

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stopping.set()
        self.thread.join(2)
        self.server.close()
