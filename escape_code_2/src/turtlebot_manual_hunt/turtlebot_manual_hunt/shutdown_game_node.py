#!/usr/bin/env python3
import os
import signal
import threading
import time

import rclpy
from rclpy.node import Node
from std_srvs.srv import Trigger


class ShutdownGame(Node):
    def __init__(self):
        super().__init__('manual_hunt_shutdown_game')

        self.declare_parameter('service_name', '/manual_hunt/shutdown_game')
        self.declare_parameter('enabled', True)
        self.declare_parameter('shutdown_delay_sec', 0.25)
        self.declare_parameter('target_parent_pid', 0)
        self.declare_parameter('signal_name', 'SIGINT')

        self.service_name = str(self.get_parameter('service_name').value)
        self.enabled = bool(self.get_parameter('enabled').value)
        self.shutdown_delay_sec = max(
            0.0,
            float(self.get_parameter('shutdown_delay_sec').value),
        )
        self.target_parent_pid = int(self.get_parameter('target_parent_pid').value)
        self.signal_name = str(self.get_parameter('signal_name').value).strip().upper()
        self.shutdown_requested = False
        self.lock = threading.Lock()

        self.service = self.create_service(Trigger, self.service_name, self.handle_shutdown)
        self.get_logger().info(
            f'shutdown game service ready: {self.service_name}, '
            f'enabled={self.enabled}, signal={self.signal_name}'
        )

    def handle_shutdown(self, request, response):
        del request
        with self.lock:
            if self.shutdown_requested:
                response.success = True
                response.message = 'shutdown already requested'
                return response
            self.shutdown_requested = True

        if not self.enabled:
            response.success = False
            response.message = 'shutdown service is disabled'
            with self.lock:
                self.shutdown_requested = False
            return response

        target_pid = self.target_parent_pid if self.target_parent_pid > 0 else os.getppid()
        if target_pid <= 1:
            response.success = False
            response.message = f'invalid launch parent pid: {target_pid}'
            with self.lock:
                self.shutdown_requested = False
            return response

        thread = threading.Thread(
            target=self._send_shutdown_signal,
            args=(target_pid,),
            daemon=True,
        )
        thread.start()
        response.success = True
        response.message = (
            f'game shutdown requested: pid={target_pid}, '
            f'signal={self.signal_name}, delay={self.shutdown_delay_sec:.2f}s'
        )
        return response

    def _send_shutdown_signal(self, target_pid: int) -> None:
        time.sleep(self.shutdown_delay_sec)
        try:
            sig = getattr(signal, self.signal_name)
        except AttributeError:
            self.get_logger().error(f'unknown signal_name: {self.signal_name}')
            return

        try:
            os.kill(target_pid, sig)
            self.get_logger().info(
                f'sent {self.signal_name} to launch parent process pid={target_pid}'
            )
        except ProcessLookupError:
            self.get_logger().warn(f'launch parent process does not exist: pid={target_pid}')
        except PermissionError:
            self.get_logger().error(f'permission denied when signaling pid={target_pid}')
        except Exception as exc:
            self.get_logger().error(f'failed to signal launch parent pid={target_pid}: {exc}')


def main(args=None):
    rclpy.init(args=args)
    node = ShutdownGame()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
