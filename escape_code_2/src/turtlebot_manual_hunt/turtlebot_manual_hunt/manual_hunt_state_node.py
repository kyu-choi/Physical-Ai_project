#!/usr/bin/env python3
import json
import threading
from typing import Optional

import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import Int32, String
from std_srvs.srv import Trigger


class ManualHuntState(Node):
    def __init__(self):
        super().__init__('manual_hunt_state')

        self.declare_parameter('target_kill_count', 3)
        self.declare_parameter('public_attack_service_name', '/manual_hunt/attack')
        self.declare_parameter('clear_service_name', '/clear_nearest_virtual_obstacle')
        self.declare_parameter('spawn_escape_service_name', '/spawn_escape_virtual_obstacle')
        self.declare_parameter('reset_escape_service_name', '/reset_escape_virtual_obstacle')
        self.declare_parameter('reset_monsters_service_name', '/reset_virtual_obstacles')
        self.declare_parameter('check_escape_service_name', '/check_escape_reached')
        self.declare_parameter('reset_mission_service_name', '/manual_hunt/reset_mission')
        self.declare_parameter('status_topic', '/manual_hunt/status')
        self.declare_parameter('progress_topic', '/manual_hunt/progress')
        self.declare_parameter('kill_count_topic', '/manual_hunt/kill_count')
        self.declare_parameter('remaining_topic', '/manual_hunt/remaining')
        self.declare_parameter('escape_enabled', True)
        self.declare_parameter('escape_state', 'ESCAPE_PENDING')
        self.declare_parameter('escaped_state', 'ESCAPED')
        self.declare_parameter('target_reached_state', 'TARGET_REACHED')
        self.declare_parameter('hunting_state', 'HUNTING')
        self.declare_parameter('allow_attacks_after_target', False)
        self.declare_parameter('service_wait_timeout_sec', 0.2)
        self.declare_parameter('attack_call_timeout_sec', 2.0)
        self.declare_parameter('escape_call_timeout_sec', 1.0)
        self.declare_parameter('reset_call_timeout_sec', 3.0)
        self.declare_parameter('escape_poll_rate_hz', 2.0)
        self.declare_parameter('publish_rate_hz', 2.0)
        self.declare_parameter('cmd_vel_topic', '/cmd_vel')
        self.declare_parameter('stop_robot_on_escaped', True)
        self.declare_parameter('stop_cmd_vel_publish_count', 8)
        self.declare_parameter('stop_cmd_vel_publish_period_sec', 0.1)

        self.target_kill_count = max(
            0,
            int(self.get_parameter('target_kill_count').value),
        )
        self.public_attack_service_name = str(
            self.get_parameter('public_attack_service_name').value
        )
        self.clear_service_name = str(self.get_parameter('clear_service_name').value)
        self.spawn_escape_service_name = str(
            self.get_parameter('spawn_escape_service_name').value
        )
        self.reset_escape_service_name = str(
            self.get_parameter('reset_escape_service_name').value
        )
        self.reset_monsters_service_name = str(
            self.get_parameter('reset_monsters_service_name').value
        )
        self.check_escape_service_name = str(
            self.get_parameter('check_escape_service_name').value
        )
        self.reset_mission_service_name = str(
            self.get_parameter('reset_mission_service_name').value
        )
        self.status_topic = str(self.get_parameter('status_topic').value)
        self.progress_topic = str(self.get_parameter('progress_topic').value)
        self.kill_count_topic = str(self.get_parameter('kill_count_topic').value)
        self.remaining_topic = str(self.get_parameter('remaining_topic').value)
        self.escape_enabled = bool(self.get_parameter('escape_enabled').value)
        self.escape_state = str(self.get_parameter('escape_state').value)
        self.escaped_state = str(self.get_parameter('escaped_state').value)
        self.target_reached_state = str(
            self.get_parameter('target_reached_state').value
        )
        self.hunting_state = str(self.get_parameter('hunting_state').value)
        self.allow_attacks_after_target = bool(
            self.get_parameter('allow_attacks_after_target').value
        )
        self.service_wait_timeout_sec = max(
            0.0,
            float(self.get_parameter('service_wait_timeout_sec').value),
        )
        self.attack_call_timeout_sec = max(
            0.1,
            float(self.get_parameter('attack_call_timeout_sec').value),
        )
        self.escape_call_timeout_sec = max(
            0.1,
            float(self.get_parameter('escape_call_timeout_sec').value),
        )
        self.reset_call_timeout_sec = max(
            0.1,
            float(self.get_parameter('reset_call_timeout_sec').value),
        )
        self.escape_poll_rate_hz = max(
            0.2,
            float(self.get_parameter('escape_poll_rate_hz').value),
        )
        publish_rate_hz = max(0.2, float(self.get_parameter('publish_rate_hz').value))
        self.cmd_vel_topic = str(self.get_parameter('cmd_vel_topic').value)
        self.stop_robot_on_escaped = bool(
            self.get_parameter('stop_robot_on_escaped').value
        )
        self.stop_cmd_vel_publish_count = max(
            0,
            int(self.get_parameter('stop_cmd_vel_publish_count').value),
        )
        self.stop_cmd_vel_publish_period_sec = max(
            0.02,
            float(self.get_parameter('stop_cmd_vel_publish_period_sec').value),
        )

        self.lock = threading.Lock()
        self.kill_count = 0
        self.status = self.hunting_state
        self.attack_in_progress = False
        self.escape_spawn_in_progress = False
        self.escape_check_in_progress = False
        self.mission_reset_in_progress = False
        self.escape_spawned = False
        self.escape_reached = False
        self.escape_message = ''
        self.last_attack_success: Optional[bool] = None
        self.last_attack_message = ''
        self.last_attack_stamp = None
        self.last_escape_stamp = None
        self.stop_cmd_vel_remaining = 0

        self.callback_group = ReentrantCallbackGroup()
        self.clear_client = self.create_client(
            Trigger,
            self.clear_service_name,
            callback_group=self.callback_group,
        )
        self.spawn_escape_client = self.create_client(
            Trigger,
            self.spawn_escape_service_name,
            callback_group=self.callback_group,
        )
        self.reset_escape_client = self.create_client(
            Trigger,
            self.reset_escape_service_name,
            callback_group=self.callback_group,
        )
        self.reset_monsters_client = self.create_client(
            Trigger,
            self.reset_monsters_service_name,
            callback_group=self.callback_group,
        )
        self.check_escape_client = self.create_client(
            Trigger,
            self.check_escape_service_name,
            callback_group=self.callback_group,
        )
        self.attack_service = self.create_service(
            Trigger,
            self.public_attack_service_name,
            self.handle_attack,
            callback_group=self.callback_group,
        )
        self.reset_mission_service = self.create_service(
            Trigger,
            self.reset_mission_service_name,
            self.handle_reset_mission,
            callback_group=self.callback_group,
        )

        self.status_pub = self.create_publisher(String, self.status_topic, 10)
        self.progress_pub = self.create_publisher(String, self.progress_topic, 10)
        self.kill_count_pub = self.create_publisher(Int32, self.kill_count_topic, 10)
        self.remaining_pub = self.create_publisher(Int32, self.remaining_topic, 10)
        self.cmd_vel_pub = None
        self.stop_cmd_vel_timer = None
        if self.stop_robot_on_escaped and self.cmd_vel_topic:
            self.cmd_vel_pub = self.create_publisher(Twist, self.cmd_vel_topic, 10)
            self.stop_cmd_vel_timer = self.create_timer(
                self.stop_cmd_vel_publish_period_sec,
                self._on_stop_cmd_vel_timer,
            )
            self.stop_cmd_vel_timer.cancel()
        self.create_timer(1.0 / publish_rate_hz, self.publish_progress)
        if self.escape_enabled:
            self.create_timer(1.0 / self.escape_poll_rate_hz, self._on_escape_timer)

        self._update_status_locked()
        self.publish_progress()
        self.get_logger().info(
            'manual hunt state ready: '
            f'attack={self.public_attack_service_name}, '
            f'clear={self.clear_service_name}, '
            f'target={self.target_kill_count}, '
            f'escape_enabled={self.escape_enabled}, '
            f'spawn_escape={self.spawn_escape_service_name}, '
            f'check_escape={self.check_escape_service_name}, '
            f'reset_mission={self.reset_mission_service_name}, '
            f'stop_on_escaped={self.stop_robot_on_escaped}'
        )

    def handle_attack(self, request, response):
        del request

        with self.lock:
            if self.mission_reset_in_progress:
                response.success = False
                response.message = 'mission reset is in progress'
                return response
            if self.attack_in_progress:
                response.success = False
                response.message = 'attack already in progress'
                return response
            if self._target_reached_locked() and not self.allow_attacks_after_target:
                response.success = False
                response.message = (
                    f'target already reached: '
                    f'{self.kill_count}/{self.target_kill_count}, status={self.status}'
                )
                return response
            self.attack_in_progress = True

        try:
            if not self.clear_client.wait_for_service(
                timeout_sec=self.service_wait_timeout_sec
            ):
                message = f'clear service is not available: {self.clear_service_name}'
                return self._record_attack_and_fill(response, False, message)

            clear_response = self._call_trigger(
                self.clear_client,
                self.attack_call_timeout_sec,
                self.clear_service_name,
            )
            if clear_response is None:
                message = (
                    f'clear service timeout after '
                    f'{self.attack_call_timeout_sec:.1f}s: {self.clear_service_name}'
                )
                return self._record_attack_and_fill(response, False, message)

            success = bool(clear_response.success)
            message = str(clear_response.message)
            if success:
                with self.lock:
                    self.kill_count += 1
                    self.last_attack_success = True
                    self.last_attack_message = message
                    self.last_attack_stamp = self.get_clock().now()
                    self._update_status_locked()
                self._try_spawn_escape_goal()
                self.publish_progress()
                return self._fill_response(
                    response,
                    True,
                    self._format_result_message(message),
                )

            return self._record_attack_and_fill(
                response,
                False,
                message,
                format_result=True,
            )
        except Exception as exc:
            message = f'attack proxy failed: {exc}'
            return self._record_attack_and_fill(response, False, message)
        finally:
            with self.lock:
                self.attack_in_progress = False

    def _record_attack_and_fill(
        self,
        response,
        success: bool,
        message: str,
        format_result: bool = False,
    ):
        with self.lock:
            self.last_attack_success = bool(success)
            self.last_attack_message = str(message)
            self.last_attack_stamp = self.get_clock().now()
            self._update_status_locked()
        self.publish_progress()
        if format_result:
            message = self._format_result_message(message)
        return self._fill_response(response, success, message)

    def _fill_response(self, response, success: bool, message: str):
        response.success = bool(success)
        response.message = str(message)
        return response

    def _call_trigger(self, client, timeout_sec: float, service_name: str):
        future = client.call_async(Trigger.Request())
        completed = threading.Event()
        future.add_done_callback(lambda _: completed.set())
        if not completed.wait(timeout=timeout_sec):
            return None
        try:
            return future.result()
        except Exception as exc:
            self.get_logger().warn(f'trigger service failed: {service_name}: {exc}')
            return None


    def handle_reset_mission(self, request, response):
        del request

        with self.lock:
            if self.mission_reset_in_progress:
                response.success = False
                response.message = 'mission reset already in progress'
                return response
            if self.attack_in_progress or self.escape_spawn_in_progress or self.escape_check_in_progress:
                response.success = False
                response.message = 'mission is busy; try reset again after the current request finishes'
                return response
            self.mission_reset_in_progress = True

        messages = []
        success = True
        try:
            self._publish_zero_cmd_vel()

            escape_reset_message = self._call_optional_reset_service(
                self.reset_escape_client,
                self.reset_escape_service_name,
                'escape reset',
            )
            if escape_reset_message:
                messages.append(escape_reset_message)

            monsters_reset_response = self._call_required_reset_service(
                self.reset_monsters_client,
                self.reset_monsters_service_name,
                'monster reset',
            )
            if monsters_reset_response is None:
                success = False
                messages.append(
                    f'monster reset failed: service unavailable or timeout: {self.reset_monsters_service_name}'
                )
            elif bool(monsters_reset_response.success):
                messages.append(f'monster reset: {monsters_reset_response.message}')
            else:
                success = False
                messages.append(f'monster reset failed: {monsters_reset_response.message}')

            if success:
                self._reset_internal_state()
                messages.append('manual hunt state reset: status=HUNTING, kills=0')
                self.get_logger().info('mission reset complete')
            else:
                self.get_logger().warn('mission reset failed before internal state reset')
        finally:
            with self.lock:
                self.mission_reset_in_progress = False

        self.publish_progress()
        return self._fill_response(response, success, '; '.join(messages))

    def _call_optional_reset_service(self, client, service_name: str, label: str) -> str:
        if not client.wait_for_service(timeout_sec=self.service_wait_timeout_sec):
            return f'{label} skipped: service not available: {service_name}'
        reset_response = self._call_trigger(client, self.reset_call_timeout_sec, service_name)
        if reset_response is None:
            return f'{label} skipped: timeout after {self.reset_call_timeout_sec:.1f}s: {service_name}'
        if bool(reset_response.success):
            return f'{label}: {reset_response.message}'
        return f'{label} failed: {reset_response.message}'

    def _call_required_reset_service(self, client, service_name: str, label: str):
        if not client.wait_for_service(timeout_sec=self.service_wait_timeout_sec):
            self.get_logger().warn(f'{label} service is not available: {service_name}')
            return None
        return self._call_trigger(client, self.reset_call_timeout_sec, service_name)

    def _reset_internal_state(self) -> None:
        with self.lock:
            self.kill_count = 0
            self.status = self.hunting_state
            self.escape_spawned = False
            self.escape_reached = False
            self.escape_message = ''
            self.last_escape_stamp = None
            self.last_attack_success = None
            self.last_attack_message = ''
            self.last_attack_stamp = None
            self.stop_cmd_vel_remaining = 0
            self._update_status_locked()
        if self.stop_cmd_vel_timer is not None:
            self.stop_cmd_vel_timer.cancel()

    def _try_spawn_escape_goal(self) -> None:
        with self.lock:
            if not self.escape_enabled:
                return
            if self.mission_reset_in_progress:
                return
            if not self._target_reached_locked():
                return
            if self.escape_spawned or self.escape_spawn_in_progress:
                return
            self.escape_spawn_in_progress = True

        try:
            if not self.spawn_escape_client.wait_for_service(
                timeout_sec=self.service_wait_timeout_sec
            ):
                self._record_escape(False, f'escape spawn service is not available: {self.spawn_escape_service_name}')
                return

            spawn_response = self._call_trigger(
                self.spawn_escape_client,
                self.escape_call_timeout_sec,
                self.spawn_escape_service_name,
            )
            if spawn_response is None:
                self._record_escape(
                    False,
                    f'escape spawn service timeout after {self.escape_call_timeout_sec:.1f}s: {self.spawn_escape_service_name}',
                )
                return

            self._record_escape(bool(spawn_response.success), str(spawn_response.message))
        finally:
            with self.lock:
                self.escape_spawn_in_progress = False

    def _on_escape_timer(self) -> None:
        self._try_spawn_escape_goal()
        self._try_check_escape_reached()

    def _try_check_escape_reached(self) -> None:
        with self.lock:
            if not self.escape_enabled:
                return
            if self.mission_reset_in_progress:
                return
            if not self.escape_spawned:
                return
            if self.escape_reached or self.escape_check_in_progress:
                return
            self.escape_check_in_progress = True

        try:
            if not self.check_escape_client.wait_for_service(
                timeout_sec=self.service_wait_timeout_sec
            ):
                self._record_escape(False, f'escape check service is not available: {self.check_escape_service_name}')
                return

            check_response = self._call_trigger(
                self.check_escape_client,
                self.escape_call_timeout_sec,
                self.check_escape_service_name,
            )
            if check_response is None:
                self._record_escape(
                    False,
                    f'escape check service timeout after {self.escape_call_timeout_sec:.1f}s: {self.check_escape_service_name}',
                )
                return

            if bool(check_response.success):
                self._record_escape(True, str(check_response.message), reached=True)
            else:
                self._record_escape(True, str(check_response.message), reached=False)
        finally:
            with self.lock:
                self.escape_check_in_progress = False

    def _record_escape(self, success: bool, message: str, reached: Optional[bool] = None) -> None:
        should_stop_robot = False
        with self.lock:
            was_reached = self.escape_reached
            if success:
                self.escape_spawned = True
            self.escape_message = str(message)
            self.last_escape_stamp = self.get_clock().now()
            if reached is True:
                self.escape_reached = True
            if reached is True and not was_reached:
                should_stop_robot = True
            self._update_status_locked()
        self.publish_progress()
        if should_stop_robot:
            self._start_stop_cmd_vel_burst()

    def _format_result_message(self, clear_message: str) -> str:
        with self.lock:
            remaining = self._remaining_locked()
            escape_text = f', escape={self.escape_message}' if self.escape_message else ''
            return (
                f'{clear_message}; '
                f'kills={self.kill_count}/{self.target_kill_count}, '
                f'remaining={remaining}, status={self.status}{escape_text}'
            )

    def _target_reached_locked(self) -> bool:
        return self.target_kill_count <= 0 or self.kill_count >= self.target_kill_count

    def _remaining_locked(self) -> int:
        return max(0, self.target_kill_count - self.kill_count)

    def _update_status_locked(self) -> None:
        if self.escape_enabled and self.escape_reached:
            self.status = self.escaped_state
        elif self._target_reached_locked():
            self.status = self.escape_state if self.escape_enabled else self.target_reached_state
        else:
            self.status = self.hunting_state

    def _start_stop_cmd_vel_burst(self) -> None:
        if not self.stop_robot_on_escaped or self.cmd_vel_pub is None:
            return
        if self.stop_cmd_vel_publish_count <= 0:
            return
        with self.lock:
            self.stop_cmd_vel_remaining = self.stop_cmd_vel_publish_count
        self._publish_zero_cmd_vel()
        with self.lock:
            self.stop_cmd_vel_remaining = max(0, self.stop_cmd_vel_remaining - 1)
        if self.stop_cmd_vel_timer is not None:
            self.stop_cmd_vel_timer.reset()
        self.get_logger().info(
            f'escape reached: publishing zero cmd_vel on {self.cmd_vel_topic}'
        )

    def _on_stop_cmd_vel_timer(self) -> None:
        with self.lock:
            remaining = self.stop_cmd_vel_remaining
            if remaining <= 0:
                if self.stop_cmd_vel_timer is not None:
                    self.stop_cmd_vel_timer.cancel()
                return
            self.stop_cmd_vel_remaining -= 1
        self._publish_zero_cmd_vel()

    def _publish_zero_cmd_vel(self) -> None:
        if self.cmd_vel_pub is None:
            return
        self.cmd_vel_pub.publish(Twist())

    def _progress_snapshot(self):
        with self.lock:
            self._update_status_locked()
            stamp = None
            if self.last_attack_stamp is not None:
                stamp_msg = self.last_attack_stamp.to_msg()
                stamp = {
                    'sec': int(stamp_msg.sec),
                    'nanosec': int(stamp_msg.nanosec),
                }
            escape_stamp = None
            if self.last_escape_stamp is not None:
                escape_stamp_msg = self.last_escape_stamp.to_msg()
                escape_stamp = {
                    'sec': int(escape_stamp_msg.sec),
                    'nanosec': int(escape_stamp_msg.nanosec),
                }
            payload = {
                'status': self.status,
                'kill_count': int(self.kill_count),
                'target_kill_count': int(self.target_kill_count),
                'remaining': int(self._remaining_locked()),
                'target_reached': bool(self._target_reached_locked()),
                'escape_enabled': bool(self.escape_enabled),
                'escape_spawned': bool(self.escape_spawned),
                'escape_reached': bool(self.escape_reached),
                'escape_message': self.escape_message,
                'last_escape_stamp': escape_stamp,
                'attack_in_progress': bool(self.attack_in_progress),
                'escape_spawn_in_progress': bool(self.escape_spawn_in_progress),
                'escape_check_in_progress': bool(self.escape_check_in_progress),
                'mission_reset_in_progress': bool(self.mission_reset_in_progress),
                'last_attack_success': self.last_attack_success,
                'last_attack_message': self.last_attack_message,
                'last_attack_stamp': stamp,
            }
        return payload

    def publish_progress(self) -> None:
        payload = self._progress_snapshot()
        self.status_pub.publish(String(data=str(payload['status'])))
        self.kill_count_pub.publish(Int32(data=int(payload['kill_count'])))
        self.remaining_pub.publish(Int32(data=int(payload['remaining'])))
        self.progress_pub.publish(
            String(data=json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
        )


def main(args=None):
    rclpy.init(args=args)
    node = ManualHuntState()
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.remove_node(node)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
