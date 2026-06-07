#!/usr/bin/env python3

import math
from typing import Optional

import rclpy
import tf2_ros
from geometry_msgs.msg import PoseWithCovarianceStamped
from rcl_interfaces.msg import SetParametersResult
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.time import Time
from std_srvs.srv import Trigger


class AutoInitialPose(Node):
    """Publish AMCL initial pose robustly and allow runtime pose tuning."""

    def __init__(self):
        super().__init__('auto_initial_pose')

        self.declare_parameter('enabled', True)
        self.declare_parameter('initial_pose_topic', '/initialpose')
        self.declare_parameter('frame_id', 'map')
        self.declare_parameter('robot_frame', 'base_scan')
        self.declare_parameter('x', 0.0)
        self.declare_parameter('y', 0.0)
        self.declare_parameter('yaw', 0.0)
        self.declare_parameter('z', 0.0)
        self.declare_parameter('publish_on_start', True)
        self.declare_parameter('publish_delay_sec', 1.0)
        self.declare_parameter('publish_period_sec', 0.5)
        self.declare_parameter('repeat_count', 20)
        self.declare_parameter('wait_for_subscriber', True)
        self.declare_parameter('min_subscriber_count', 1)
        self.declare_parameter('subscriber_wait_timeout_sec', 30.0)
        self.declare_parameter('stop_when_tf_available', False)
        self.declare_parameter('tf_timeout_sec', 0.05)
        self.declare_parameter('covariance_x', 0.25)
        self.declare_parameter('covariance_y', 0.25)
        self.declare_parameter('covariance_yaw', 0.06853891945200942)  # 15 deg squared
        self.declare_parameter('republish_on_parameter_update', True)
        self.declare_parameter('parameter_update_delay_sec', 0.5)
        self.declare_parameter('republish_service_name', '/manual_hunt/republish_initial_pose')

        self._read_runtime_parameters()

        self.pub = self.create_publisher(PoseWithCovarianceStamped, self.initial_pose_topic, 10)
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.republish_srv = self.create_service(
            Trigger,
            self.republish_service_name,
            self._handle_republish_request,
        )

        self.publish_count = 0
        self.sequence_start_time = self.get_clock().now()
        self.active_delay_sec = self.publish_delay_sec
        self.done = not self.publish_on_start
        self.sequence_reason = 'startup'
        self.subscriber_timeout_warned = False
        self.last_wait_log_time: Optional[Time] = None

        self.add_on_set_parameters_callback(self._on_parameter_update)
        self.timer = self.create_timer(self.publish_period_sec, self._on_timer)

        self.get_logger().info(
            'auto initial pose ready: '
            f'enabled={self.enabled}, topic={self.initial_pose_topic}, frame={self.frame_id}, '
            f'robot_frame={self.robot_frame}, pose=({self.x:.3f}, {self.y:.3f}, yaw={self.yaw:.3f}), '
            f'delay={self.publish_delay_sec:.2f}s, period={self.publish_period_sec:.2f}s, '
            f'repeat_count={self.repeat_count}, wait_for_subscriber={self.wait_for_subscriber}, '
            f'stop_when_tf_available={self.stop_when_tf_available}, service={self.republish_service_name}'
        )

    def _read_runtime_parameters(self) -> None:
        self.enabled = bool(self.get_parameter('enabled').value)
        self.initial_pose_topic = str(self.get_parameter('initial_pose_topic').value)
        self.frame_id = str(self.get_parameter('frame_id').value)
        self.robot_frame = str(self.get_parameter('robot_frame').value)
        self.x = float(self.get_parameter('x').value)
        self.y = float(self.get_parameter('y').value)
        self.yaw = float(self.get_parameter('yaw').value)
        self.z = float(self.get_parameter('z').value)
        self.publish_on_start = bool(self.get_parameter('publish_on_start').value)
        self.publish_delay_sec = max(0.0, float(self.get_parameter('publish_delay_sec').value))
        self.publish_period_sec = max(0.1, float(self.get_parameter('publish_period_sec').value))
        self.repeat_count = max(1, int(self.get_parameter('repeat_count').value))
        self.wait_for_subscriber = bool(self.get_parameter('wait_for_subscriber').value)
        self.min_subscriber_count = max(0, int(self.get_parameter('min_subscriber_count').value))
        self.subscriber_wait_timeout_sec = max(0.0, float(self.get_parameter('subscriber_wait_timeout_sec').value))
        self.stop_when_tf_available = bool(self.get_parameter('stop_when_tf_available').value)
        self.tf_timeout_sec = max(0.001, float(self.get_parameter('tf_timeout_sec').value))
        self.covariance_x = max(0.0, float(self.get_parameter('covariance_x').value))
        self.covariance_y = max(0.0, float(self.get_parameter('covariance_y').value))
        self.covariance_yaw = max(0.0, float(self.get_parameter('covariance_yaw').value))
        self.republish_on_parameter_update = bool(self.get_parameter('republish_on_parameter_update').value)
        self.parameter_update_delay_sec = max(0.0, float(self.get_parameter('parameter_update_delay_sec').value))
        self.republish_service_name = str(self.get_parameter('republish_service_name').value)

    def _restart_publish_sequence(self, reason: str, delay_sec: Optional[float] = None) -> None:
        self.publish_count = 0
        self.done = False
        self.sequence_start_time = self.get_clock().now()
        self.active_delay_sec = self.publish_delay_sec if delay_sec is None else max(0.0, float(delay_sec))
        self.sequence_reason = reason
        self.subscriber_timeout_warned = False
        self.last_wait_log_time = None
        self.get_logger().info(
            f'restart initial pose publish sequence: reason={reason}, '
            f'pose=({self.x:.3f}, {self.y:.3f}, yaw={self.yaw:.3f}), '
            f'delay={self.active_delay_sec:.2f}s, repeat_count={self.repeat_count}'
        )

    def _on_timer(self) -> None:
        if self.done:
            return
        if not self.enabled:
            self.done = True
            return

        now = self.get_clock().now()
        elapsed = (now - self.sequence_start_time).nanoseconds * 1.0e-9
        if elapsed < self.active_delay_sec:
            return

        if self._should_wait_for_subscriber(now, elapsed):
            return

        if self.stop_when_tf_available and self._robot_tf_available():
            self.get_logger().info(
                f'skip initial pose publish: TF {self.frame_id} -> {self.robot_frame} is already available'
            )
            self.done = True
            return

        self.pub.publish(self._make_pose_msg(now))
        self.publish_count += 1
        self.get_logger().info(
            f'published initial pose {self.publish_count}/{self.repeat_count} '
            f'({self.sequence_reason}): x={self.x:.3f}, y={self.y:.3f}, '
            f'yaw={self.yaw:.3f}, frame={self.frame_id}'
        )
        if self.publish_count >= self.repeat_count:
            self.done = True

    def _should_wait_for_subscriber(self, now: Time, elapsed: float) -> bool:
        if not self.wait_for_subscriber or self.min_subscriber_count <= 0:
            return False

        subscriber_count = self.count_subscribers(self.initial_pose_topic)
        if subscriber_count >= self.min_subscriber_count:
            return False

        if self.subscriber_wait_timeout_sec > 0.0 and elapsed >= self.subscriber_wait_timeout_sec:
            if not self.subscriber_timeout_warned:
                self.get_logger().warn(
                    f'initial pose subscriber wait timeout: topic={self.initial_pose_topic}, '
                    f'subscribers={subscriber_count}, required={self.min_subscriber_count}; publishing anyway'
                )
                self.subscriber_timeout_warned = True
            return False

        if self.last_wait_log_time is None or (now - self.last_wait_log_time).nanoseconds * 1.0e-9 >= 2.0:
            self.last_wait_log_time = now
            self.get_logger().info(
                f'waiting for /initialpose subscriber: topic={self.initial_pose_topic}, '
                f'subscribers={subscriber_count}, required={self.min_subscriber_count}'
            )
        return True

    def _robot_tf_available(self) -> bool:
        try:
            self.tf_buffer.lookup_transform(
                self.frame_id,
                self.robot_frame,
                Time(),
                timeout=Duration(seconds=self.tf_timeout_sec),
            )
            return True
        except Exception:
            return False

    def _make_pose_msg(self, stamp: Time) -> PoseWithCovarianceStamped:
        msg = PoseWithCovarianceStamped()
        msg.header.stamp = stamp.to_msg()
        msg.header.frame_id = self.frame_id
        msg.pose.pose.position.x = self.x
        msg.pose.pose.position.y = self.y
        msg.pose.pose.position.z = self.z
        msg.pose.pose.orientation.z = math.sin(self.yaw * 0.5)
        msg.pose.pose.orientation.w = math.cos(self.yaw * 0.5)
        msg.pose.covariance[0] = self.covariance_x
        msg.pose.covariance[7] = self.covariance_y
        msg.pose.covariance[35] = self.covariance_yaw
        return msg

    def _on_parameter_update(self, params):
        restart_needed = False
        for param in params:
            name = param.name
            value = param.value
            try:
                if name == 'enabled':
                    self.enabled = bool(value)
                    restart_needed = True
                elif name == 'x':
                    self.x = float(value)
                    restart_needed = True
                elif name == 'y':
                    self.y = float(value)
                    restart_needed = True
                elif name == 'yaw':
                    self.yaw = float(value)
                    restart_needed = True
                elif name == 'z':
                    self.z = float(value)
                    restart_needed = True
                elif name == 'frame_id':
                    self.frame_id = str(value)
                    restart_needed = True
                elif name == 'robot_frame':
                    self.robot_frame = str(value)
                elif name == 'publish_on_start':
                    self.publish_on_start = bool(value)
                elif name == 'publish_delay_sec':
                    self.publish_delay_sec = max(0.0, float(value))
                elif name == 'publish_period_sec':
                    self.publish_period_sec = max(0.1, float(value))
                elif name == 'repeat_count':
                    self.repeat_count = max(1, int(value))
                    restart_needed = True
                elif name == 'wait_for_subscriber':
                    self.wait_for_subscriber = bool(value)
                elif name == 'min_subscriber_count':
                    self.min_subscriber_count = max(0, int(value))
                elif name == 'subscriber_wait_timeout_sec':
                    self.subscriber_wait_timeout_sec = max(0.0, float(value))
                elif name == 'stop_when_tf_available':
                    self.stop_when_tf_available = bool(value)
                elif name == 'tf_timeout_sec':
                    self.tf_timeout_sec = max(0.001, float(value))
                elif name == 'covariance_x':
                    self.covariance_x = max(0.0, float(value))
                elif name == 'covariance_y':
                    self.covariance_y = max(0.0, float(value))
                elif name == 'covariance_yaw':
                    self.covariance_yaw = max(0.0, float(value))
                elif name == 'republish_on_parameter_update':
                    self.republish_on_parameter_update = bool(value)
                elif name == 'parameter_update_delay_sec':
                    self.parameter_update_delay_sec = max(0.0, float(value))
            except Exception as exc:
                return SetParametersResult(successful=False, reason=f'failed to update {name}: {exc}')

        if restart_needed and self.enabled and self.republish_on_parameter_update:
            self._restart_publish_sequence('parameter_update', self.parameter_update_delay_sec)

        return SetParametersResult(successful=True)

    def _handle_republish_request(self, request, response):
        del request
        if not self.enabled:
            response.success = False
            response.message = 'auto initial pose is disabled'
            return response
        self._restart_publish_sequence('service_request', 0.0)
        response.success = True
        response.message = (
            f'republishing initial pose: x={self.x:.3f}, y={self.y:.3f}, '
            f'yaw={self.yaw:.3f}, repeat_count={self.repeat_count}'
        )
        return response


def main(args=None):
    rclpy.init(args=args)
    node = AutoInitialPose()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
