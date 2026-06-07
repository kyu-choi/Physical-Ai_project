"""
게임 시각화 노드 (Phase 5).

game_msgs 토픽을 구독하여 단일 MarkerArray(/visualization_marker_array)를 발행한다.

RViz2에서 충돌 판정 반경을 반투명 디스크로 표시하여 Phase 4 동작을 눈으로 확인할 수 있다.
  - 빨간 원: 몬스터 capture 반경  (MONSTER_CAPTURED 트리거 경계)
  - 노란 원: 별 collect 반경       (STAR_COLLECTED 트리거 경계)
  - 회색/초록 원: 출구 reach 반경  (EXIT_REACHED 트리거 경계)

RViz2 설정:
  Fixed Frame: map
  Add → MarkerArray → Topic: /visualization_marker_array
"""
import os
import yaml

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy
from visualization_msgs.msg import Marker, MarkerArray
from std_msgs.msg import String
from ament_index_python.packages import get_package_share_directory

from game_msgs.msg import GameState, MonsterArray, Exit, StarArray


class VizNode(Node):
    def __init__(self):
        super().__init__('viz_node')

        params_path = os.path.join(
            get_package_share_directory('mansions_of_ros'),
            'config', 'mansions_params.yaml'
        )
        with open(params_path) as f:
            cfg = yaml.safe_load(f)

        g = cfg['mansions_game']
        self._map_frame = g['map_frame']
        self._capture_radius = float(g['capture_radius'])
        self._star_collect_radius = float(g['star_collect_radius'])
        self._exit_reach_radius = float(g['exit_reach_radius'])

        self._stars_cfg: list = []
        # exit 좌표: ROS 파라미터 우선 (launch 인자 exit_x/exit_y), YAML config 폴백
        _exit_cfg = cfg.get('exit', {'x': 0.0, 'y': 0.0})
        self.declare_parameter('exit_x', float(_exit_cfg.get('x', 0.0)))
        self.declare_parameter('exit_y', float(_exit_cfg.get('y', 0.0)))
        self._exit_pos = {
            'x': self.get_parameter('exit_x').value,
            'y': self.get_parameter('exit_y').value,
        }

        self._game_state = GameState()
        self._game_state.status = 'idle'
        self._prev_status = 'idle'
        self._monsters: dict = {}
        self._consumed_stars: set = set()

        latching_qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self._pub = self.create_publisher(
            MarkerArray, '/visualization_marker_array', latching_qos)

        self.create_subscription(GameState, '/game/state', self._on_state, 10)
        self.create_subscription(MonsterArray, '/game/monsters', self._on_monsters, 10)
        self.create_subscription(StarArray, '/game/stars', self._on_stars, 10)
        self.create_subscription(Exit, '/game/exit', self._on_exit, 10)
        self.create_subscription(String, '/game/event', self._on_event, 10)

        self.create_timer(0.5, self._publish_all)
        self.get_logger().info('VizNode started → /visualization_marker_array')

    # ── 구독 콜백 ──────────────────────────────────────────────────────────

    def _on_state(self, msg: GameState):
        if self._prev_status != 'idle' and msg.status == 'idle':
            self._consumed_stars.clear()
        self._prev_status = self._game_state.status
        self._game_state = msg

    def _on_monsters(self, msg: MonsterArray):
        self._monsters = {m.id: m for m in msg.monsters}

    def _on_stars(self, msg: StarArray):
        self._stars_cfg = [
            {'id': s.id, 'x': s.position.x, 'y': s.position.y}
            for s in msg.stars
        ]

    def _on_exit(self, msg: Exit):
        self._exit_pos = {'x': msg.position.x, 'y': msg.position.y}

    def _on_event(self, msg: String):
        if msg.data.startswith('STAR_COLLECTED:'):
            self._consumed_stars.add(int(msg.data.split(':')[1]))

    # ── 발행 ───────────────────────────────────────────────────────────────

    def _publish_all(self):
        now = self.get_clock().now().to_msg()
        arr = MarkerArray()
        arr.markers += self._monster_markers(now)
        arr.markers += self._star_markers(now)
        arr.markers += self._exit_markers(now)
        arr.markers.append(self._status_marker(now))
        self._pub.publish(arr)

    def _monster_markers(self, now) -> list:
        markers = []
        for mid, m in self._monsters.items():
            body = self._make_marker(now, 'monsters', mid, Marker.SPHERE)
            disc = self._make_marker(now, 'monster_radius', mid, Marker.CYLINDER)

            if m.state == 'dead':
                body.action = Marker.DELETE
                disc.action = Marker.DELETE
            else:
                # 몬스터 구체
                body.pose.position.x = m.position.x
                body.pose.position.y = m.position.y
                body.pose.position.z = 0.15
                body.pose.orientation.w = 1.0
                body.scale.x = body.scale.y = body.scale.z = 0.3

                # 충돌 판정 반경 디스크 (바닥 위)
                disc.pose.position.x = m.position.x
                disc.pose.position.y = m.position.y
                disc.pose.position.z = 0.01
                disc.pose.orientation.w = 1.0
                disc.scale.x = disc.scale.y = self._capture_radius * 2
                disc.scale.z = 0.02

                if m.state == 'vulnerable':
                    body.color.r, body.color.g, body.color.b, body.color.a = 0.2, 0.2, 1.0, 0.9
                    disc.color.r, disc.color.g, disc.color.b, disc.color.a = 0.2, 0.2, 1.0, 0.25
                else:
                    body.color.r, body.color.g, body.color.b, body.color.a = 1.0, 0.1, 0.1, 0.9
                    disc.color.r, disc.color.g, disc.color.b, disc.color.a = 1.0, 0.1, 0.1, 0.25

            markers.append(body)
            markers.append(disc)
        return markers

    def _star_markers(self, now) -> list:
        markers = []
        for s in self._stars_cfg:
            sid = s['id']
            body = self._make_marker(now, 'stars', sid, Marker.SPHERE)
            disc = self._make_marker(now, 'star_radius', sid, Marker.CYLINDER)

            if sid in self._consumed_stars:
                body.action = Marker.DELETE
                disc.action = Marker.DELETE
            else:
                body.pose.position.x = float(s['x'])
                body.pose.position.y = float(s['y'])
                body.pose.position.z = 0.2
                body.pose.orientation.w = 1.0
                body.scale.x = body.scale.y = body.scale.z = 0.2
                body.color.r, body.color.g, body.color.b, body.color.a = 1.0, 0.9, 0.0, 1.0

                disc.pose.position.x = float(s['x'])
                disc.pose.position.y = float(s['y'])
                disc.pose.position.z = 0.01
                disc.pose.orientation.w = 1.0
                disc.scale.x = disc.scale.y = self._star_collect_radius * 2
                disc.scale.z = 0.02
                disc.color.r, disc.color.g, disc.color.b, disc.color.a = 1.0, 0.9, 0.0, 0.25

            markers.append(body)
            markers.append(disc)
        return markers

    def _exit_markers(self, now) -> list:
        active = self._game_state.exit_active

        body = self._make_marker(now, 'exit', 0, Marker.CUBE)
        body.pose.position.x = self._exit_pos['x']
        body.pose.position.y = self._exit_pos['y']
        body.pose.position.z = 0.15
        body.pose.orientation.w = 1.0
        body.scale.x = body.scale.y = 0.4
        body.scale.z = 0.3
        if active:
            body.color.r, body.color.g, body.color.b, body.color.a = 0.0, 1.0, 0.3, 1.0
        else:
            body.color.r, body.color.g, body.color.b, body.color.a = 0.5, 0.5, 0.5, 0.8

        disc = self._make_marker(now, 'exit_radius', 0, Marker.CYLINDER)
        disc.pose.position.x = self._exit_pos['x']
        disc.pose.position.y = self._exit_pos['y']
        disc.pose.position.z = 0.01
        disc.pose.orientation.w = 1.0
        disc.scale.x = disc.scale.y = self._exit_reach_radius * 2
        disc.scale.z = 0.02
        if active:
            disc.color.r, disc.color.g, disc.color.b, disc.color.a = 0.0, 1.0, 0.5, 0.30
        else:
            disc.color.r, disc.color.g, disc.color.b, disc.color.a = 0.5, 0.5, 0.5, 0.15

        return [body, disc]

    def _status_marker(self, now) -> Marker:
        gs = self._game_state
        m = self._make_marker(now, 'game_status', 0, Marker.TEXT_VIEW_FACING)
        m.pose.position.x = -2.0
        m.pose.position.y = -0.5
        m.pose.position.z = 0.9
        m.pose.orientation.w = 1.0

        texts = {
            'idle':             ('IDLE  [waiting for /game/start]', 0.16, 1.0, 1.0, 1.0),
            'navigating':       ('NAVIGATING  Seeking star...',     0.16, 0.4, 1.0, 0.5),
            'power_mode':       ('** POWER MODE **  Eat them!',     0.22, 1.0, 0.9, 0.0),
            'exit_active':      ('EXIT ACTIVE  Go to exit!',        0.20, 0.0, 1.0, 0.8),
            'mission_complete': ('MISSION COMPLETE!',               0.28, 0.0, 1.0, 0.3),
            'failed':           ('GAME OVER!',                      0.28, 1.0, 0.1, 0.1),
        }

        line1, sz, cr, cg, cb = texts.get(
            gs.status, (f'Status: {gs.status}', 0.16, 1.0, 1.0, 1.0))

        elapsed = int(gs.elapsed_time)
        remaining = max(0, int(gs.time_limit - gs.elapsed_time))
        m.text = (
            f'{line1}\n'
            f'Kills: {gs.kills}  Score: {gs.score}\n'
            f'Time: {elapsed}s  Remaining: {remaining}s'
        )
        m.scale.z = sz
        m.color.r, m.color.g, m.color.b, m.color.a = cr, cg, cb, 1.0
        return m

    def _make_marker(self, now, ns: str, mid: int, mtype: int) -> Marker:
        m = Marker()
        m.header.frame_id = self._map_frame
        m.header.stamp = now
        m.ns = ns
        m.id = mid
        m.type = mtype
        m.action = Marker.ADD
        return m


def main(args=None):
    rclpy.init(args=args)
    node = VizNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
