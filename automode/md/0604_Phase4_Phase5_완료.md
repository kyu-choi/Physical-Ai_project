# Phase 4 + Phase 5 완료 — `collision_monitor` · `gate_node` · `viz_node` 구현

> **완료일**: 2026-06-04  
> **구현 Phase**: Phase 4 (충돌 판정 + 게이트), Phase 5 (시각화)  
> **소요 작업**: 파일 4개 생성/수정, 빌드 확인

---

## 개요

Phase 4는 **"게임이 실제로 작동하는지"** 를 담당한다.  
게임 매니저(FSM)와 몬스터 매니저가 존재해도, 로봇이 몬스터/별/출구에 닿았을 때 이벤트를 발행하는 노드가 없으면 상태 전환이 일어나지 않는다.  
`collision_monitor`가 바로 그 감지기다.

Phase 5의 `viz_node`는 단순 시각화에서 끝나지 않고, **충돌 판정 반경을 반투명 디스크로 표시**한다.  
개발 중에 "왜 여기서 FROZEN이 안 트리거되지?" 혹은 "왜 여기서 트리거됐지?"를 RViz2에서 즉시 확인할 수 있다.

---

## 생성/수정 파일

| 파일 | 변경 내용 |
|---|---|
| `mansions_of_ros/collision_monitor.py` | 신규 생성 (Phase 4) |
| `mansions_of_ros/gate_node.py` | 신규 생성 (Phase 4) |
| `mansions_of_ros/viz_node.py` | 신규 생성 (Phase 5) |
| `setup.py` | entry_point 3개 추가 |

---

## 전체 노드 데이터 흐름

```
                          mansions_params.yaml
                          (반경 설정값 로드)
                                │
            ┌───────────────────┼───────────────────────┐
            ▼                   ▼                       ▼
    monster_manager       game_manager           collision_monitor
         │                    │  ▲                    ▲  │
         │ /game/monsters      │  │ /game/event        │  │
         └───────────────────▶│  └────────────────────┘  │
                              │                           │
         /game/monsters ──────┼───────────────────────▶(거리판정)
         /game/state   ◀──────┘                       ▲
                  │                                   │
                  ├──────────────────────────────────▶ TF
                  │                                 (map→base_footprint)
                  ▼
              viz_node
                  │
                  ▼
     /visualization_marker_array
                  │
                  ▼
              RViz2

    (수동 모드 전용)
    teleop ──▶ /cmd_vel_raw ──▶ gate_node ──▶ /cmd_vel ──▶ 로봇
                                    ▲
                              /game/state 구독
                              (frozen이면 차단)
```

---

## Phase 4 — `collision_monitor`

### 왜 mansions_supervisor.py를 교체했는가

| 항목 | 기존 (`mansions_supervisor`) | 변경 후 (`collision_monitor`) |
|---|---|---|
| 몬스터 위치 | YAML 직접 파일 파싱 | `/game/monsters` (MonsterArray) 구독 |
| 게임 상태 입력 | `/game_state` (String) | `/game/state` (GameState) |
| 이벤트 출력 | `/game_event` (String) | `/game/event` (String) |
| 수동 모드 충돌 | `ROBOT_EATEN` 발행 | `FROZEN` 발행 (game_manager 명세) |
| 몬스터 이동 추적 | 불가 (고정 좌표) | 실시간 위치 반영 |

기존 코드에서 가장 큰 문제는 **몬스터 위치를 YAML에서만 읽는다는 것**이다.  
수동 모드에서 monster_manager가 몬스터를 맵 위에서 움직이는데, supervisor는 그 사실을 모르고 초기 YAML 좌표만 기억한다. 충돌 판정이 현실과 전혀 맞지 않는 상황이 된다.

### 발행 이벤트 표

| 이벤트 문자열 | 발생 조건 | 모드 |
|---|---|---|
| `FROZEN` | 로봇 ↔ 몬스터 < `capture_radius` (0.4m) | 수동 (running 중) |
| `STAR_COLLECTED:0` | 로봇 ↔ 별 < `star_collect_radius` (0.35m) | 테스트 |
| `MONSTER_CAPTURED:0` | 로봇 ↔ 몬스터 < `capture_radius` (power_mode 중) | 테스트 |
| `EXIT_REACHED` | 로봇 ↔ 출구 < `exit_reach_radius` (0.4m) (exit_active 중) | 공통 |

### 핵심 구현: 게임 리셋 감지

```python
def _on_state(self, msg: GameState):
    # 이전 상태가 idle이 아니었는데 idle로 바뀐 경우 = 리셋
    if self._prev_status != 'idle' and msg.status == 'idle':
        self._consumed_stars.clear()
        self._captured_monsters.clear()
        self._exit_fired = False
```

> **왜 필요한가?** collision_monitor는 "이미 소비된" 별과 "이미 포획된" 몬스터를 로컬 집합으로 추적한다.  
> 게임 리셋 시 game_manager가 내부 상태를 초기화하는데, collision_monitor가 이를 모르면 두 번째 게임에서 별에 닿아도 이벤트가 발행되지 않는다.

### 핵심 구현: FROZEN 중복 방지

```python
if mode == 'manual' and status == 'running':
    if d < self._capture_radius:
        self._fire('FROZEN')
        break  # 한 프레임에 하나만 처리
```

`break`가 있어야 하는 이유: 10 Hz 타이머마다 모든 몬스터를 순회한다.  
두 몬스터가 동시에 반경 안에 있으면 같은 프레임에 `FROZEN`이 2번 발행된다.  
game_manager는 `frozen` 상태에서 `FROZEN` 이벤트를 무시하지만(FSM 방어 로직), 불필요한 이벤트 폭탄을 줄이기 위해 첫 충돌만 처리한다.

---

## Phase 4 — `gate_node` (수동 모드 전용)

```
일반 상태:  teleop → /cmd_vel_raw → gate_node → /cmd_vel → 로봇 (이동)
FROZEN 상태: teleop → /cmd_vel_raw → gate_node → Twist(0,0,0) → 로봇 (정지)
```

### 핵심 구현: 전환 즉시 정지

```python
def _on_state(self, msg: GameState):
    prev = self._frozen
    self._frozen = (msg.status == 'frozen')
    if not prev and self._frozen:
        self._pub_cmd.publish(Twist())  # 즉시 정지 명령 발행
```

> `_on_cmd` 콜백만으로는 부족하다. teleop 키를 누르고 있는 상태에서 FROZEN이 되면  
> 다음 `/cmd_vel_raw` 메시지가 올 때까지 로봇이 계속 움직인다.  
> 상태 전환 시 즉시 Twist(0,0,0)을 발행해야 패널티가 즉각 적용된다.

### teleop 실행 시 리맵 필요

```bash
ros2 run turtlebot3_teleop teleop_keyboard \
  --ros-args --remap /cmd_vel:=/cmd_vel_raw
```

teleop 기본 발행 토픽은 `/cmd_vel`이다. `--remap`으로 `/cmd_vel_raw`로 변경해야  
gate_node를 거쳐 실제 `/cmd_vel`로 전달된다.

---

## Phase 5 — `viz_node`

### 기존 mansions_visualizer.py 대비 변경사항

| 항목 | 기존 | 변경 후 |
|---|---|---|
| 게임 상태 입력 | `/game_state` (String) | `/game/state` (GameState) |
| 몬스터 상태 추적 | `/game_event` 이벤트 파싱 | `/game/monsters` 직접 구독 |
| 출구 위치 | YAML 고정 | `/game/exit` + YAML 초기값 |
| 출력 토픽 수 | 4개 분산 | 1개 통합 (`/visualization_marker_array`) |
| **충돌 반경 시각화** | **없음** | **반투명 디스크 추가** |

### 마커 구조

```
/visualization_marker_array
  ├── ns='monsters',       id=N  → 빨간/파란 구체  (몬스터 본체)
  ├── ns='monster_radius', id=N  → 반투명 빨간/파란 디스크  (capture_radius)
  ├── ns='stars',          id=N  → 노란 구체  (별 본체)
  ├── ns='star_radius',    id=N  → 반투명 노란 디스크  (star_collect_radius)
  ├── ns='exit',           id=0  → 회색/초록 큐브  (출구 본체)
  ├── ns='exit_radius',    id=0  → 반투명 디스크  (exit_reach_radius)
  └── ns='game_status',    id=0  → 텍스트  (상태/점수/시간)
```

### 마커 색상 규칙

| 요소 | 평상시 | 특수 상태 |
|---|---|---|
| 몬스터 구체 | 빨간색 (alive) | 파란색 (vulnerable, POWER_MODE) |
| 몬스터 반경 디스크 | 반투명 빨간 | 반투명 파란 |
| 출구 큐브 | 회색 (잠김) | 초록 (exit_active) |
| 출구 반경 디스크 | 반투명 회색 | 반투명 초록 |
| 게임 상태 텍스트 | 흰색 (IDLE/RUNNING) | 파란색 (FROZEN), 노란색 (POWER_MODE), 초록 (COMPLETE) |

### 왜 충돌 반경 디스크가 필요한가

RViz2는 3D 공간을 보여주지만, "반경 0.4m 원 안에 들어가야 이벤트가 발행된다"는 판정 경계를 눈으로 알 수 없다.  
바닥에 얇은 디스크(`CYLINDER`, scale.z=0.02)를 깔아두면 로봇이 디스크 경계를 넘는 순간 이벤트가 발행되는 것을 직접 확인할 수 있다.

```python
disc.scale.x = disc.scale.y = self._capture_radius * 2  # 지름 = 반경 × 2
disc.scale.z = 0.02   # 아주 얇은 평면 디스크
disc.pose.position.z = 0.01  # 바닥에서 1cm 위
```

---

## 빌드 결과

```bash
colcon build --packages-select mansions_of_ros --symlink-install
# Starting >>> mansions_of_ros
# Finished <<< mansions_of_ros [1.08s]
```

---

## 테스트 모드 (자율주행) 실행 절차

테스트 모드에서는 `game_manager`가 Nav2 BasicNavigator를 통해 **자율주행**한다.  
gate_node, teleop은 불필요하다.

> **사전 확인**: `mansions_params.yaml`의 `game_manager.mode: "test"` 확인

### 터미널 #1 — Gazebo 시뮬레이터

```bash
source /home/erdos/Downloads/workspace/turtlebot3_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger
ros2 launch turtlebot3_gazebo turtlebot3_maze.launch.py
```

Gazebo가 제공하는 것:
- 로봇 물리 시뮬레이션
- `odom → base_footprint → base_link` TF 체인
- `/scan` LiDAR 토픽

---

### 터미널 #2 — Nav2 (AMCL + 경로 계획)

```bash
source /home/erdos/Downloads/workspace/turtlebot3_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger
ros2 launch turtlebot3_navigation2 navigation2.launch.py \
  use_sim_time:=True \
  map:=/home/erdos/Downloads/workspace/turtlebot3_ws/map/maze_map.yaml
```

Nav2가 제공하는 것:
- AMCL: `map → odom` TF (로봇 위치 추정)
- 경로 계획 + 장애물 회피
- BasicNavigator API (game_manager가 사용)

> **Nav2 완전히 뜬 기준**: 터미널에서 `[lifecycle_manager_navigation]: All nodes are active` 확인

---

### 터미널 #3 — 몬스터 매니저

```bash
source /home/erdos/Downloads/workspace/turtlebot3_ws/install/setup.bash
ros2 run mansions_of_ros monster_manager
```

테스트 모드에서는 YAML 고정 좌표를 사용한다.  
`monsters[0]=(2.0, 1.5)`, `monsters[1]=(4.0, -0.5)` 위치에 정지한 채 대기.

---

### 터미널 #4 — 게임 매니저

```bash
source /home/erdos/Downloads/workspace/turtlebot3_ws/install/setup.bash
ros2 run mansions_of_ros game_manager
```

`[INFO] GameManagerNode started (mode=test)` 출력 확인.

---

### 터미널 #5 — 충돌 감지 + 시각화

```bash
source /home/erdos/Downloads/workspace/turtlebot3_ws/install/setup.bash
ros2 run mansions_of_ros collision_monitor &
ros2 run mansions_of_ros viz_node
```

---

### RViz2 설정

Nav2 실행 시 RViz2가 자동으로 열린다.

1. **Fixed Frame**: `map` 확인
2. **Add** → **MarkerArray** → **Topic**: `/visualization_marker_array`
3. (선택) **MarkerArray의 Namespaces**에서 `monster_radius`, `star_radius`, `exit_radius` 토글로 반경 디스크 ON/OFF 가능

---

### AMCL 초기 위치 설정 (필수)

RViz2 또는 CLI로 설정:

```bash
ros2 topic pub --once /initialpose geometry_msgs/msg/PoseWithCovarianceStamped \
  '{header: {frame_id: "map"}, pose: {pose: {position: {x: -3.5, y: -3.5}, orientation: {w: 1.0}}}}'
```

> **왜 필수인가?** AMCL은 초기 위치 추정값이 없으면 `map → odom` TF를 발행하지 않는다.  
> TF 없이는 collision_monitor가 로봇 위치를 조회하지 못하고, game_manager도 별/몬스터 거리를 계산할 수 없다.

---

### 게임 시작

```bash
ros2 service call /game/start std_srvs/srv/Trigger {}
```

---

### 상태 모니터링

```bash
# 상태 변화 추적
ros2 topic echo /game/state --field status

# 이벤트 추적 (별 수집, 몬스터 포획, 출구 도달)
ros2 topic echo /game/event
```

---

## 예상 흐름 (눈으로 확인하는 것들)

```
/game/start 호출
     │
     ▼
[NAVIGATING]
  - 상태 텍스트: "NAVIGATING  Seeking star..."
  - Nav2가 노란 별 위치(0.0, -3.0)로 자율주행 시작
  - 노란 디스크(별 반경 0.35m) 안에 들어오면...
     │
     │  /game/event: STAR_COLLECTED:0
     ▼
[POWER_MODE]
  - 몬스터 색: 빨간 → 파란 (vulnerable)
  - 파란 디스크(capture_radius 0.4m) 안으로 접근하면...
     │
     │  /game/event: MONSTER_CAPTURED:0
     │  /game/event: MONSTER_CAPTURED:1  (순서대로)
     ▼
[EXIT_ACTIVE]
  - 출구 큐브: 회색 → 초록으로 바뀜
  - 초록 디스크(exit_reach_radius 0.4m) 안에 들어오면...
     │
     │  /game/event: EXIT_REACHED
     ▼
[MISSION_COMPLETE]
  - 상태 텍스트: "MISSION COMPLETE!" (초록 대형)
```

---

## 검증 체크리스트

| 확인 항목 | 확인 방법 | 기대 결과 |
|---|---|---|
| 노드 시작 | `ros2 node list` | `/collision_monitor`, `/viz_node` 표시 |
| 별 마커 표시 | RViz2 MarkerArray | 노란 구체 + 노란 디스크 표시 |
| 몬스터 마커 표시 | RViz2 MarkerArray | 빨간 구체 + 빨간 디스크 표시 |
| 출구 마커 표시 | RViz2 MarkerArray | 회색 큐브 + 회색 디스크 표시 |
| 상태 텍스트 | RViz2 MarkerArray | 로봇 위 텍스트 표시 |
| 자율주행 시작 | Gazebo + RViz2 경로 | 게임 시작 후 로봇이 별 방향으로 이동 |
| 별 획득 | `/game/event` 모니터링 | `STAR_COLLECTED:0` 출력 |
| 몬스터 색상 변화 | RViz2 | 별 획득 후 몬스터 파란색으로 변경 |
| 몬스터 포획 | `/game/event` 모니터링 | `MONSTER_CAPTURED:0`, `MONSTER_CAPTURED:1` |
| 몬스터 사라짐 | RViz2 | 포획된 몬스터 마커 DELETE |
| 출구 색상 변화 | RViz2 | 전체 포획 후 출구 초록색 |
| 게임 클리어 | 상태 텍스트 | `MISSION COMPLETE!` 표시 |

---

## 빠른 재빌드

```bash
source /home/erdos/Downloads/workspace/turtlebot3_ws/install/setup.bash
colcon build --packages-select mansions_of_ros --symlink-install
```

---

## 다음 단계 — Phase 6

**game.launch.py + 레거시 정리**

```bash
# Phase 6 완료 후 목표
ros2 launch mansions_of_ros game.launch.py mode:=test
```

- `mode:=test/manual` 인수 하나로 전체 노드 구성 자동 결정
- `mansions_params.yaml`의 `map_yaml` 절대경로 → launch 파라미터로 교체
- 레거시 entry_point 4개 제거 (mansions_visualizer, virtual_dynamic_obstacle_node, mansions_supervisor, mansions_game_master)
