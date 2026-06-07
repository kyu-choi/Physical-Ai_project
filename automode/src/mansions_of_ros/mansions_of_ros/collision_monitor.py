"""
충돌 판정 노드 (Phase 4) — 자율주행 전용.

TF로 로봇 위치를 조회하고 /game/event를 발행한다.

  navigating/power_mode:
    로봇 ↔ 별    < star_collect_radius  →  STAR_COLLECTED:<id>

  power_mode:
    로봇 ↔ 몬스터 < capture_radius  →  MONSTER_CAPTURED:<id>

  exit_active:
    로봇 ↔ 출구 < exit_reach_radius  →  EXIT_REACHED
"""
import math
import os

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import tf2_ros
import yaml
from ament_index_python.packages import get_package_share_directory

from game_msgs.msg import GameState, MonsterArray, StarArray


class CollisionMonitorNode(Node):
    def __init__(self):
        super().__init__('collision_monitor')

        params_path = os.path.join(
            get_package_share_directory('mansions_of_ros'),
            'config', 'mansions_params.yaml'
        )
        with open(params_path) as f:
            cfg = yaml.safe_load(f)

        g = cfg['mansions_game']
        self._map_frame = g['map_frame']
        self._robot_frame = g['robot_frame']
        self._capture_radius = float(g['capture_radius'])
        self._star_collect_radius = float(g['star_collect_radius'])
        self._exit_reach_radius = float(g['exit_reach_radius'])
        update_rate = float(g.get('update_rate', 10.0))

        self._stars: dict = {}
        # exit 좌표: ROS 파라미터 우선 (launch 인자 exit_x/exit_y), YAML config 폴백
        _exit_cfg = cfg.get('exit', {'x': 0.0, 'y': 0.0})
        self.declare_parameter('exit_x', float(_exit_cfg.get('x', 0.0)))
        self.declare_parameter('exit_y', float(_exit_cfg.get('y', 0.0)))
        self._exit = {
            'x': self.get_parameter('exit_x').value,
            'y': self.get_parameter('exit_y').value,
        }

        self._game_state = GameState()
        self._game_state.status = 'idle'
        self._prev_status = 'idle'

        self._monsters: dict = {}
        self._consumed_stars: set = set()
        self._captured_monsters: set = set()
        self._exit_fired = False
        self._tf_warn_clock: float = 0.0  # TF 경고 throttle

        self._tf_buffer = tf2_ros.Buffer()
        self._tf_listener = tf2_ros.TransformListener(self._tf_buffer, self)

        self._pub_event = self.create_publisher(String, '/game/event', 10)
        self.create_subscription(GameState, '/game/state', self._on_state, 10)
        self.create_subscription(MonsterArray, '/game/monsters', self._on_monsters, 10)
        self.create_subscription(StarArray, '/game/stars', self._on_stars, 10)

        self.create_timer(1.0 / update_rate, self._check_distances)
        self.get_logger().info('CollisionMonitorNode started')

    def _on_state(self, msg: GameState):
        if self._prev_status != 'idle' and msg.status == 'idle':
            self._consumed_stars.clear()
            self._captured_monsters.clear()
            self._exit_fired = False
            self.get_logger().info('게임 리셋 — 충돌 추적 초기화')
        self._prev_status = self._game_state.status
        self._game_state = msg

    def _on_monsters(self, msg: MonsterArray):
        self._monsters = {m.id: m for m in msg.monsters}

    def _on_stars(self, msg: StarArray):
        self._stars = {
            s.id: {'id': s.id, 'x': s.position.x, 'y': s.position.y}
            for s in msg.stars if not s.collected
        }

    def _get_robot_pos(self):
        try:
            tf = self._tf_buffer.lookup_transform(
                self._map_frame, self._robot_frame,
                rclpy.time.Time(),
                timeout=rclpy.duration.Duration(seconds=0.05)
            )
            return tf.transform.translation.x, tf.transform.translation.y
        except Exception:
            now = self.get_clock().now().nanoseconds * 1e-9
            if now - self._tf_warn_clock > 1.0:
                self.get_logger().warn('TF lookup 실패 — 이 틱 충돌 판정 스킵')
                self._tf_warn_clock = now
            return None

    def _dist(self, rx, ry, x, y) -> float:
        return math.hypot(rx - float(x), ry - float(y))

    def _fire(self, event: str):
        msg = String()
        msg.data = event
        self._pub_event.publish(msg)
        self.get_logger().info(f'Event: {event}')

    def _check_distances(self):
        status = self._game_state.status

        if status in ('idle', 'mission_complete', 'failed'):
            return

        pos = self._get_robot_pos()
        if pos is None:
            return
        rx, ry = pos

        # ── 별 획득 ────────────────────────────────────────────────────
        for sid, star in self._stars.items():
            if sid not in self._consumed_stars:
                if self._dist(rx, ry, star['x'], star['y']) < self._star_collect_radius:
                    self._consumed_stars.add(sid)
                    self._fire(f'STAR_COLLECTED:{sid}')

        # ── 몬스터 포획 (power_mode 중) ─────────────────────────────────
        if status == 'power_mode':
            for mid, monster in self._monsters.items():
                if monster.state == 'dead':
                    continue
                d = self._dist(rx, ry, monster.position.x, monster.position.y)
                if mid not in self._captured_monsters and d < self._capture_radius:
                    self._captured_monsters.add(mid)
                    self._fire(f'MONSTER_CAPTURED:{mid}')

        # ── 출구 도달 ──────────────────────────────────────────────────
        if self._game_state.exit_active and not self._exit_fired:
            if self._dist(rx, ry, self._exit['x'], self._exit['y']) < self._exit_reach_radius:
                self._exit_fired = True
                self._fire('EXIT_REACHED')


def main(args=None):
    rclpy.init(args=args)
    node = CollisionMonitorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
