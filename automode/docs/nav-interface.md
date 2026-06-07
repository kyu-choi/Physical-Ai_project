# Navigation 교체 인터페이스 — mansions_of_ros (T8)

> **확정 설계 결정 (PLAN T8).**
> 이 문서는 `CLAUDE.md` "확정 설계 결정"의 세부 근거이며, 교체 방법과 계약을 명시한다.

---

## 1. 결정 요약

| 항목 | 결정 |
|---|---|
| 측정 대상 | **교체 가능한 사용자 navigation 스택** |
| 교체 지점 | ROS2 action server `/navigate_to_pose` (nav2_msgs/action/NavigateToPose) |
| 기본 구현 | Nav2 BehaviorTree (`navigate_to_pose` 트리) |
| game_manager 결합도 | BasicNavigator를 통해 액션 서버만 호출 — Nav2 내부 구조 미노출 |

벤치마크는 **어떤 navigation 스택이든 `/navigate_to_pose` 액션 서버를 구현하면** 동작한다.
Nav2는 기본 구현으로 포함되며, 사용자가 자신의 알고리즘으로 교체해 비교할 수 있다.

---

## 2. 왜 `/navigate_to_pose` 액션인가

### 현재 구조

```
game_manager
  └── BasicNavigator.goToPose(PoseStamped)
        └── /navigate_to_pose  ←─── 교체 지점 (action server)
              └── [Nav2 BehaviorTree]
                    └── /cmd_vel → TurtleBot3
```

`BasicNavigator`는 `nav2_simple_commander`의 편의 wrapper로, 내부적으로
`navigate_to_pose` 액션 클라이언트를 사용한다.
game_manager는 **액션 인터페이스 너머를 알 필요가 없다** — 이것이 교체 지점이다.

### 결정 근거

1. **표준 인터페이스**: `nav2_msgs/action/NavigateToPose`는 ROS2 navigation 생태계의
   사실상 표준이다. 사용자 스택이 이를 구현하면 game_manager 코드 변경 없이 교체된다.

2. **코드 변경 최소화**: game_manager의 BasicNavigator 사용 코드를 건드리지 않아도 된다.
   Nav2 실행 여부만 바꾸면 된다.

3. **goal 결과·recovery 피드백 포함**: 액션 프로토콜이 goal SUCCEEDED/FAILED/CANCELED,
   피드백(recovery count)을 이미 정의하고 있어 T5·T6의 계측이 그대로 유지된다.

---

## 3. 교체 방법 (사용자 가이드)

### 3-1. 최소 구현 (Python 예시)

```python
import rclpy
from rclpy.action import ActionServer
from nav2_msgs.action import NavigateToPose

class MyNavigator(rclpy.node.Node):
    def __init__(self):
        super().__init__('my_navigator')
        self._server = ActionServer(
            self, NavigateToPose, 'navigate_to_pose',
            self._execute
        )

    async def _execute(self, goal_handle):
        target = goal_handle.request.pose  # geometry_msgs/PoseStamped
        # ── 여기에 자신의 navigation 로직 구현 ──────────────
        # target.pose.position.x / .y 를 향해 이동
        # /cmd_vel 발행 또는 자신의 모션 플래너 호출
        # ─────────────────────────────────────────────────────
        goal_handle.succeed()
        return NavigateToPose.Result()
```

Nav2를 실행하지 않고 위 노드를 `/navigate_to_pose` 서버로 올리면
game_manager가 이 노드에 goal을 전송한다.

### 3-2. Nav2 비활성화

전체 시스템 실행에서 터미널 #2(Nav2 launch)를 생략하고 직접 구현한
`/navigate_to_pose` 액션 서버를 기동한다.

```bash
# Nav2 없이 내 navigation 노드 실행
ros2 run my_nav_pkg my_navigator_node
```

### 3-3. `/cmd_vel` 직접 제어 (하위 교체 지점)

Navigation 알고리즘을 `/cmd_vel` 수준에서 구현하는 경우에도,
`/navigate_to_pose` 액션 서버 wrapper를 씌워 goal success/failure를
game_manager에 정확히 전달해야 한다.
직접 `/cmd_vel`만 발행하고 액션 결과를 생략하면
T5(goal 결과 처리)·T6(stuck 감지) 계측이 동작하지 않는다.

---

## 4. 계측 유지 계약

사용자 `/navigate_to_pose` 구현이 지켜야 할 계약:

| 항목 | 요구사항 |
|---|---|
| goal accept | 목표 수신 후 즉시 accept (game_manager는 blocking 대기 없음) |
| SUCCEEDED | 로봇이 목표 근처 도달(collision_monitor가 이벤트 발행)하면 succeed |
| FAILED | 복구 불가 시 abort/fail — game_manager가 재시도 로직 실행 |
| feedback.number_of_recoveries | recovery 발동 횟수를 feedback으로 발행 (T6 recovery_count 계측용) |
| CANCELED | game_manager가 reset 시 cancelTask() 호출 — 수락할 것 |

`feedback.number_of_recoveries` 미구현 시 `recovery_count` 컬럼은 0으로 기록되며
나머지 계측은 정상 동작한다.

---

## 5. Nav2 플러그인 교체 (T16)

`navigation2.launch.py`의 `params_file` 인자로 burger.yaml 경로를 교체하면
Nav2 플러그인을 코드 변경 없이 바꿀 수 있다.

```bash
# params_file 인자로 내 설정 파일 지정
ros2 launch turtlebot3_navigation2 navigation2.launch.py \
  use_sim_time:=True \
  map:=/path/to/maze_map.yaml \
  params_file:=/path/to/my_burger.yaml
```

### 5-1. Planner 교체

`burger.yaml`의 `planner_server` 섹션에서 `plugin` 값을 교체한다.

| 플러그인 | 키 | 특징 |
|---|---|---|
| `nav2_navfn_planner/NavfnPlanner` | `GridBased` | **기본값.** Dijkstra/A* 격자 탐색. 빠르고 안정적. |
| `nav2_smac_planner/SmacPlanner2D` | `GridBased` | 운동학 제약 고려 2D A*. SE2 공간 |
| `nav2_theta_star_planner/ThetaStarPlanner` | `GridBased` | Theta* 알고리즘. 직선 경로 최적화 |

```yaml
# my_burger.yaml 예시 — SmacPlanner2D 교체
planner_server:
  ros__parameters:
    expected_planner_frequency: 20.0
    use_sim_time: True
    planner_plugins: ["GridBased"]
    GridBased:
      plugin: "nav2_smac_planner/SmacPlanner2D"
      tolerance: 0.5
      use_astar: false
      allow_unknown: true
```

### 5-2. Controller 교체

`burger.yaml`의 `controller_server` 섹션에서 `plugin` 값을 교체한다.

| 플러그인 | 키 | 특징 |
|---|---|---|
| `dwb_core::DWBLocalPlanner` | `FollowPath` | **기본값.** DWA 기반 동적 창 제어 |
| `nav2_mppi_controller::MPPIController` | `FollowPath` | Model Predictive Path Integral. GPU 가속 가능, 장애물 회피 우수 |
| `nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController` | `FollowPath` | Pure Pursuit 개선판. 구현 단순, 경로 추종 안정적 |

```yaml
# my_burger.yaml 예시 — MPPIController 교체
controller_server:
  ros__parameters:
    controller_frequency: 10.0
    use_sim_time: True
    controller_plugins: ["FollowPath"]
    FollowPath:
      plugin: "nav2_mppi_controller::MPPIController"
      time_steps: 56
      model_dt: 0.05
      batch_size: 2000
      vx_std: 0.2
      vy_std: 0.0
      wz_std: 0.4
      vx_max: 0.26
      vx_min: -0.26
      wz_max: 1.82
```

### 5-3. Behavior Tree XML 교체

`bt_navigator` 섹션의 `default_bt_xml_filename`을 변경한다.

```yaml
# my_burger.yaml 예시 — BT XML 교체
bt_navigator:
  ros__parameters:
    use_sim_time: True
    # 기본값: navigate_w_replanning_and_recovery.xml
    # 단순 경로 추종 (recovery 없음):
    default_bt_xml_filename: "navigate_to_pose_w_replanning_and_goal_patience_and_recovery.xml"
```

BT XML 파일은 `/opt/ros/humble/share/nav2_bt_navigator/behavior_trees/`에 위치한다.

```bash
ls /opt/ros/humble/share/nav2_bt_navigator/behavior_trees/
```

### 5-4. benchmark_recorder와의 연동

T12에서 `benchmark_recorder`는 `nav_params_yaml` 파라미터로 지정된 파일에서
`planner_plugin`, `controller_plugin`, `nav_params_hash`를 추출해 runs.csv에 기록한다.

`params_file`을 교체하면 실험 결과에 해당 설정이 자동으로 태깅되므로
플러그인별 성능 비교가 runs.csv 한 파일로 추적된다.

```bash
# benchmark_recorder에도 동일한 yaml 경로 전달
ros2 launch mansions_of_ros game.launch.py \
  nav_params_yaml:=/path/to/my_burger.yaml
```

---

## 6. 향후 고려 사항 (비구속)

- **다중 알고리즘 비교**: `game.launch.py` 인자로 `nav_stack:=nav2|custom` 을 추가해
  런치 시점에 교체 가능하게 만들 수 있다 (T8 범위 밖, 필요 시 논의).
- **/navigate_through_poses**: 경유점 기반 알고리즘은 BasicNavigator의
  `followWaypoints()` 경로를 사용할 수 있다. game_manager는 현재 단일 goal만
  전송하므로 경유점 방식은 사용자 어댑터가 자체적으로 구현해야 한다.
