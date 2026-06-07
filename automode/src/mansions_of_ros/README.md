# Mansions of ROS — PacBot Escape

TurtleBot3가 Nav2로 자율주행하며 미로를 탈출하는 벤치마크 패키지.
몬스터를 피해 별을 획득하고, 파워모드에서 몬스터를 포획한 뒤 출구에 도달하면 클리어.

---

## 아키텍처

### 노드 구성

| 노드 | 역할 |
|------|------|
| `monster_manager` | 몬스터·별 스폰, `/game/virtual_scan` 발행 |
| `game_manager` | FSM 제어, Nav2 goal 전송 (BasicNavigator) |
| `collision_monitor` | TF 기반 거리 판정, 이벤트 발행 |
| `viz_node` | RViz MarkerArray 시각화 |
| `benchmark_recorder` | 회차 측정·기록 (`benchmark_results/runs.csv`) |

### FSM 상태

```
idle → navigating → power_mode → exit_active → mission_complete
```

- `idle`: 게임 시작 전 대기 (`/game/start` 호출로 전환)
- `navigating`: 별을 향해 자율주행 (몬스터 = costmap 장애물)
- `power_mode`: 별 획득 후 진입, 몬스터 포획 가능 (파워 지속 = 0, 게임 종료까지 무제한)
- `exit_active`: 몬스터 전부 포획 후 출구 활성화
- `mission_complete`: 출구 도달 → 클리어

### 주요 토픽 / 서비스

| 이름 | 타입 | 설명 |
|------|------|------|
| `/game/state` | `game_msgs/GameState` | FSM 상태·점수·경과시간 (10Hz) |
| `/game/monsters` | `game_msgs/MonsterArray` | 몬스터 위치·상태 (10Hz) |
| `/game/stars` | `game_msgs/StarArray` | 별 위치 (10Hz) |
| `/game/virtual_scan` | `sensor_msgs/LaserScan` | Nav2 costmap 주입용 가상 LiDAR (10Hz) |
| `/game/event` | `std_msgs/String` | `STAR_COLLECTED`, `MONSTER_CAPTURED`, `EXIT_REACHED` |
| `/game/start` | `std_srvs/Trigger` | 게임 시작 |
| `/game/reset` | `std_srvs/Trigger` | 게임 리셋 |

> 인터페이스 전체 목록: `docs/interface-contract.md`

---

## 빌드

```bash
cd ~/turtlebot3_ws
source /opt/ros/humble/setup.bash

# custom messages 먼저
colcon build --symlink-install --packages-select game_msgs
source install/setup.bash

# 게임 패키지
colcon build --symlink-install --packages-select mansions_of_ros
source install/setup.bash
```

---

## 실행

### 전체 시스템 한 번에 (권장)

```bash
source ~/turtlebot3_ws/install/setup.bash
ros2 launch mansions_of_ros full_system.launch.py
```

주요 인자:

| 인자 | 기본값 | 설명 |
|------|--------|------|
| `seed` | `42` | 스폰 시드 (동일 seed = 동일 배치) |
| `open_rviz` | `true` | RViz2 실행 여부 |
| `spawn_x/y` | BFS 자동 | 로봇 스폰 좌표 (미지정 시 맵 기하 중앙 BFS 계산) |

### 게임 시작

```bash
ros2 service call /game/start std_srvs/srv/Trigger {}
```

### 수동 분리 실행

분리 실행이 필요한 경우 [SKILL.md](.claude/skills/run-mansions-of-ros/SKILL.md) 참조.
초기 위치(initialpose)는 `full_system.launch.py`가 맵 메타에서 자동 계산하므로 하드코딩하지 않는다.

---

## 파라미터 조정

`src/mansions_of_ros/config/mansions_params.yaml` 수정 후 노드 재시작만으로 반영 (`--symlink-install`).

| 파라미터 | 기본값 | 설명 |
|---------|--------|------|
| `monster_manager.total_monsters` | `2` | 스폰 수 = 클리어 조건 |
| `monster_manager.seed` | `42` | 스폰 시드 (0 = 비고정) |
| `mansions_game.power_mode_duration` | `0` | 파워모드 지속(초). 0 = 게임 종료까지 무제한 |
| `mansions_game.capture_radius` | `0.4m` | 몬스터 포획 판정 거리 |
| `mansions_game.star_collect_radius` | `0.35m` | 별 획득 판정 거리 |
| `mansions_game.exit_reach_radius` | `0.6m` | 출구 도달 판정 거리 |
| `game_manager.amcl_convergence_check` | `false` | `true`로 설정 시 AMCL 수렴 후에만 게임 시작 허용 |

---

## 벤치마크

회차 결과는 `benchmark_results/runs.csv`에 자동 기록. 스키마: `docs/benchmark-metrics.md`.

```bash
# 스모크 테스트 (노드 기동·토픽·서비스 인터페이스 검증)
bash .claude/skills/run-mansions-of-ros/smoke.sh
```

---

## Navigation 교체

`/navigate_to_pose` 액션 서버(`nav2_msgs/action/NavigateToPose`)가 교체 지점.
Nav2 대신 자신의 액션 서버를 올리면 `game_manager` 코드 변경 없이 navigation 스택을 교체할 수 있다.
세부 계약: `docs/nav-interface.md`.
