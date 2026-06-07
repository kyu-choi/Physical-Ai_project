"""
게임 매니저 노드 (Phase 3) — 자율주행 전용.

FSM: IDLE → NAVIGATING → POWER_MODE → EXIT_ACTIVE → MISSION_COMPLETE

토픽 발행:
  /game/state  (game_msgs/GameState) — 10 Hz
  /game/exit   (game_msgs/Exit)      — 상태 변경 시
  /game/event  (std_msgs/String)     — NAV_GOAL_ATTEMPT / NAV_GOAL_FAILED

서비스 제공:
  /game/start  (std_srvs/Trigger)
  /game/reset  (std_srvs/Trigger)

구독:
  /game/monsters  (game_msgs/MonsterArray)
  /game/event     (std_msgs/String)        — collision_monitor
"""

import functools
import math
import os
import threading

import rclpy
from gazebo_msgs.msg import EntityState
from gazebo_msgs.srv import SetEntityState
from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.duration import Duration
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String
from std_srvs.srv import Trigger
import tf2_ros
import yaml
from ament_index_python.packages import get_package_share_directory

from game_msgs.msg import GameState, MonsterArray, Exit, StarArray
from game_msgs.srv import CatchMonster


class GameManagerNode(Node):
    def __init__(self):
        super().__init__('game_manager')

        # ── YAML 설정 로드 ──────────────────────────────────────────────
        params_path = os.path.join(
            get_package_share_directory('mansions_of_ros'),
            'config', 'mansions_params.yaml'
        )
        with open(params_path) as f:
            cfg = yaml.safe_load(f)

        g = cfg['mansions_game']
        gm = cfg.get('game_manager', {})
        mm = cfg.get('monster_manager', {})

        self._map_frame = g['map_frame']
        self._robot_frame = g['robot_frame']
        self._power_duration = float(g.get('power_mode_duration', 10.0))

        self._score_per_kill = int(gm.get('score_per_kill', 100))
        # total_monsters SSOT: monster_manager 섹션 (spawn 수 = clear 조건)
        self._total_monsters = int(mm.get('total_monsters', 2))

        # T7: AMCL 수렴 게이팅
        self._amcl_check = bool(gm.get('amcl_convergence_check', False))
        self._amcl_xy_thresh = float(gm.get('amcl_xy_variance_threshold', 0.05))
        self._amcl_yaw_thresh = float(gm.get('amcl_yaw_variance_threshold', 0.1))
        self._amcl_converged = not self._amcl_check  # 게이팅 비활성 시 항상 통과

        self._star_coords: dict = {}
        self._stars_ready = False
        # exit 좌표: ROS 파라미터 우선 (launch 인자 exit_x/exit_y), YAML config 폴백
        _exit_cfg = cfg.get('exit', {'x': 0.0, 'y': 0.0})
        self.declare_parameter('exit_x', float(_exit_cfg.get('x', 0.0)))
        self.declare_parameter('exit_y', float(_exit_cfg.get('y', 0.0)))
        self._exit_coord = {
            'x': self.get_parameter('exit_x').value,
            'y': self.get_parameter('exit_y').value,
        }

        # T19: reset 시 로봇 위치 복원용 스폰 좌표 (actual_spawn_x/y로 교체됨)
        self.declare_parameter('robot_spawn_x', 9999.0)
        self.declare_parameter('robot_spawn_y', 9999.0)
        self._robot_spawn_x = self.get_parameter('robot_spawn_x').value
        self._robot_spawn_y = self.get_parameter('robot_spawn_y').value

        self._tf_warn_clock: float = 0.0  # TF 경고 throttle

        # ── 게임 상태 변수 ───────────────────────────────────────────────
        self._status = 'idle'
        self._kills = 0
        self._score = 0
        self._start_time = None
        self._power_until = None
        self._captured_ids: set = set()
        self._consumed_star_ids: set = set()
        self._exit_active = False

        self._live_monsters: dict = {}   # id → Monster msg

        # ── 스레드 락 (MultiThreadedExecutor 콜백 직렬화) ────────────────
        self._lock = threading.Lock()

        # ── 콜백 그룹 (executor 분리) ────────────────────────────────────
        # timer_group: state_loop (10Hz)
        # nav_check_group: nav2 활성화 폴링 (1Hz, 가끔 0.1s block)
        # srv_group: /game/start, /game/reset
        self._timer_group = MutuallyExclusiveCallbackGroup()
        self._nav_check_group = MutuallyExclusiveCallbackGroup()
        self._srv_group = MutuallyExclusiveCallbackGroup()

        # ── Nav2 ────────────────────────────────────────────────────────
        from nav2_simple_commander.robot_navigator import BasicNavigator
        self._navigator = BasicNavigator()
        self._nav2_ready = False
        self._pending_nav = None       # 'star' | 'monster' | 'exit'

        # T5: goal 결과 추적
        self._nav_active = False
        self._nav_retry_count = 0
        self._nav_max_retries = 2
        self._current_nav_target_type = None  # 'star' | 'monster' | 'exit'

        # T6: recovery 추적
        self._last_nav_recovery_count: int = 0

        self._nav2_check_timer = self.create_timer(
            1.0, self._check_nav2_ready,
            callback_group=self._nav_check_group,
        )

        # ── TF ──────────────────────────────────────────────────────────
        self._tf_buffer = tf2_ros.Buffer()
        self._tf_listener = tf2_ros.TransformListener(self._tf_buffer, self)

        # ── 발행자 ──────────────────────────────────────────────────────
        self._pub_state = self.create_publisher(GameState, '/game/state', 10)
        self._pub_exit = self.create_publisher(Exit, '/game/exit', 10)
        self._pub_event = self.create_publisher(String, '/game/event', 10)
        # T19: AMCL 리셋용 initialpose 발행자
        self._pub_initialpose = self.create_publisher(
            PoseWithCovarianceStamped, '/initialpose', 10
        )
        # initialpose 시퀀스 타이머 (연속 리셋 시 중복 방지를 위해 추적)
        self._initialpose_delay_timer = None   # 1.0s one-shot (텔레포트 완료 후 대기)
        self._initialpose_repeat_timer = None  # 0.2s × 5 반복 발행
        self._initialpose_count = 0
        self._initialpose_x = 9999.0
        self._initialpose_y = 9999.0

        # ── 구독자 ──────────────────────────────────────────────────────
        self.create_subscription(MonsterArray, '/game/monsters', self._on_monsters, 10)
        self.create_subscription(StarArray, '/game/stars', self._on_stars, 10)
        self.create_subscription(String, '/game/event', self._on_game_event, 10)

        # ── 서비스 서버 ─────────────────────────────────────────────────
        self.create_service(
            Trigger, '/game/start', self._srv_start,
            callback_group=self._srv_group,
        )
        self.create_service(
            Trigger, '/game/reset', self._srv_reset,
            callback_group=self._srv_group,
        )

        # ── 서비스 클라이언트 ────────────────────────────────────────────
        self._cli_kill = self.create_client(CatchMonster, '/game/kill_monster')
        # T19: Gazebo 로봇 텔레포트 서비스 (비동기, 실패 시 경고만)
        self._cli_gazebo_set_state = self.create_client(
            SetEntityState, '/gazebo/set_entity_state'
        )

        # T7: AMCL 수렴 구독 (게이팅 활성 시에만)
        if self._amcl_check:
            self.create_subscription(
                PoseWithCovarianceStamped, '/amcl_pose', self._on_amcl_pose, 10
            )
            self.get_logger().info(
                f'AMCL 수렴 게이팅 활성화 '
                f'(xy<{self._amcl_xy_thresh}m², yaw<{self._amcl_yaw_thresh}rad²)'
            )

        # goal_marker (출구 Gazebo 모델) 동기화 플래그
        self._gazebo_exit_synced = False

        # ── 주기 타이머 ─────────────────────────────────────────────────
        self.create_timer(0.1, self._state_loop, callback_group=self._timer_group)

        self.get_logger().info('GameManagerNode started (자율주행 전용)')

    # ================================================================ #
    #  구독 콜백
    # ================================================================ #

    def _on_monsters(self, msg: MonsterArray):
        with self._lock:
            self._live_monsters = {m.id: m for m in msg.monsters if m.state != 'dead'}

    def _on_stars(self, msg: StarArray):
        with self._lock:
            self._star_coords = {
                s.id: {'id': s.id, 'x': s.position.x, 'y': s.position.y}
                for s in msg.stars
            }
            self._stars_ready = True

    def _on_amcl_pose(self, msg):
        """T7: /amcl_pose 공분산으로 AMCL 수렴 여부를 판정한다."""
        if self._amcl_converged:
            return
        cov = msg.pose.covariance  # 6×6 행렬을 row-major 36개 요소로 표현
        xy_var = max(cov[0], cov[7])   # x, y 분산의 최댓값
        yaw_var = cov[35]              # yaw 분산
        if xy_var < self._amcl_xy_thresh and yaw_var < self._amcl_yaw_thresh:
            self._amcl_converged = True
            self.get_logger().info(
                f'AMCL 수렴 완료 — 게임 시작 가능 '
                f'(xy_var={xy_var:.4f}m², yaw_var={yaw_var:.4f}rad²)'
            )
        else:
            self.get_logger().debug(
                f'AMCL 수렴 대기 '
                f'(xy_var={xy_var:.4f}/{self._amcl_xy_thresh}, '
                f'yaw_var={yaw_var:.4f}/{self._amcl_yaw_thresh})'
            )

    def _on_game_event(self, msg: String):
        event = msg.data
        # NAV_GOAL_* 이벤트는 game_manager 자신이 발행—응답 불필요
        if event.startswith('NAV_GOAL_'):
            return

        with self._lock:
            if event.startswith('STAR_COLLECTED:'):
                sid = int(event.split(':')[1])
                if sid not in self._consumed_star_ids:
                    self._consumed_star_ids.add(sid)
                    self._enter_power_mode()

            elif event.startswith('MONSTER_CAPTURED:'):
                mid = int(event.split(':')[1])
                self._register_kill(mid)

            elif event == 'EXIT_REACHED':
                self._enter_complete()

    # ================================================================ #
    #  서비스 핸들러
    # ================================================================ #

    def _srv_start(self, request, response):
        with self._lock:
            if not self._amcl_converged:
                response.success = False
                response.message = (
                    'AMCL 미수렴: 로봇 위치 추정 완료 후 시작 가능합니다 '
                    '(/amcl_pose 수신 대기 중)'
                )
                self.get_logger().warn('게임 시작 거부: AMCL 미수렴')
                return response
            if self._status != 'idle':
                response.success = False
                response.message = f'게임이 이미 진행 중입니다 (status={self._status})'
                return response
            # T15: 몬스터·별 스폰 실패 시 시작 차단
            if not self._stars_ready or not self._star_coords:
                response.success = False
                response.message = '별 스폰 실패: 게임을 시작할 수 없습니다'
                self.get_logger().error('게임 시작 거부: 별 스폰 없음')
                return response
            if not self._live_monsters:
                response.success = False
                response.message = '몬스터 스폰 실패: 게임을 시작할 수 없습니다'
                self.get_logger().error('게임 시작 거부: 몬스터 스폰 없음')
                return response
            self._start_game()
        response.success = True
        response.message = '게임 시작'
        return response

    def _srv_reset(self, request, response):
        with self._lock:
            self._reset_game()
        response.success = True
        response.message = '게임 초기화 완료'
        return response

    # ================================================================ #
    #  FSM 전이  (모두 _lock 보유 상태에서 호출)
    # ================================================================ #

    def _start_game(self):
        self._start_time = self.get_clock().now()
        self._set_status('navigating')
        if self._nav2_ready:
            self._navigate_to_nearest_star()
        self.get_logger().info('게임 시작!')

    def _reset_game(self):
        try:
            self._navigator.cancelTask()
        except Exception:
            pass
        self._status = 'idle'
        self._kills = 0
        self._score = 0
        self._start_time = None
        self._power_until = None
        self._captured_ids.clear()
        self._consumed_star_ids.clear()
        self._exit_active = False
        self._star_coords = {}
        self._stars_ready = False
        self._nav_active = False
        self._nav_retry_count = 0
        self._current_nav_target_type = None
        self._pending_nav = None
        self._last_nav_recovery_count = 0

        # 원인2 수정: AMCL 수렴 플래그 리셋 (amcl_check 활성 시에만)
        if self._amcl_check:
            self._amcl_converged = False

        # 연속 리셋 시 진행 중인 initialpose 타이머 정리
        if self._initialpose_delay_timer is not None:
            self.destroy_timer(self._initialpose_delay_timer)
            self._initialpose_delay_timer = None
        if self._initialpose_repeat_timer is not None:
            self.destroy_timer(self._initialpose_repeat_timer)
            self._initialpose_repeat_timer = None

        self._publish_state()

        # T19: 스폰 좌표가 유효하면 Gazebo 텔레포트 + AMCL 리셋
        _SENTINEL = 9999.0
        if abs(self._robot_spawn_x - _SENTINEL) > 1.0:
            if self._cli_gazebo_set_state.service_is_ready():
                # 원인1 수정: 텔레포트 완료 콜백에서 1.0s 후 5회 발행
                self._teleport_robot(self._robot_spawn_x, self._robot_spawn_y)
            else:
                # Gazebo 없음 — 즉시 발행(폴백)
                self.get_logger().warn('Gazebo 서비스 없음 — initialpose 즉시 발행(폴백)')
                self._publish_initialpose(self._robot_spawn_x, self._robot_spawn_y)

        self.get_logger().info('게임 초기화 완료')

    def _teleport_robot(self, x: float, y: float):
        """Gazebo /gazebo/set_entity_state 로 burger 모델을 텔레포트한다 (비동기)."""
        if not self._cli_gazebo_set_state.service_is_ready():
            self.get_logger().warn('Gazebo set_entity_state 서비스 없음 — 텔레포트 건너뜀')
            return
        req = SetEntityState.Request()
        req.state = EntityState()
        req.state.name = 'burger'
        req.state.pose.position.x = float(x)
        req.state.pose.position.y = float(y)
        req.state.pose.orientation.w = 1.0
        req.state.reference_frame = 'world'
        future = self._cli_gazebo_set_state.call_async(req)
        future.add_done_callback(functools.partial(self._on_teleport_done, x=x, y=y))

    def _on_teleport_done(self, future, x: float, y: float):
        try:
            result = future.result()
            if not result.success:
                self.get_logger().warn(f'로봇 텔레포트 실패: {result.status_message}')
        except Exception as e:
            self.get_logger().warn(f'로봇 텔레포트 예외: {e}')

        # 연속 리셋으로 생긴 기존 타이머 정리
        if self._initialpose_delay_timer is not None:
            self.destroy_timer(self._initialpose_delay_timer)
            self._initialpose_delay_timer = None
        if self._initialpose_repeat_timer is not None:
            self.destroy_timer(self._initialpose_repeat_timer)
            self._initialpose_repeat_timer = None

        with self._lock:
            self._initialpose_x = x
            self._initialpose_y = y
            self._initialpose_count = 0

        self._initialpose_delay_timer = self.create_timer(
            1.0, self._start_initialpose_sequence
        )

    def _sync_gazebo_exit(self):
        """goal_marker Gazebo 모델을 출구 좌표로 이동한다 (10Hz 타이머에서 재시도)."""
        if not self._cli_gazebo_set_state.service_is_ready():
            return
        req = SetEntityState.Request()
        req.state = EntityState()
        req.state.name = 'goal_marker'
        req.state.pose.position.x = float(self._exit_coord['x'])
        req.state.pose.position.y = float(self._exit_coord['y'])
        req.state.pose.position.z = 0.0
        req.state.pose.orientation.w = 1.0
        req.state.reference_frame = 'world'
        future = self._cli_gazebo_set_state.call_async(req)
        future.add_done_callback(self._on_exit_teleport_done)
        self._gazebo_exit_synced = True

    def _on_exit_teleport_done(self, future):
        try:
            result = future.result()
            if not result.success:
                self.get_logger().warn(f'goal_marker 이동 실패: {result.status_message}')
                self._gazebo_exit_synced = False
        except Exception as e:
            self.get_logger().warn(f'goal_marker 이동 예외: {e}')
            self._gazebo_exit_synced = False

    def _start_initialpose_sequence(self):
        """텔레포트 완료 1.0초 후 호출 — 0.2초 간격 5회 발행 시퀀스 시작."""
        if self._initialpose_delay_timer is not None:
            self.destroy_timer(self._initialpose_delay_timer)
            self._initialpose_delay_timer = None
        with self._lock:
            self._initialpose_count = 0
        self._initialpose_repeat_timer = self.create_timer(
            0.2, self._publish_initialpose_tick
        )

    def _publish_initialpose_tick(self):
        """0.2초 간격 initialpose 발행 (5회 완료 시 자동 종료)."""
        with self._lock:
            count = self._initialpose_count
            if count >= 5:
                return
            x = self._initialpose_x
            y = self._initialpose_y
            self._initialpose_count += 1

        self._publish_initialpose(x, y)

        if count + 1 >= 5:
            timer = self._initialpose_repeat_timer
            self._initialpose_repeat_timer = None
            if timer is not None:
                self.destroy_timer(timer)

    def _publish_initialpose(self, x: float, y: float):
        """AMCL 리셋을 위해 /initialpose 를 1회 발행한다."""
        msg = PoseWithCovarianceStamped()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'map'
        msg.pose.pose.position.x = float(x)
        msg.pose.pose.position.y = float(y)
        msg.pose.pose.orientation.w = 1.0
        msg.pose.covariance[0] = 0.25
        msg.pose.covariance[7] = 0.25
        msg.pose.covariance[35] = 0.069
        self._pub_initialpose.publish(msg)
        self.get_logger().info(f'initialpose 발행: ({x:.3f}, {y:.3f})')

    def _enter_power_mode(self):
        # power_mode_duration=0: 게임 종료까지 무제한 유지 (단일 클럭 설계)
        if self._power_duration > 0:
            self._power_until = self.get_clock().now() + Duration(seconds=self._power_duration)
        else:
            self._power_until = None
        self._set_status('power_mode')
        self._pending_nav = 'monster'
        self.get_logger().info('POWER_MODE 진입')

    def _exit_power_mode(self):
        self._power_until = None
        remaining_stars = [s for sid, s in self._star_coords.items()
                           if sid not in self._consumed_star_ids]
        if remaining_stars:
            self._set_status('navigating')
            self._navigate_to_nearest_star()
        else:
            if self._killed_all():
                self._unlock_exit()
            else:
                self._set_status('navigating')
                self._navigate_to_nearest_monster()
        self.get_logger().info('POWER_MODE 종료')

    def _register_kill(self, mid: int):
        if mid in self._captured_ids:
            return
        self._captured_ids.add(mid)
        self._kills += 1
        self._score += self._score_per_kill
        self.get_logger().info(f'몬스터 {mid} 포획 ({self._kills}/{self._total_monsters})')
        req = CatchMonster.Request()
        req.monster_id = mid
        if self._cli_kill.service_is_ready():
            self._cli_kill.call_async(req)
        else:
            self.get_logger().warn(f'/game/kill_monster 서비스가 준비되지 않았습니다. 백그라운드 대기 후 요청을 전송합니다.')
            def send_kill_req():
                if self._cli_kill.wait_for_service(timeout_sec=5.0):
                    self._cli_kill.call_async(req)
                else:
                    self.get_logger().error(f'/game/kill_monster 서비스 연결 실패: 몬스터 {mid} 제거 불가')
            threading.Thread(target=send_kill_req, daemon=True).start()
        if self._killed_all():
            self._unlock_exit()
        elif self._status == 'power_mode':
            self._pending_nav = 'monster'

    def _unlock_exit(self):
        self._exit_active = True
        self._set_status('exit_active')
        self._publish_exit(active=True)
        self._pending_nav = 'exit'
        self.get_logger().info('출구 잠금 해제!')

    def _enter_complete(self):
        if self._status in ('mission_complete', 'failed'):
            return
        self._set_status('mission_complete')
        try:
            self._navigator.cancelTask()
        except Exception:
            pass
        self._nav_active = False
        self.get_logger().info('게임 클리어! (mission_complete)')

    def _enter_failed(self, reason: str):
        self._set_status('failed')
        try:
            self._navigator.cancelTask()
        except Exception:
            pass
        self._nav_active = False
        self.get_logger().info(f'게임 오버: {reason}')

    def _killed_all(self) -> bool:
        return self._kills >= self._total_monsters

    # ================================================================ #
    #  주기 루프 (10 Hz)
    # ================================================================ #

    def _state_loop(self):
        if not self._gazebo_exit_synced:
            self._sync_gazebo_exit()
        with self._lock:
            if self._status in ('idle', 'mission_complete', 'failed'):
                self._publish_state()
                return

            now = self.get_clock().now()

            if self._status == 'power_mode' and self._power_until is not None:
                if now >= self._power_until:
                    self._exit_power_mode()

            # T5: 진행 중인 Nav2 goal 결과 확인
            self._check_nav_result()

            # T6: Nav2 recovery 발생 감지
            self._check_nav_recovery()

            if self._pending_nav is not None and self._nav2_ready:
                pending = self._pending_nav
                self._pending_nav = None
                if pending == 'monster':
                    self._navigate_to_nearest_monster()
                elif pending == 'exit':
                    self._navigate_to_exit()
                elif pending == 'star':
                    self._navigate_to_nearest_star()

            self._publish_state()

    # ================================================================ #
    #  T5: Nav2 goal 결과 처리  (_lock 보유 상태에서 호출)
    # ================================================================ #

    def _check_nav_result(self):
        """진행 중인 Nav2 goal이 완료됐으면 결과를 처리한다 (non-blocking)."""
        if not self._nav_active or not self._nav2_ready:
            return
        try:
            if not self._navigator.isTaskComplete():
                return
        except Exception as e:
            self.get_logger().warn(f'isTaskComplete 오류: {e}')
            return

        self._nav_active = False
        target = self._current_nav_target_type

        try:
            from nav2_simple_commander.robot_navigator import TaskResult
            result = self._navigator.getResult()
        except Exception as e:
            self.get_logger().warn(f'getResult 오류: {e}')
            # 결과를 알 수 없을 때는 재시도
            self._pending_nav = target
            return

        if result == TaskResult.SUCCEEDED:
            self._nav_retry_count = 0
            self.get_logger().info(f'Nav2 goal 성공: {target}')
            # collision_monitor가 근접 이벤트를 발행하므로 추가 조치 불필요.
            # 단, goal 성공 후에도 이벤트가 오지 않으면 상태가 멈추므로
            # 현재 FSM 상태와 target이 일치하면 재시도 트리거를 예약한다.
            self._schedule_nav_if_stuck(target)

        elif result == TaskResult.CANCELED:
            # 의도적 취소 (reset/complete) — 재시도 없음
            self._nav_retry_count = 0
            self.get_logger().info(f'Nav2 goal 취소됨: {target}')

        else:  # FAILED (또는 UNKNOWN)
            self._nav_retry_count += 1
            self._pub_event.publish(String(data='NAV_GOAL_FAILED'))
            if self._nav_retry_count <= self._nav_max_retries:
                self.get_logger().warn(
                    f'Nav2 goal 실패: {target} → 재시도 '
                    f'{self._nav_retry_count}/{self._nav_max_retries}'
                )
                self._pending_nav = target
            else:
                self.get_logger().warn(
                    f'Nav2 goal 최대 재시도 초과 ({self._nav_max_retries}회): '
                    f'{target} → 다음 타깃 선택'
                )
                self._nav_retry_count = 0
                # 같은 타입으로 재설정: 내비 함수가 다음 최근접 타깃을 선택
                self._pending_nav = target

    def _check_nav_recovery(self):
        """BasicNavigator feedback에서 recovery behavior 발동을 감지해 이벤트를 발행."""
        if not self._nav_active:
            return
        try:
            fb = self._navigator.feedback
            if fb is None:
                return
            recoveries = fb.number_of_recoveries
            if recoveries > self._last_nav_recovery_count:
                new_count = recoveries - self._last_nav_recovery_count
                for _ in range(new_count):
                    self._pub_event.publish(String(data='NAV_RECOVERY'))
                self._last_nav_recovery_count = recoveries
        except Exception:
            pass

    def _schedule_nav_if_stuck(self, target: str):
        """goal SUCCEEDED 후 이벤트가 없으면 동일 타입 재탐색 예약.
        exit는 재시도 안 함 — collision_monitor의 EXIT_REACHED를 기다린다."""
        if target == 'star' and self._status == 'navigating':
            self._pending_nav = 'star'
        elif target == 'monster' and self._status == 'power_mode':
            self._pending_nav = 'monster'

    # ================================================================ #
    #  Nav2 헬퍼  (_lock 보유 상태에서 호출)
    # ================================================================ #

    def _check_nav2_ready(self):
        # _nav_check_group 콜백 (lock 없음 — _nav2_ready 만 건드림)
        if self._nav2_ready:
            return
        try:
            if not self._navigator.nav_to_pose_client.wait_for_server(timeout_sec=0.1):
                return
            self._nav2_ready = True
            self.destroy_timer(self._nav2_check_timer)
            self.get_logger().info('Nav2 활성화 확인')
            with self._lock:
                if self._status == 'navigating':
                    self._navigate_to_nearest_star()
        except Exception:
            pass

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
                self.get_logger().warn('TF lookup 실패 — 로봇 위치 불명, 첫 요소 선택으로 폴백')
                self._tf_warn_clock = now
            return None

    def _make_pose(self, x: float, y: float):
        from geometry_msgs.msg import PoseStamped
        pose = PoseStamped()
        pose.header.frame_id = self._map_frame
        pose.header.stamp = self.get_clock().now().to_msg()
        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)
        pose.pose.orientation.w = 1.0
        return pose

    def _send_nav_goal(self, x: float, y: float, target_type: str):
        """goToPose 전송 + goal 추적 상태 갱신 + ATTEMPT 이벤트 발행."""
        self._navigator.goToPose(self._make_pose(x, y))
        self._nav_active = True
        self._nav_retry_count = 0
        self._current_nav_target_type = target_type
        self._last_nav_recovery_count = 0
        self._pub_event.publish(String(data='NAV_GOAL_ATTEMPT'))

    def _navigate_to_nearest_star(self):
        if not self._nav2_ready or not self._stars_ready:
            self._pending_nav = 'star'
            return
        remaining = [s for sid, s in self._star_coords.items()
                     if sid not in self._consumed_star_ids]
        if not remaining:
            self.get_logger().warn('획득 가능한 별 없음 → 출구 이동')
            self._navigate_to_exit()
            return
        pos = self._get_robot_pos()
        if pos:
            rx, ry = pos
            star = min(remaining, key=lambda s: math.hypot(s['x'] - rx, s['y'] - ry))
        else:
            star = remaining[0]
        self.get_logger().info(f'별 {star["id"]} 이동: ({star["x"]}, {star["y"]})')
        self._send_nav_goal(star['x'], star['y'], 'star')

    def _navigate_to_nearest_monster(self):
        if not self._nav2_ready:
            return
        candidates = [m for mid, m in self._live_monsters.items()
                      if mid not in self._captured_ids]
        if not candidates:
            self._unlock_exit()
            return
        pos = self._get_robot_pos()
        if pos:
            rx, ry = pos
            m = min(candidates,
                    key=lambda x: math.hypot(x.position.x - rx, x.position.y - ry))
        else:
            m = candidates[0]
        self.get_logger().info(f'몬스터 {m.id} 이동: ({m.position.x:.2f}, {m.position.y:.2f})')
        self._send_nav_goal(m.position.x, m.position.y, 'monster')

    def _navigate_to_exit(self):
        if not self._nav2_ready:
            return
        x, y = self._exit_coord['x'], self._exit_coord['y']
        self.get_logger().info(f'출구 이동: ({x}, {y})')
        self._send_nav_goal(x, y, 'exit')

    # ================================================================ #
    #  발행 헬퍼
    # ================================================================ #

    def _set_status(self, status: str):
        self._status = status
        self._publish_state()
        self.get_logger().info(f'상태 → {status}')

    def _publish_state(self):
        now = self.get_clock().now()
        elapsed = 0.0
        if self._start_time is not None:
            elapsed = (now - self._start_time).nanoseconds / 1e9

        msg = GameState()
        msg.status = self._status
        msg.score = self._score
        msg.kills = self._kills
        msg.elapsed_time = elapsed
        msg.time_limit = 0.0
        msg.exit_active = self._exit_active
        msg.power_mode = (self._status == 'power_mode')
        self._pub_state.publish(msg)

    def _publish_exit(self, active: bool):
        msg = Exit()
        msg.position.x = float(self._exit_coord['x'])
        msg.position.y = float(self._exit_coord['y'])
        msg.position.z = 0.0
        msg.active = active
        msg.arrow_yaw = 0.0
        self._pub_exit.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = GameManagerNode()
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown()
