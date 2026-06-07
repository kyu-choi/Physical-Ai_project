"""
AMCL 초기위치 자동 발행 노드 (T17).

full_system.launch.py에서 30초 지연 후 실행되어 /initialpose를 5회 발행한다.
Nav2/AMCL이 아직 완전히 준비되지 않은 상태에서도 수신되도록 반복 발행.
"""
import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.node import Node


class InitialposePublisher(Node):
    def __init__(self):
        super().__init__('initialpose_publisher')
        self.declare_parameter('spawn_x', 0.0)
        self.declare_parameter('spawn_y', 0.0)
        self._x = self.get_parameter('spawn_x').value
        self._y = self.get_parameter('spawn_y').value
        self._count = 0
        self._max = 5

        self._pub = self.create_publisher(
            PoseWithCovarianceStamped, '/initialpose', 10
        )
        self._timer = self.create_timer(0.5, self._publish)
        self.get_logger().info(
            f'InitialposePublisher: ({self._x:.3f}, {self._y:.3f}), '
            f'{self._max}회 발행 예정'
        )

    def _publish(self):
        if self._count >= self._max:
            self.destroy_timer(self._timer)
            self.get_logger().info('initialpose 발행 완료 — 노드 종료')
            return
        msg = PoseWithCovarianceStamped()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'map'
        msg.pose.pose.position.x = float(self._x)
        msg.pose.pose.position.y = float(self._y)
        msg.pose.pose.orientation.w = 1.0
        msg.pose.covariance[0] = 0.25   # x 분산
        msg.pose.covariance[7] = 0.25   # y 분산
        msg.pose.covariance[35] = 0.069  # yaw 분산
        self._pub.publish(msg)
        self._count += 1
        self.get_logger().info(f'initialpose 발행 {self._count}/{self._max}')


def main(args=None):
    rclpy.init(args=args)
    node = InitialposePublisher()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, Exception):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
