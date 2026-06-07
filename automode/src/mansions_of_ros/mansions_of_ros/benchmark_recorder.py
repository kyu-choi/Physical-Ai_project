"""
벤치마크 회차 기록 노드 (T1, T11, T12, T13).

/game/state 와 /game/event 를 구독하고, TF로 이동거리를 적산한다.
게임 종료(mission_complete / failed) 또는 중단(reset → idle) 시
benchmark_results/runs.csv 에 1행을 append 한다.

T11: elapsed_from_star_s 컬럼 추가.
     별 획득(_star_collected) 이후에만 path_length_m / stuck_events /
     recovery_count 적산.
     /benchmark/start_timer 서비스(std_srvs/Trigger) 신설.

T12: nav_params_yaml 파라미터로 burger.yaml 경로 수신.
     초기화 시 planner_plugin / controller_plugin / nav_params_hash(MD5 앞 8자리) 추출.
     runs.csv 헤더에 3개 컬럼 추가.

T13: _flush() 내 _classify_failure() 호출.
     runs.csv 에 failed_reason 컬럼 추가.
"""
import csv
import hashlib
import math
import os
from datetime import datetime

import rclpy
import rclpy.duration
import rclpy.time
import tf2_ros
import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node
from std_msgs.msg import String
from std_srvs.srv import Trigger

from game_msgs.msg import GameState

_TERMINAL = {'mission_complete', 'failed'}
_ACTIVE = {'navigating', 'power_mode', 'exit_active'}

_STUCK_WINDOW_S = 5.0       # 이 시간 동안 이동 없으면 끼임으로 판정
_STUCK_DIST_THRESH = 0.10   # 끼임 판정 이동거리 임계값 (m)
_STUCK_COOLDOWN_S = 10.0    # 연속 중복 카운팅 방지 쿨다운

_CSV_HEADER = [
    'run_id', 'timestamp', 'map_name', 'seed', 'result',
    'total_elapsed_s', 'time_to_star_s', 'elapsed_from_star_s',
    'monsters_total', 'monsters_captured', 'exit_reached',
    'path_length_m',
    'nav_goal_attempts', 'nav_goal_failures', 'stuck_events', 'recovery_count',
    'planner_plugin', 'controller_plugin', 'nav_params_hash',
    'failed_reason',
    'notes',
]


def _extract_nav_snapshot(nav_yaml_path: str) -> tuple[str, str, str]:
    """burger.yaml 에서 planner_plugin, controller_plugin, nav_params_hash 추출.

    파일이 없거나 파싱 실패 시 빈 문자열을 반환한다.
    """
    if not nav_yaml_path or not os.path.isfile(nav_yaml_path):
        return '', '', ''
    try:
        with open(nav_yaml_path, 'rb') as f:
            raw = f.read()
        cfg = yaml.safe_load(raw)

        planner_plugin = ''
        controller_plugin = ''

        # planner: planner_server.ros__parameters.planner_plugins: ["GridBased"]
        #          planner_server.ros__parameters.GridBased.plugin: "..."
        ps = (cfg.get('planner_server') or {}).get('ros__parameters', {})
        planner_names = ps.get('planner_plugins', [])
        if planner_names:
            planner_plugin = (ps.get(planner_names[0]) or {}).get('plugin', '')

        # controller: controller_server.ros__parameters.controller_plugins: ["FollowPath"]
        #             controller_server.ros__parameters.FollowPath.plugin: "..."
        cs = (cfg.get('controller_server') or {}).get('ros__parameters', {})
        controller_names = cs.get('controller_plugins', [])
        if controller_names:
            controller_plugin = (cs.get(controller_names[0]) or {}).get('plugin', '')

        nav_params_hash = hashlib.md5(raw).hexdigest()[:8]
        return planner_plugin, controller_plugin, nav_params_hash
    except Exception:
        return '', '', ''


class BenchmarkRecorderNode(Node):
    def __init__(self):
        super().__init__('benchmark_recorder')

        pkg_share = get_package_share_directory('mansions_of_ros')
        params_path = os.path.join(pkg_share, 'config', 'mansions_params.yaml')
        with open(params_path) as f:
            cfg = yaml.safe_load(f)

        g = cfg['mansions_game']
        mm = cfg.get('monster_manager', {})

        self._map_frame: str = g['map_frame']
        self._robot_frame: str = g['robot_frame']
        self._monsters_total: int = int(mm.get('total_monsters', 2))
        _yaml_seed = int(mm.get('seed', 0))
        self.declare_parameter('seed', _yaml_seed)
        self._seed: int = int(self.get_parameter('seed').value)
        self.declare_parameter('map_yaml', mm.get('map_yaml', ''))
        map_yaml: str = self.get_parameter('map_yaml').get_parameter_value().string_value
        self._map_name: str = os.path.splitext(os.path.basename(map_yaml))[0] or 'unknown'

        # T12: burger.yaml 경로 파라미터
        self.declare_parameter('nav_params_yaml', '')
        nav_params_yaml: str = self.get_parameter('nav_params_yaml').get_parameter_value().string_value
        self._planner_plugin, self._controller_plugin, self._nav_params_hash = \
            _extract_nav_snapshot(nav_params_yaml)
        if nav_params_yaml:
            self.get_logger().info(
                f'nav snapshot: planner={self._planner_plugin} '
                f'controller={self._controller_plugin} '
                f'hash={self._nav_params_hash}'
            )

        # workspace root: install/mansions_of_ros/share/mansions_of_ros → 4 levels up
        ws_root = pkg_share
        for _ in range(4):
            ws_root = os.path.dirname(ws_root)
        self._csv_path = os.path.join(ws_root, 'benchmark_results', 'runs.csv')

        # 내부 회차 상태
        self._rec_state = 'idle'   # idle | running | flushed
        self._prev_status = 'idle'
        self._start_time: datetime | None = None
        self._last_elapsed: float = 0.0
        self._path_length: float = 0.0
        self._prev_pos: tuple[float, float] | None = None
        self._monsters_captured: int = 0
        self._exit_reached: bool = False
        self._time_to_star: float | None = None
        self._tf_warn_clock: float = 0.0
        self._nav_goal_attempts: int = 0
        self._nav_goal_failures: int = 0
        self._stuck_events: int = 0
        self._recovery_count: int = 0
        self._pos_history: list = []   # [(time_s, x, y)]
        self._stuck_cooldown_until: float = 0.0
        # T11: 별 획득 플래그 — True 이후에만 path/stuck/recovery 적산
        self._star_collected: bool = False

        # TF
        self._tf_buf = tf2_ros.Buffer()
        self._tf_listener = tf2_ros.TransformListener(self._tf_buf, self)

        # 구독
        self.create_subscription(GameState, '/game/state', self._on_state, 10)
        self.create_subscription(String, '/game/event', self._on_event, 10)

        # T11: /benchmark/start_timer 서비스 — 외부에서 타이머 시작 트리거 가능
        self.create_service(Trigger, '/benchmark/start_timer', self._on_start_timer)

        # 10Hz 타이머 (TF 적산)
        self.create_timer(0.1, self._on_timer)

        self.get_logger().info(
            f'BenchmarkRecorderNode 시작 — CSV: {self._csv_path}'
        )

    # ── 콜백 ──────────────────────────────────────────────────────────

    def _on_state(self, msg: GameState):
        status = msg.status
        self._last_elapsed = msg.elapsed_time

        prev = self._prev_status
        self._prev_status = status

        if prev == status:
            return

        # idle → navigating: 회차 시작
        if prev == 'idle' and status == 'navigating':
            if self._rec_state == 'idle':
                self._start_run()

        # 종료 전이
        elif status in _TERMINAL:
            if self._rec_state == 'running':
                result = 'success' if status == 'mission_complete' else 'failed'
                self._flush(result, self._last_elapsed)

        # reset → idle: 진행 중 중단
        elif status == 'idle':
            if self._rec_state == 'running':
                self._flush('aborted', self._last_elapsed)
            elif self._rec_state == 'flushed':
                self._rec_state = 'idle'

    def _on_event(self, msg: String):
        if self._rec_state != 'running':
            return
        ev = msg.data
        if ev.startswith('STAR_COLLECTED:') and self._time_to_star is None:
            self._time_to_star = self._last_elapsed
            # T11: 별 획득 시점부터 path/stuck/recovery 적산 시작
            self._star_collected = True
            self._prev_pos = None   # 직전 위치 초기화(별 획득 전 이동거리 제외)
            self._pos_history = []
        elif ev.startswith('MONSTER_CAPTURED:'):
            self._monsters_captured += 1
        elif ev == 'EXIT_REACHED':
            self._exit_reached = True
        elif ev == 'NAV_GOAL_ATTEMPT':
            self._nav_goal_attempts += 1
        elif ev == 'NAV_GOAL_FAILED':
            self._nav_goal_failures += 1
        elif ev == 'NAV_RECOVERY':
            # T11: 별 획득 이후에만 recovery_count 적산
            if self._star_collected:
                self._recovery_count += 1

    def _on_timer(self):
        if self._rec_state != 'running':
            return
        if self._prev_status not in _ACTIVE:
            return
        pos = self._get_robot_pos()
        if pos is None:
            return

        # T11: 별 획득 이후에만 path_length / stuck_events 적산
        if not self._star_collected:
            return

        if self._prev_pos is not None:
            dx = pos[0] - self._prev_pos[0]
            dy = pos[1] - self._prev_pos[1]
            self._path_length += math.hypot(dx, dy)
        self._prev_pos = pos

        # T6: stuck 감지 — 위치 히스토리 관리
        now_s = self.get_clock().now().nanoseconds * 1e-9
        self._pos_history.append((now_s, pos[0], pos[1]))
        cutoff = now_s - _STUCK_WINDOW_S
        while self._pos_history and self._pos_history[0][0] < cutoff:
            self._pos_history.pop(0)

        # 윈도우가 충분히 채워졌고 쿨다운이 지났을 때만 판정
        if (len(self._pos_history) >= 2 and
                now_s >= self._stuck_cooldown_until and
                now_s - self._pos_history[0][0] >= _STUCK_WINDOW_S * 0.9):
            window_dist = sum(
                math.hypot(
                    self._pos_history[i][1] - self._pos_history[i - 1][1],
                    self._pos_history[i][2] - self._pos_history[i - 1][2],
                )
                for i in range(1, len(self._pos_history))
            )
            if window_dist < _STUCK_DIST_THRESH:
                self._stuck_events += 1
                self._stuck_cooldown_until = now_s + _STUCK_COOLDOWN_S
                self.get_logger().warn(
                    f'끼임 감지! #{self._stuck_events} '
                    f'(이동 {window_dist:.3f}m < {_STUCK_DIST_THRESH}m '
                    f'in {_STUCK_WINDOW_S}s)'
                )

    def _on_start_timer(self, _req, response: Trigger.Response):
        """T11: 외부에서 타이머 시작 트리거. 이미 running 상태면 무시."""
        if self._rec_state == 'idle':
            self._start_run()
            response.success = True
            response.message = '회차 기록 시작'
        elif self._rec_state == 'running':
            response.success = False
            response.message = '이미 기록 중'
        else:
            response.success = False
            response.message = f'기록 불가 상태: {self._rec_state}'
        return response

    # ── 내부 헬퍼 ─────────────────────────────────────────────────────

    def _start_run(self):
        self._rec_state = 'running'
        self._start_time = datetime.now()
        self._path_length = 0.0
        self._prev_pos = None
        self._monsters_captured = 0
        self._exit_reached = False
        self._time_to_star = None
        self._nav_goal_attempts = 0
        self._nav_goal_failures = 0
        self._stuck_events = 0
        self._recovery_count = 0
        self._pos_history = []
        self._stuck_cooldown_until = 0.0
        self._star_collected = False  # T11
        self.get_logger().info('회차 기록 시작')

    def _classify_failure(self, result: str) -> str:
        """T13: 실패 원인 분류."""
        if result == 'success':
            return ''
        if result == 'aborted':
            return 'aborted'
        if self._stuck_events > 0 and self._recovery_count >= 3:
            return 'nav_stuck'
        if self._nav_goal_failures >= 3:
            return 'nav_goal_exhausted'
        return ''

    def _flush(self, result: str, elapsed: float):
        self._rec_state = 'flushed'
        ts = self._start_time or datetime.now()
        run_id = f"{ts.strftime('%Y%m%d_%H%M%S')}_{self._seed}"

        elapsed_from_star = (
            round(elapsed - self._time_to_star, 3)
            if self._time_to_star is not None else ''
        )

        row = {
            'run_id': run_id,
            'timestamp': ts.isoformat(),
            'map_name': self._map_name,
            'seed': self._seed,
            'result': result,
            'total_elapsed_s': round(elapsed, 3),
            'time_to_star_s': round(self._time_to_star, 3) if self._time_to_star is not None else '',
            'elapsed_from_star_s': elapsed_from_star,
            'monsters_total': self._monsters_total,
            'monsters_captured': self._monsters_captured,
            'exit_reached': self._exit_reached,
            'path_length_m': round(self._path_length, 3),
            'nav_goal_attempts': self._nav_goal_attempts,
            'nav_goal_failures': self._nav_goal_failures,
            'stuck_events': self._stuck_events,
            'recovery_count': self._recovery_count,
            'planner_plugin': self._planner_plugin,
            'controller_plugin': self._controller_plugin,
            'nav_params_hash': self._nav_params_hash,
            'failed_reason': self._classify_failure(result),
            'notes': '',
        }
        self._write_csv(row)
        self.get_logger().info(
            f'회차 기록 완료: {run_id} result={result} '
            f'elapsed={elapsed:.1f}s path={self._path_length:.1f}m '
            f'star_t={self._time_to_star}'
        )

    def _write_csv(self, row: dict):
        try:
            os.makedirs(os.path.dirname(self._csv_path), exist_ok=True)
            new_file = not os.path.isfile(self._csv_path)
            with open(self._csv_path, 'a', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=_CSV_HEADER)
                if new_file:
                    writer.writeheader()
                writer.writerow(row)
        except OSError as e:
            self.get_logger().error(f'CSV 기록 실패: {e}')

    def _get_robot_pos(self):
        try:
            tf = self._tf_buf.lookup_transform(
                self._map_frame, self._robot_frame,
                rclpy.time.Time(),
                timeout=rclpy.duration.Duration(seconds=0.05),
            )
            return tf.transform.translation.x, tf.transform.translation.y
        except Exception:
            now = self.get_clock().now().nanoseconds * 1e-9
            if now - self._tf_warn_clock > 1.0:
                self.get_logger().warn('TF lookup 실패 — 이 틱 path 적산 스킵')
                self._tf_warn_clock = now
            return None


def main(args=None):
    rclpy.init(args=args)
    node = BenchmarkRecorderNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
