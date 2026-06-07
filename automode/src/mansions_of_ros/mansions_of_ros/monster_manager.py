"""
monster_manager 노드 (Phase 2 + 동적 스폰).

맵 PGM을 읽어 벽·unknown 셀을 제외한 자유공간에서 몬스터·별 위치를 자동 샘플링한다.
고정 YAML 좌표에 의존하지 않으므로 맵이 바뀌어도 재설정 불필요.

발행:
  /game/monsters     (game_msgs/MonsterArray) — 10 Hz
  /game/stars        (game_msgs/StarArray)     — 10 Hz
  /game/virtual_scan (sensor_msgs/LaserScan)   — 10 Hz

서비스:
  /game/kill_monster (game_msgs/CatchMonster)

구독:
  /game/state (game_msgs/GameState)
"""
import math
import os
import random
from collections import deque
from dataclasses import dataclass
from typing import List, Optional, Tuple

import rclpy
import tf2_ros
import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String

from gazebo_msgs.msg import EntityState
from gazebo_msgs.srv import SetEntityState

from game_msgs.msg import GameState
from game_msgs.msg import Monster as MonsterMsg
from game_msgs.msg import MonsterArray
from game_msgs.msg import Star as StarMsg
from game_msgs.msg import StarArray
from game_msgs.srv import CatchMonster


Point2 = Tuple[float, float]

_NUM_RAYS = 360
_ANGLE_MIN = -math.pi
_ANGLE_MAX = math.pi
_RANGE_MAX = 5.0
_RANGE_MIN = 0.1


@dataclass
class _Monster:
    id: int
    x: float
    y: float
    radius: float
    state: str = 'alive'
    spawn_time: float = 0.0


@dataclass
class _Star:
    id: int
    x: float
    y: float
    collected: bool = False


class _OccupancyMap:
    """PGM + YAML 맵을 로드하고 자유공간 판정을 제공한다.

    좌표 변환:
      world → pixel:  mx = (wx - origin_x) / res
                      my = height - 1 - (wy - origin_y) / res  (y축 반전)
      pixel → world:  wx = origin_x + (mx + 0.5) * res
                      wy = origin_y + (height - 1 - my + 0.5) * res

    자유공간 기준: 픽셀값 > FREE_PIXEL_THRESH
      PGM 픽셀값:  0 = 벽(occupied), 205 = unknown, 254 = free
      > 210 으로 설정하면 0, 205 모두 제외되고 254(free)만 통과
    """

    FREE_PIXEL_THRESH = 210  # 이 값 초과인 픽셀만 자유공간

    def __init__(self, yaml_path: str, logger):
        self._logger = logger
        self._load(yaml_path)

    def _load(self, yaml_path: str):
        with open(yaml_path) as f:
            cfg = yaml.safe_load(f)

        self.resolution: float = float(cfg['resolution'])
        origin = cfg['origin']
        self._origin_x: float = float(origin[0])
        self._origin_y: float = float(origin[1])

        pgm_path = os.path.join(os.path.dirname(yaml_path), cfg['image'])
        self._pixels, self.width, self.height = self._read_pgm(pgm_path)

        world_w = self.width * self.resolution
        world_h = self.height * self.resolution
        self._logger.info(
            f'맵 로드 완료: {self.width}x{self.height} px, '
            f'해상도={self.resolution}m, '
            f'월드 범위 x=[{self._origin_x:.2f}, {self._origin_x + world_w:.2f}] '
            f'y=[{self._origin_y:.2f}, {self._origin_y + world_h:.2f}]'
        )

    def _read_pgm(self, path: str):
        with open(path, 'rb') as f:
            magic = f.readline().decode().strip()
            # 주석 행 건너뜀
            raw = f.readline()
            while raw.lstrip().startswith(b'#'):
                raw = f.readline()
            w, h = map(int, raw.split())
            int(f.readline())  # maxval (사용 안 함)
            data = bytearray(f.read())

        if magic == 'P5':
            # 바이너리 PGM
            pixels = [[data[row * w + col] for col in range(w)] for row in range(h)]
        elif magic == 'P2':
            # ASCII PGM
            values = list(map(int, data.split()))
            pixels = [values[row * w:(row + 1) * w] for row in range(h)]
        else:
            raise ValueError(f'지원하지 않는 PGM 형식: {magic}')
        return pixels, w, h

    def is_free_cell(self, mx: int, my: int) -> bool:
        """픽셀 좌표 (mx, my)가 자유공간인지 반환한다."""
        if not (0 <= mx < self.width and 0 <= my < self.height):
            return False
        return self._pixels[my][mx] > self.FREE_PIXEL_THRESH

    def world_to_map(self, wx: float, wy: float) -> Optional[Tuple[int, int]]:
        """월드 좌표 → 픽셀 좌표. 범위 밖이면 None 반환."""
        mx = int((wx - self._origin_x) / self.resolution)
        my_world = int((wy - self._origin_y) / self.resolution)
        my = self.height - 1 - my_world   # y축 반전
        if 0 <= mx < self.width and 0 <= my < self.height:
            return mx, my
        return None

    def map_to_world(self, mx: int, my: int) -> Tuple[float, float]:
        """픽셀 좌표 → 월드 좌표 (셀 중앙)."""
        wx = self._origin_x + (mx + 0.5) * self.resolution
        # my는 PGM 기준(위→아래), 역변환
        my_world = self.height - 1 - my
        wy = self._origin_y + (my_world + 0.5) * self.resolution
        return wx, wy

    def is_in_bounds(self, wx: float, wy: float) -> bool:
        """월드 좌표가 맵 범위 안인지 확인한다."""
        return self.world_to_map(wx, wy) is not None

    def bfs_center_free(self, clearance_m: float = 0.35) -> Tuple[float, float]:
        """맵 기하학적 중앙 픽셀에서 BFS로 벽 여유거리를 만족하는 최근접 자유셀 탐색."""
        cx, cy = self.width // 2, self.height // 2
        cell_r = int(math.ceil(clearance_m / self.resolution))
        visited: set = set()
        queue: deque = deque([(cx, cy)])
        visited.add((cx, cy))
        while queue:
            mx, my = queue.popleft()
            if self.is_free_cell(mx, my):
                clear = True
                for dy in range(-cell_r, cell_r + 1):
                    for dx in range(-cell_r, cell_r + 1):
                        if math.hypot(dx, dy) * self.resolution <= clearance_m:
                            if not self.is_free_cell(mx + dx, my + dy):
                                clear = False
                                break
                    if not clear:
                        break
                if clear:
                    return self.map_to_world(mx, my)
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                nb = (mx + dx, my + dy)
                if nb not in visited and 0 <= nb[0] < self.width and 0 <= nb[1] < self.height:
                    visited.add(nb)
                    queue.append(nb)
        return self.map_to_world(cx, cy)


class MonsterManagerNode(Node):
    def __init__(self):
        super().__init__('monster_manager')

        # ── YAML 설정 로드 ──────────────────────────────────────────────
        params_path = os.path.join(
            get_package_share_directory('mansions_of_ros'),
            'config', 'mansions_params.yaml'
        )
        with open(params_path) as f:
            cfg = yaml.safe_load(f)

        g = cfg['mansions_game']
        mm = cfg.get('monster_manager', {})

        self._map_frame = g['map_frame']
        self._robot_frame = g['robot_frame']

        # 스폰 파라미터 (ROS 파라미터 우선, YAML config 폴백)
        self._total_monsters: int = int(mm.get('total_monsters', 2))
        # 9999.0 = sentinel: "미지정 → BFS 자동 계산"
        _SPAWN_SENTINEL = 9999.0
        self.declare_parameter('robot_spawn_x', _SPAWN_SENTINEL)
        self.declare_parameter('robot_spawn_y', _SPAWN_SENTINEL)
        _sx = self.get_parameter('robot_spawn_x').value
        _sy = self.get_parameter('robot_spawn_y').value
        self._wall_clearance: float = float(mm.get('wall_clearance', 0.35))
        self._robot_clearance: float = float(mm.get('robot_spawn_clearance', 1.5))
        self._monster_clearance: float = float(mm.get('monster_clearance', 0.80))

        self._star_min_dist: float = float(mm.get('star_min_dist_from_spawn', 1.0))
        self._star_max_dist: float = float(mm.get('star_max_dist_from_spawn', 1.5))
        self._star_wall_clearance: float = float(mm.get('star_wall_clearance', 0.35))
        self._monster_max_dist_from_star: float = float(
            mm.get('monster_max_dist_from_star', 3.0)
        )

        # 시드
        _yaml_seed = int(mm.get('seed', 0))
        self.declare_parameter('seed', _yaml_seed)
        self._seed: int = int(self.get_parameter('seed').value)

        # 맵 로드: ROS 파라미터 우선 (launch 인자 map_yaml), YAML config 폴백
        self.declare_parameter('map_yaml', mm.get('map_yaml', ''))
        map_yaml = self.get_parameter('map_yaml').get_parameter_value().string_value
        if not map_yaml or not os.path.isfile(map_yaml):
            self.get_logger().error(f'맵 파일 없음: {map_yaml}')
            raise RuntimeError(f'map_yaml 설정 확인 필요: {map_yaml}')
        self._occ = _OccupancyMap(map_yaml, self.get_logger())

        # 스폰 좌표 결정 (BFS 자동 계산 or 사용자 지정 좌표 검증)
        _SPAWN_SENTINEL = 9999.0
        if abs(_sx - _SPAWN_SENTINEL) < 1.0 or abs(_sy - _SPAWN_SENTINEL) < 1.0:
            bx, by = self._occ.bfs_center_free(self._wall_clearance)
            self._robot_spawn: Point2 = (bx, by)
            self.get_logger().info(f'BFS 스폰 자동 계산: ({bx:.3f}, {by:.3f})')
        else:
            if not self._occ.is_in_bounds(_sx, _sy):
                ox = self._occ._origin_x
                oy = self._occ._origin_y
                ow = ox + self._occ.width * self._occ.resolution
                oh = oy + self._occ.height * self._occ.resolution
                raise RuntimeError(
                    f'robot_spawn ({_sx:.2f}, {_sy:.2f}) 이 맵 범위 밖. '
                    f'범위: x=[{ox:.2f},{ow:.2f}] y=[{oy:.2f},{oh:.2f}]'
                )
            px, py = self._occ.world_to_map(_sx, _sy)
            if not self._occ.is_free_cell(px, py):
                raise RuntimeError(
                    f'robot_spawn ({_sx:.2f}, {_sy:.2f}) 이 벽/unknown 셀입니다.'
                )
            self._robot_spawn = (_sx, _sy)
            self.get_logger().info(f'사용자 지정 스폰: ({_sx:.2f}, {_sy:.2f})')

        # actual_spawn_x/y 노출 (T17·T19에서 사용)
        self.declare_parameter('actual_spawn_x', self._robot_spawn[0])
        self.declare_parameter('actual_spawn_y', self._robot_spawn[1])

        # 난수 생성기 (seed=0이면 비고정, 양수면 고정 배치)
        self._rng = random.Random(self._seed if self._seed != 0 else None)

        # 게임 상태
        self._monsters: List[_Monster] = []
        self._stars: List[_Star] = []
        self._power_mode = False
        self._last_status = 'idle'
        self._game_active = False  # idle 상태에서는 virtual_scan 발행 안 함
        self._spawn_valid = False   # 몬스터·별 스폰 성공 여부 (game/start 게이팅)
        self._gazebo_synced = False  # Gazebo 모델 텔레포트 완료 여부

        # Gazebo 모델 텔레포트 클라이언트 (없으면 건너뜀) — _do_spawn 전에 생성
        self._cli_gazebo_set_state = self.create_client(
            SetEntityState, '/gazebo/set_entity_state'
        )

        # 초기 위치 샘플링
        self._do_spawn()

        # TF
        self._tf_buf = tf2_ros.Buffer()
        self._tf_listener = tf2_ros.TransformListener(self._tf_buf, self)

        # 발행자
        self._pub_monsters = self.create_publisher(MonsterArray, '/game/monsters', 10)
        self._pub_stars = self.create_publisher(StarArray, '/game/stars', 10)
        self._pub_scan = self.create_publisher(LaserScan, '/game/virtual_scan', 10)

        # 구독자
        self.create_subscription(GameState, '/game/state', self._on_game_state, 10)
        self.create_subscription(String, '/game/event', self._on_event, 10)

        # 서비스
        self.create_service(CatchMonster, '/game/kill_monster', self._srv_catch_monster)

        # 10 Hz 타이머
        self.create_timer(0.1, self._on_timer)

        self.get_logger().info('MonsterManagerNode 시작 (동적 스폰 모드)')

    # ── 스폰 로직 ───────────────────────────────────────────────────────

    def _do_spawn(self):
        """별을 먼저 스폰한 뒤, 별 기준 거리 조건을 적용해 몬스터를 스폰한다."""
        self._gazebo_synced = False  # 새 스폰 위치로 재동기화 필요
        self._monsters = []          # 이전 스폰 몬스터 정보 초기화 (별 스폰 시 충돌 검사 오판 방지)
        # 별 먼저 (몬스터가 별 기준 거리 제약을 사용하므로 선행 스폰)
        self._stars = []
        star = self._spawn_star(0)
        if star is not None:
            self._stars.append(star)
        else:
            self.get_logger().warn('별 위치 샘플링 실패 — 파라미터 완화 필요')

        for i in range(self._total_monsters):
            m = self._spawn_monster(i)
            if m is not None:
                self._monsters.append(m)
            else:
                self.get_logger().warn(
                    f'몬스터 {i} 위치 샘플링 실패 — 파라미터 완화 필요'
                )

        for s in self._stars:
            self.get_logger().info(f'별 {s.id} 스폰: ({s.x:.2f}, {s.y:.2f})')
        for m in self._monsters:
            self.get_logger().info(f'몬스터 {m.id} 스폰: ({m.x:.2f}, {m.y:.2f})')

        self._spawn_valid = (
            len(self._stars) > 0 and len(self._monsters) == self._total_monsters
        )
        if not self._spawn_valid:
            self.get_logger().error(
                f'스폰 실패: 별={len(self._stars)}, '
                f'몬스터={len(self._monsters)}/{self._total_monsters}. '
                f'/game/start 차단됨.'
            )

        self._sync_gazebo_models()

    def _sync_gazebo_models(self):
        """스폰된 위치로 Gazebo 시각 모델을 이동한다. Gazebo 없으면 건너뜀."""
        if not self._cli_gazebo_set_state.service_is_ready():
            return

        for m in self._monsters:
            z = -5.0 if m.state == 'dead' else 0.15
            self._teleport_gazebo_model(f'gazebo_monster_{m.id}', m.x, m.y, z=z)
        for s in self._stars:
            z = -5.0 if s.collected else 0.1
            self._teleport_gazebo_model(f'gazebo_star_{s.id}', s.x, s.y, z=z)
        self._teleport_gazebo_model(
            'start_marker', self._robot_spawn[0], self._robot_spawn[1], z=0.0
        )
        self._gazebo_synced = True

    def _teleport_gazebo_model(self, name: str, x: float, y: float, z: float = 0.0):
        if z < -1.0:
            self.get_logger().info(f'[Gazebo Model Removal] Requesting {name} removal (z={z:.2f})')
        req = SetEntityState.Request()
        req.state = EntityState()
        req.state.name = name
        req.state.pose.position.x = float(x)
        req.state.pose.position.y = float(y)
        req.state.pose.position.z = float(z)
        req.state.pose.orientation.w = 1.0
        req.state.reference_frame = 'world'
        future = self._cli_gazebo_set_state.call_async(req)
        future.add_done_callback(
            lambda f, n=name: self._on_teleport_done(f, n)
        )

    def _on_teleport_done(self, future, name: str):
        try:
            result = future.result()
            if not result.success:
                self.get_logger().warn(
                    f'Gazebo 모델 이동 실패 ({name}): {result.status_message}'
                )
                self._gazebo_synced = False
            else:
                self.get_logger().info(f'[Gazebo Model Teleport Done] {name} response success: {result.success}')
        except Exception as e:
            self.get_logger().warn(f'Gazebo 모델 이동 예외 ({name}): {e}')
            self._gazebo_synced = False

    def _check_wall_clearance(self, mx: int, my: int, clearance_m: float) -> bool:
        """픽셀 (mx, my) 중심에서 clearance_m 반경 내 모든 셀이 자유공간인지 확인."""
        cell_r = int(math.ceil(clearance_m / self._occ.resolution))
        for dy in range(-cell_r, cell_r + 1):
            for dx in range(-cell_r, cell_r + 1):
                # 원 안의 셀만 검사
                if math.hypot(dx, dy) * self._occ.resolution <= clearance_m:
                    if not self._occ.is_free_cell(mx + dx, my + dy):
                        return False
        return True

    def _spawn_monster(self, monster_id: int) -> Optional[_Monster]:
        """맵 전체에서 조건을 만족하는 몬스터 위치를 샘플링한다.

        조건:
          1. 셀 중심 + wall_clearance 반경 내 모든 픽셀이 자유공간 (벽·unknown 제외)
          2. 로봇 스폰으로부터 robot_spawn_clearance 이상 떨어짐
          3. 기존 몬스터와 monster_clearance 이상 떨어짐
          4. 별로부터 monster_max_dist_from_star 이내 (별이 없으면 조건 무시)
        """
        for _ in range(1000):
            mx = self._rng.randint(0, self._occ.width - 1)
            my = self._rng.randint(0, self._occ.height - 1)

            # 조건 1: 벽 여유 거리
            if not self._check_wall_clearance(mx, my, self._wall_clearance):
                continue

            wx, wy = self._occ.map_to_world(mx, my)

            # 조건 2: 로봇 스폰 여유 거리
            if math.hypot(wx - self._robot_spawn[0], wy - self._robot_spawn[1]) \
                    < self._robot_clearance:
                continue

            # 조건 3: 몬스터 간 거리
            too_close = any(
                math.hypot(wx - m.x, wy - m.y) < self._monster_clearance
                for m in self._monsters
            )
            if too_close:
                continue

            # 조건 4: 별 기준 최대 거리 (별이 스폰된 경우)
            if self._stars and self._monster_max_dist_from_star > 0:
                star_ok = any(
                    math.hypot(wx - s.x, wy - s.y) <= self._monster_max_dist_from_star
                    for s in self._stars
                )
                if not star_ok:
                    continue

            return _Monster(id=monster_id, x=wx, y=wy, radius=0.35, state='alive')

        return None

    def _spawn_star(self, star_id: int) -> Optional[_Star]:
        """로봇 스폰 근방(min~max 거리) 자유공간에서 별 위치를 샘플링한다.

        조건:
          1. 스폰에서 star_min_dist_from_spawn ~ star_max_dist_from_spawn 범위
          2. 셀 중심 + star_wall_clearance 반경 내 모든 픽셀이 자유공간
        """
        sx, sy = self._robot_spawn
        for _ in range(1000):
            angle = self._rng.uniform(0.0, 2.0 * math.pi)
            dist = self._rng.uniform(self._star_min_dist, self._star_max_dist)
            wx = sx + dist * math.cos(angle)
            wy = sy + dist * math.sin(angle)

            cell = self._occ.world_to_map(wx, wy)
            if cell is None:
                continue
            mx, my = cell

            # 벽 여유 거리 확인
            if not self._check_wall_clearance(mx, my, self._star_wall_clearance):
                continue

            # 몬스터와 최소 거리 확인
            if any(math.hypot(wx - m.x, wy - m.y) < self._monster_clearance
                   for m in self._monsters):
                continue

            return _Star(id=star_id, x=wx, y=wy, collected=False)

        return None

    # ── 구독 콜백 ──────────────────────────────────────────────────────

    def _on_game_state(self, msg: GameState):
        if msg.status == 'idle' and self._last_status != 'idle':
            self._reset()
        self._last_status = msg.status
        self._game_active = msg.status != 'idle'

        prev = self._power_mode
        self._power_mode = msg.power_mode
        if self._power_mode and not prev:
            for m in self._monsters:
                if m.state == 'alive':
                    m.state = 'vulnerable'
        elif not self._power_mode and prev:
            for m in self._monsters:
                if m.state == 'vulnerable':
                    m.state = 'alive'

    def _on_event(self, msg: String):
        if msg.data.startswith('STAR_COLLECTED:'):
            try:
                sid = int(msg.data.split(':')[1])
            except (IndexError, ValueError):
                return
            for s in self._stars:
                if s.id == sid and not s.collected:
                    s.collected = True
                    self._teleport_gazebo_model(f'gazebo_star_{sid}', s.x, s.y, z=-5.0)

    def _reset(self):
        self._power_mode = False
        self._rng = random.Random(self._seed if self._seed != 0 else None)
        self._do_spawn()
        self.get_logger().info('몬스터·별 재스폰 완료')

    # ── 서비스 핸들러 ───────────────────────────────────────────────────

    def _srv_catch_monster(self, request, response):
        mid = request.monster_id
        for m in self._monsters:
            if m.id != mid:
                continue
            if m.state == 'dead':
                response.success = False
                response.message = f'몬스터 {mid}는 이미 죽었습니다'
                return response
            m.state = 'dead'
            self._teleport_gazebo_model(f'gazebo_monster_{mid}', m.x, m.y, z=-5.0)
            self._publish_monsters()
            self.get_logger().info(f'몬스터 {mid} 제거')
            response.success = True
            response.message = f'몬스터 {mid} 제거 완료'
            return response
        response.success = False
        response.message = f'몬스터 {mid}를 찾을 수 없습니다'
        return response

    # ── 주기 루프 ───────────────────────────────────────────────────────

    def _on_timer(self):
        now = self.get_clock().now()
        self._publish_monsters()
        self._publish_stars()
        if not self._gazebo_synced:
            self._sync_gazebo_models()
        if self._game_active:
            self._publish_scan(now)

    # ── 발행 ────────────────────────────────────────────────────────────

    def _publish_monsters(self):
        arr = MonsterArray()
        for m in self._monsters:
            msg = MonsterMsg()
            msg.id = m.id
            msg.position.x = m.x
            msg.position.y = m.y
            msg.position.z = 0.0
            msg.state = m.state
            msg.spawn_time = m.spawn_time
            msg.moving = False
            arr.monsters.append(msg)
        self._pub_monsters.publish(arr)

    def _publish_stars(self):
        arr = StarArray()
        for s in self._stars:
            msg = StarMsg()
            msg.id = s.id
            msg.position.x = s.x
            msg.position.y = s.y
            msg.position.z = 0.0
            msg.collected = s.collected
            arr.stars.append(msg)
        self._pub_stars.publish(arr)

    def _publish_scan(self, now: Time):
        try:
            tf = self._tf_buf.lookup_transform(
                self._robot_frame, self._map_frame,
                rclpy.time.Time(), timeout=Duration(seconds=0.05)
            )
        except Exception:
            return

        scan = LaserScan()
        scan.header.stamp = now.to_msg()
        scan.header.frame_id = self._robot_frame
        scan.angle_min = _ANGLE_MIN
        scan.angle_max = _ANGLE_MAX
        scan.angle_increment = (_ANGLE_MAX - _ANGLE_MIN) / _NUM_RAYS
        scan.time_increment = 0.0
        scan.scan_time = 0.1
        scan.range_min = _RANGE_MIN
        scan.range_max = _RANGE_MAX

        ranges = [_RANGE_MAX] * _NUM_RAYS

        if not self._power_mode:
            t = tf.transform.translation
            r = tf.transform.rotation
            xx, yy, zz = r.x * r.x, r.y * r.y, r.z * r.z
            xy, wz = r.x * r.y, r.w * r.z
            r00 = 1.0 - 2.0 * (yy + zz)
            r01 = 2.0 * (xy - wz)
            r10 = 2.0 * (xy + wz)
            r11 = 1.0 - 2.0 * (xx + zz)
            for m in self._monsters:
                if m.state == 'dead':
                    continue
                cx = r00 * m.x + r01 * m.y + t.x
                cy = r10 * m.x + r11 * m.y + t.y
                self._mark_circle(ranges, cx, cy, m.radius)

        scan.ranges = ranges
        self._pub_scan.publish(scan)

    def _mark_circle(self, ranges: List[float],
                     cx: float, cy: float, radius: float):
        dist = math.hypot(cx, cy)
        if dist - radius > _RANGE_MAX or dist + radius < _RANGE_MIN:
            return
        angle_inc = (_ANGLE_MAX - _ANGLE_MIN) / _NUM_RAYS
        for i in range(_NUM_RAYS):
            angle = _ANGLE_MIN + i * angle_inc
            proj = cx * math.cos(angle) + cy * math.sin(angle)
            if proj <= 0.0:
                continue
            perp_sq = dist * dist - proj * proj
            r_sq = radius * radius
            if perp_sq > r_sq:
                continue
            hit = proj - math.sqrt(max(0.0, r_sq - perp_sq))
            if _RANGE_MIN <= hit < ranges[i]:
                ranges[i] = hit


def main(args=None):
    rclpy.init(args=args)
    node = MonsterManagerNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
