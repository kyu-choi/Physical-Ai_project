#!/usr/bin/env python3
import select
import sys
import termios
import tty

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import String
from std_srvs.srv import Trigger


HELP_TEXT = """
Manual Hunt Keyboard

Move:
  w : forward
  x : backward
  a : turn left
  d : turn right
  s / space : stop

Attack:
  f : attack through /manual_hunt/attack

Speed:
  e / c : increase / decrease linear speed
  r / v : increase / decrease angular speed while hunting

Mission end:
  r : restart mission after ESCAPED
  q : request game launch shutdown
  Ctrl-C : quit keyboard only
"""


class ManualHuntKeyboard(Node):
    def __init__(self):
        super().__init__('manual_hunt_keyboard')

        self.declare_parameter('cmd_vel_topic', '/cmd_vel')
        self.declare_parameter('attack_service_name', '/manual_hunt/attack')
        self.declare_parameter('reset_mission_service_name', '/manual_hunt/reset_mission')
        self.declare_parameter('shutdown_game_service_name', '/manual_hunt/shutdown_game')
        self.declare_parameter('linear_speed', 0.18)
        self.declare_parameter('angular_speed', 0.8)
        self.declare_parameter('linear_step', 0.02)
        self.declare_parameter('angular_step', 0.1)
        self.declare_parameter('stop_before_attack', True)
        self.declare_parameter('service_wait_timeout_sec', 0.2)
        self.declare_parameter('shutdown_call_timeout_sec', 1.0)
        self.declare_parameter('shutdown_game_on_q', True)
        self.declare_parameter('status_topic', '/manual_hunt/status')
        self.declare_parameter('disable_after_escaped', True)
        self.declare_parameter('escaped_state', 'ESCAPED')

        self.cmd_vel_topic = str(self.get_parameter('cmd_vel_topic').value)
        self.attack_service_name = str(
            self.get_parameter('attack_service_name').value
        )
        self.reset_mission_service_name = str(
            self.get_parameter('reset_mission_service_name').value
        )
        self.shutdown_game_service_name = str(
            self.get_parameter('shutdown_game_service_name').value
        )
        self.linear_speed = float(self.get_parameter('linear_speed').value)
        self.angular_speed = float(self.get_parameter('angular_speed').value)
        self.linear_step = float(self.get_parameter('linear_step').value)
        self.angular_step = float(self.get_parameter('angular_step').value)
        self.stop_before_attack = bool(self.get_parameter('stop_before_attack').value)
        self.service_wait_timeout_sec = float(
            self.get_parameter('service_wait_timeout_sec').value
        )
        self.shutdown_call_timeout_sec = max(
            0.1,
            float(self.get_parameter('shutdown_call_timeout_sec').value),
        )
        self.shutdown_game_on_q = bool(self.get_parameter('shutdown_game_on_q').value)
        self.status_topic = str(self.get_parameter('status_topic').value)
        self.disable_after_escaped = bool(
            self.get_parameter('disable_after_escaped').value
        )
        self.escaped_state = str(self.get_parameter('escaped_state').value)

        self.cmd_pub = self.create_publisher(Twist, self.cmd_vel_topic, 10)
        self.attack_client = self.create_client(Trigger, self.attack_service_name)
        self.reset_mission_client = self.create_client(Trigger, self.reset_mission_service_name)
        self.shutdown_game_client = self.create_client(Trigger, self.shutdown_game_service_name)
        self.attack_in_progress = False
        self.reset_in_progress = False
        self.game_ended = False
        if self.disable_after_escaped and self.status_topic:
            self.create_subscription(String, self.status_topic, self.on_status, 10)

        self.get_logger().info('manual_hunt_keyboard started')
        self.get_logger().info(f'cmd_vel_topic: {self.cmd_vel_topic}')
        self.get_logger().info(f'attack_service_name: {self.attack_service_name}')
        self.get_logger().info(f'reset_mission_service_name: {self.reset_mission_service_name}')
        self.get_logger().info(
            f'shutdown_game_on_q: {self.shutdown_game_on_q}, '
            f'shutdown_game_service_name: {self.shutdown_game_service_name}'
        )
        if self.disable_after_escaped:
            self.get_logger().info(
                f'movement will be disabled after {self.escaped_state} on {self.status_topic}'
            )

    def on_status(self, message: String) -> None:
        status = str(message.data).strip()
        if status == self.escaped_state and not self.game_ended:
            self.game_ended = True
            self.stop_robot()
            self.get_logger().info(
                f'{self.escaped_state}: manual movement disabled. Press r to restart or q to close game launch.'
            )
        elif status != self.escaped_state and self.game_ended:
            self.game_ended = False
            self.get_logger().info(f'mission active again: status={status}')

    def publish_cmd(self, linear_x, angular_z):
        message = Twist()
        message.linear.x = float(linear_x)
        message.angular.z = float(angular_z)
        self.cmd_pub.publish(message)

    def stop_robot(self):
        self.publish_cmd(0.0, 0.0)

    def attack(self):
        if self.attack_in_progress:
            self.get_logger().warn('attack request is already in progress')
            return

        if self.stop_before_attack:
            self.stop_robot()

        if not self.attack_client.wait_for_service(
            timeout_sec=self.service_wait_timeout_sec
        ):
            self.get_logger().warn(
                f'attack service is not available: {self.attack_service_name}'
            )
            return

        self.attack_in_progress = True
        future = self.attack_client.call_async(Trigger.Request())
        future.add_done_callback(self._on_attack_done)
        self.get_logger().info('attack requested')

    def _on_attack_done(self, future):
        self.attack_in_progress = False
        try:
            response = future.result()
        except Exception as exc:
            self.get_logger().error(f'attack service call failed: {exc}')
            return

        if response.success:
            self.get_logger().info(f'attack success: {response.message}')
        else:
            self.get_logger().warn(f'attack failed: {response.message}')


    def reset_mission(self):
        if self.reset_in_progress:
            self.get_logger().warn('mission reset request is already in progress')
            return

        self.stop_robot()

        if not self.reset_mission_client.wait_for_service(
            timeout_sec=self.service_wait_timeout_sec
        ):
            self.get_logger().warn(
                f'reset mission service is not available: {self.reset_mission_service_name}'
            )
            return

        self.reset_in_progress = True
        future = self.reset_mission_client.call_async(Trigger.Request())
        future.add_done_callback(self._on_reset_mission_done)
        self.get_logger().info('mission reset requested')

    def _on_reset_mission_done(self, future):
        self.reset_in_progress = False
        try:
            response = future.result()
        except Exception as exc:
            self.get_logger().error(f'mission reset service call failed: {exc}')
            return

        if response.success:
            self.game_ended = False
            self.get_logger().info(f'mission reset success: {response.message}')
            print('\nMission restarted. Move with w/a/s/d, attack with f.\n')
        else:
            self.get_logger().warn(f'mission reset failed: {response.message}')


    def shutdown_game(self):
        self.stop_robot()

        if not self.shutdown_game_on_q:
            self.get_logger().info('q pressed: shutdown_game_on_q is false, quitting keyboard only')
            return

        if not self.shutdown_game_client.wait_for_service(
            timeout_sec=self.service_wait_timeout_sec
        ):
            self.get_logger().warn(
                f'shutdown game service is not available: {self.shutdown_game_service_name}; quitting keyboard only'
            )
            return

        future = self.shutdown_game_client.call_async(Trigger.Request())
        rclpy.spin_until_future_complete(
            self,
            future,
            timeout_sec=self.shutdown_call_timeout_sec,
        )
        if not future.done():
            self.get_logger().warn(
                f'shutdown game service timeout after {self.shutdown_call_timeout_sec:.1f}s; quitting keyboard only'
            )
            return

        try:
            response = future.result()
        except Exception as exc:
            self.get_logger().error(f'shutdown game service call failed: {exc}')
            return

        if response.success:
            self.get_logger().info(f'game shutdown requested: {response.message}')
        else:
            self.get_logger().warn(f'game shutdown request failed: {response.message}')

    def increase_linear_speed(self):
        self.linear_speed += self.linear_step
        self.get_logger().info(f'linear_speed: {self.linear_speed:.2f}')

    def decrease_linear_speed(self):
        self.linear_speed = max(0.0, self.linear_speed - self.linear_step)
        self.get_logger().info(f'linear_speed: {self.linear_speed:.2f}')

    def increase_angular_speed(self):
        self.angular_speed += self.angular_step
        self.get_logger().info(f'angular_speed: {self.angular_speed:.2f}')

    def decrease_angular_speed(self):
        self.angular_speed = max(0.0, self.angular_speed - self.angular_step)
        self.get_logger().info(f'angular_speed: {self.angular_speed:.2f}')


def get_key(settings):
    tty.setraw(sys.stdin.fileno())
    ready, _, _ = select.select([sys.stdin], [], [], 0.1)
    key = ''
    if ready:
        key = sys.stdin.read(1)
    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)
    return key


def handle_key(node, key):
    if node.game_ended:
        if key == 'r':
            node.reset_mission()
            return True
        if key == 'q':
            node.shutdown_game()
            return False
        if key == 's' or key == ' ':
            node.stop_robot()
            return True
        node.stop_robot()
        return True

    if key == 'w':
        node.publish_cmd(node.linear_speed, 0.0)
    elif key == 'x':
        node.publish_cmd(-node.linear_speed, 0.0)
    elif key == 'a':
        node.publish_cmd(0.0, node.angular_speed)
    elif key == 'd':
        node.publish_cmd(0.0, -node.angular_speed)
    elif key == 's' or key == ' ':
        node.stop_robot()
    elif key == 'f':
        node.attack()
    elif key == 'e':
        node.increase_linear_speed()
    elif key == 'c':
        node.decrease_linear_speed()
    elif key == 'r':
        node.increase_angular_speed()
    elif key == 'v':
        node.decrease_angular_speed()
    elif key == 'q':
        node.shutdown_game()
        return False
    return True


def main(args=None):
    settings = termios.tcgetattr(sys.stdin)

    rclpy.init(args=args)
    node = ManualHuntKeyboard()

    print(HELP_TEXT)

    keep_running = True
    try:
        while rclpy.ok() and keep_running:
            key = get_key(settings)
            if key:
                keep_running = handle_key(node, key)
            rclpy.spin_once(node, timeout_sec=0.01)
    except KeyboardInterrupt:
        pass
    finally:
        node.stop_robot()
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
