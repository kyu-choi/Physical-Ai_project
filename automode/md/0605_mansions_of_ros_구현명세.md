# mansions_of_ros 구현 명세서 (최신)

> **작성일:** 2026-06-05  
> **목적:** `src/mansions_of_ros/` 패키지의 현재 구현 상태를 Phase별·날짜별로 기록한다.  
> 이 문서가 이전 버전(`0602_mansions_of_ros_implementation_spec.md`)을 대체한다.

---

## 1. 구현 이력 (날짜별)

| 날짜 | 커밋 메시지 | 내용 요약 |
|------|-------------|-----------|
| 2026-05-27 | init: add submodules and gitignore | 워크스페이스 초기화, 서브모듈 추가 |
| 2026-06-01 | feat: 0601 수업내용 | 수업 실습 내용 반영 |
| 2026-06-02 | feat: mansion_of_ros 구현 시작 | 패키지 골격, 기초 노드 3종 작성 |
| 2026-06-03 | fix: param 수정, rviz2 프리셋 설정 | mansions_params.yaml 튜닝, mansions_game.rviz 저장 |
| 2026-06-03 | fix: 명령어 수정, 초기 위치 잘 잡도록 | AMCL 초기 위치 명령어 보정 |
| 2026-06-04 | feat: 통합 구현 계획 | Phase 2~5 통합 설계 |
| 2026-06-04 | feat: monster manager 리팩터 | MonsterManagerNode 전면 재작성, game_msgs 도입 |
| 2026-06-04 | feat: phase 5 | viz_node, collision_monitor, game_manager 작성 완료 |
| 2026-06-05 | todo: 몬스터·별 위치 스폰 알고리즘 구현 | 동적 스폰 설계 착수 |
| 2026-06-05 | chore: 수동주행 삭제 전략 | 수동주행 코드 제거 계획 수립 |
| 2026-06-05 | fix: 수동 주행 삭제 | 수동주행 관련 코드 완전 삭제 |
| 2026-06-05 | fix: 동적 스폰 구현 | PGM 맵 기반 자유공간 샘플링 완성 |
| 2026-06-05 | fix: 별-몬스터 중복 방지 조건 수정 | 별 스폰 시 몬스터와 최소 거리 조건 추가 |

---

## 2. 패키지 기본 정보

| 항목 | 값 |
|------|-----|
| 패키지명 | `mansions_of_ros` |
| 빌드 타입 | `ament_python` |
| ROS 버전 | ROS2 Humble |
| 위치 | `src/mansions_of_ros/` |
| 버전 | 0.1.0 |
| 라이선스 | Apache-2.0 |
| 게임 컨셉 | PacBot Escape — TurtleBot3가 Nav2로 자율주행하며 미로를 탈출 |

### 의존성 (package.xml)

```
rclpy, std_msgs, geometry_msgs, sensor_msgs,
visualization_msgs, nav2_simple_commander,
tf2_ros, tf2_geometry_msgs, game_msgs
```

---

## 3. 파일 구조 (현재)

```
src/mansions_of_ros/
├── package.xml
├── setup.py
├── setup.cfg
├── resource/
│   └── mansions_of_ros
├── config/
│   └── mansions_params.yaml            # 게임 전체 파라미터
├── launch/
│   └── game.launch.py                  # 4개 노드 + RViz 동시 실행
├── rviz/
│   └── mansions_game.rviz              # 게임 전용 RViz 설정
├── shared_resources/
│   ├── map/
│   │   ├── maze_map.pgm                # 미로 지도 이미지
│   │   └── maze_map.yaml               # 지도 메타정보
│   ├── turtlebot3_gazebo/
│   │   ├── turtlebot3_maze.launch.py   # 미로 Gazebo launch
│   │   └── turtlebot3_maze.world       # Gazebo 월드 파일
│   └── turtlebot3_navigation2/
│       ├── burger.yaml                 # Nav2 파라미터 (virtual_scan 추가본)
│       └── navigation2.launch.py       # Nav2 launch (RViz 경로 수정본)
└── mansions_of_ros/
    ├── __init__.py
    ├── monster_manager.py              # Phase 2 — 몬스터·별 관리 + virtual_scan
    ├── game_manager.py                 # Phase 3 — FSM + Nav2 자율주행
    ├── collision_monitor.py            # Phase 4 — TF 기반 거리 판정
    └── viz_node.py                     # Phase 5 — RViz MarkerArray 시각화
```

> **삭제된 파일 (이전 대비):**  
> `mansions_visualizer.py`, `virtual_dynamic_obstacle_node.py`,  
> `mansions_supervisor.py`, `mansions_game_master.py`  
> → 기능이 4개 신규 노드로 완전히 재설계·통합됨.

---

## 4. 커스텀 메시지 패키지 (game_msgs)

`src/game_msgs/` 별도 패키지로 정의됨.

### 메시지 정의

**GameState.msg**
```
string mode           # "manual" | "test"
string status         # idle | navigating | power_mode | exit_active | mission_complete | failed
int32 score
int32 kills
float64 elapsed_time
float64 time_limit
bool exit_active
bool power_mode
```

**Monster.msg**
```
int32 id
geometry_msgs/Point position
string state          # alive | vulnerable | dead
float64 spawn_time
bool moving
```

**MonsterArray.msg**
```
game_msgs/Monster[] monsters
```

**Star.msg**
```
int32 id
geometry_msgs/Point position
bool collected
```

**StarArray.msg**
```
game_msgs/Star[] stars
```

**Exit.msg**
```
geometry_msgs/Point position
bool active
float64 arrow_yaw
```

### 서비스 정의

**CatchMonster.srv**
```
int32 monster_id
---
bool success
string message
```

**SetMode.srv**
```
string mode
---
bool success
string message
```

---

## 5. 게임 파라미터 (config/mansions_params.yaml)

```yaml
mansions_game:
  map_frame: "map"
  robot_frame: "base_footprint"
  power_mode_duration: 50.0       # POWER_MODE 지속 시간 (초)
  game_time_limit: 90.0           # 전체 게임 시간 제한 (초)
  capture_radius: 0.4             # 몬스터 capture 판정 거리 (m)
  star_collect_radius: 0.35       # 별 획득 판정 거리 (m)
  exit_reach_radius: 0.4          # 출구 도달 판정 거리 (m)
  monsters_to_capture: 2          # 클리어에 필요한 포획 수
  update_rate: 10.0               # 판정 주기 (Hz)

monster_manager:
  map_yaml: "/home/erdos/Downloads/workspace/turtlebot3_ws/map/maze_map.yaml"
  total_monsters: 2
  robot_spawn_x: -3.5             # 로봇 스폰 x (여유거리 기준점)
  robot_spawn_y: -3.5             # 로봇 스폰 y
  wall_clearance: 0.35            # 몬스터 주변 벽 여유 거리 (m)
  robot_spawn_clearance: 1.5      # 로봇 스폰으로부터 몬스터 최소 거리 (m)
  monster_clearance: 0.80         # 몬스터 간 최소 거리 (m)
  star_min_dist_from_spawn: 1.0   # 별이 스폰으로부터 최소 거리 (m)
  star_max_dist_from_spawn: 3.0   # 별이 스폰으로부터 최대 거리 (m)
  star_wall_clearance: 0.35       # 별 주변 벽 여유 거리 (m)

exit:
  x: 3.3
  y: 3.0

game_manager:
  score_per_kill: 100             # 몬스터 포획 점수
  total_monsters: 2               # 클리어 조건 몬스터 수
```

---

## 6. 토픽·서비스 연결 구조

```
                         ┌──────────────────────┐
                         │   monster_manager     │
                         │  (Phase 2 + 동적스폰) │
                         └──────┬───────────────┘
                                │ /game/monsters (MonsterArray, 10Hz)
                                │ /game/stars    (StarArray, 10Hz)
                                │ /game/virtual_scan (LaserScan, 10Hz)
                                │ [srv] /game/kill_monster
                    ┌───────────▼──────┐
          ┌─────────│  game_manager    │──────────────┐
          │         │  (Phase 3 FSM)   │              │
          │         └──────┬───────────┘              │
          │                │ /game/state (GameState)   │
          │                │ /game/exit  (Exit)        │
          │         ┌──────▼───────────┐              │
          │         │collision_monitor  │              │
          │         │  (Phase 4 판정)  │              │
          │         └──────┬───────────┘              │
          │                │ /game/event (String)      │
          │         ┌──────▼───────────┐              │
          │         │    viz_node       │              │
          │         │  (Phase 5 시각화) │              │
          │         └──────┬───────────┘              │
          │                │ /visualization_marker_array│
          │         ┌──────▼───────────┐              │
          └────────►│     RViz2         │◄─────────────┘
                    └───────────────────┘

[Nav2 local_costmap]
  구독: /scan (실제 LiDAR)
        /game/virtual_scan (가상 장애물)
```

### 전체 토픽·서비스 목록

| 이름 | 타입 | 발행자 | 구독자 |
|------|------|--------|--------|
| `/game/monsters` | MonsterArray | monster_manager | game_manager, collision_monitor, viz_node |
| `/game/stars` | StarArray | monster_manager | game_manager, collision_monitor, viz_node |
| `/game/virtual_scan` | LaserScan | monster_manager | Nav2 local_costmap |
| `/game/state` | GameState | game_manager | monster_manager, collision_monitor, viz_node |
| `/game/exit` | Exit | game_manager | viz_node |
| `/game/event` | String | collision_monitor | game_manager, viz_node |
| `/visualization_marker_array` | MarkerArray | viz_node | RViz2 |
| `/game/kill_monster` | CatchMonster (srv) | — | game_manager → monster_manager |
| `/game/start` | Trigger (srv) | — | 외부 → game_manager |
| `/game/reset` | Trigger (srv) | — | 외부 → game_manager |

---

## 7. 노드별 구현 명세

### 7-1. monster_manager (Phase 2 + 동적 스폰)

**파일:** `mansions_of_ros/monster_manager.py`  
**엔트리포인트:** `monster_manager`  
**구현 완료일:** 2026-06-05

#### _OccupancyMap 클래스 (동적 스폰 핵심)

PGM + YAML 맵 파일을 읽어 자유공간을 판별하는 내부 클래스.

```
좌표 변환:
  world → pixel:  mx = (wx - origin_x) / resolution
                  my = height - 1 - (wy - origin_y) / resolution  (y축 반전)
  pixel → world:  wx = origin_x + (mx + 0.5) * resolution
                  wy = origin_y + (height - 1 - my + 0.5) * resolution

자유공간 기준:
  픽셀값 > 210  (0=벽, 205=unknown, 254=free → 210 초과만 통과)
```

#### 스폰 알고리즘

**몬스터 스폰 조건 (최대 1000회 시도):**
1. 벽 여유 거리: `wall_clearance` 반경 내 모든 픽셀이 자유공간
2. 로봇 스폰으로부터 `robot_spawn_clearance` 이상
3. 기존 몬스터와 `monster_clearance` 이상

**별 스폰 조건 (최대 1000회 시도):**
1. 로봇 스폰 기준 `star_min_dist` ~ `star_max_dist` 범위 내 무작위 방향
2. 벽 여유 거리: `star_wall_clearance` 반경 내 자유공간
3. 기존 몬스터와 `monster_clearance` 이상 (2026-06-05 추가)

#### 발행·서비스

| 항목 | 세부 |
|------|------|
| `/game/monsters` | MonsterArray, 10Hz |
| `/game/stars` | StarArray, 10Hz |
| `/game/virtual_scan` | LaserScan, 10Hz, `frame_id=base_footprint` |
| `/game/kill_monster` | CatchMonster 서비스, 몬스터 상태 → `dead` |

#### virtual_scan 생성 로직

```
NORMAL/NAVIGATING 상태:
  TF lookup: base_footprint ← map (로봇 기준으로 몬스터 좌표 변환)
  각 ray(360개)에 대해 몬스터 원(반경=0.35m)과 교차 계산
  교차점 거리를 ranges[]에 삽입

POWER_MODE 상태:
  모든 ranges[] = RANGE_MAX (5.0m) → costmap 장애물 자동 clearing
```

#### 게임 리셋 처리

`/game/state` 구독 → status가 `idle`로 전환 시 `_do_spawn()` 재호출 → 몬스터·별 위치 새로 샘플링

---

### 7-2. game_manager (Phase 3 — FSM + 자율주행)

**파일:** `mansions_of_ros/game_manager.py`  
**엔트리포인트:** `game_manager`  
**구현 완료일:** 2026-06-04

#### 게임 상태머신 (FSM)

```
            /game/start
    IDLE ──────────────► NAVIGATING ──(별 획득)──► POWER_MODE
     ▲                       │                        │
     │                  (시간 초과)              (몬스터 포획 × N)
     │                       │                        │
     │                    FAILED               EXIT_ACTIVE ──(출구 도달)──► MISSION_COMPLETE
     │                                                 │
     └─────────────────── /game/reset ─────────────────┘
```

#### 이벤트-상태 전이 표

| 수신 이벤트 | 현재 상태 | 다음 상태 | Nav2 동작 |
|-------------|----------|----------|-----------|
| `STAR_COLLECTED:<id>` | navigating | power_mode | 가장 가까운 몬스터로 이동 |
| `MONSTER_CAPTURED:<id>` | power_mode | power_mode (kill 누적) | 다음 몬스터 또는 출구 |
| `MONSTER_CAPTURED` 전부 | power_mode | exit_active | 출구 좌표로 이동 |
| `EXIT_REACHED` | exit_active | mission_complete | cancelTask() |
| power_mode 타이머 만료 | power_mode | navigating | 다음 별 또는 출구 |
| 제한 시간 초과 | any | failed | cancelTask() |

#### 발행·서비스

| 항목 | 세부 |
|------|------|
| `/game/state` | GameState, 10Hz |
| `/game/exit` | Exit, 상태 변경 시 |
| `/game/start` | Trigger 서비스 제공 |
| `/game/reset` | Trigger 서비스 제공 |
| `/game/kill_monster` | CatchMonster 서비스 호출 (비동기) |

#### Nav2 연동

- `BasicNavigator` 사용, 1초 주기로 활성화 확인 (`_check_nav2_ready`)
- `goToPose()` 로 목적지 전송, `cancelTask()` 로 이전 goal 취소
- 목적지 선택: 로봇 TF 위치 기준 가장 가까운 대상 선택 (`math.hypot`)

---

### 7-3. collision_monitor (Phase 4 — 충돌 판정)

**파일:** `mansions_of_ros/collision_monitor.py`  
**엔트리포인트:** `collision_monitor`  
**구현 완료일:** 2026-06-04

#### 판정 로직 (10Hz)

```
매 tick:
  1. TF lookup: map ← base_footprint → 로봇 위치 (rx, ry)
  2. 별 획득: status ∈ {navigating, power_mode}
             AND dist(robot, star) < star_collect_radius (0.35m)
             AND 해당 별 미수집
             → /game/event 발행: "STAR_COLLECTED:{id}"

  3. 몬스터 포획: status == power_mode
                 AND monster.state != dead
                 AND dist(robot, monster) < capture_radius (0.4m)
                 AND 해당 몬스터 미포획
                 → /game/event 발행: "MONSTER_CAPTURED:{id}"

  4. 출구 도달: game_state.exit_active == True
               AND dist(robot, exit) < exit_reach_radius (0.4m)
               → /game/event 발행: "EXIT_REACHED"
```

**중복 방지:** `_consumed_stars: set`, `_captured_monsters: set`, `_exit_fired: bool`로 동일 이벤트 중복 차단. 게임 리셋(`idle` 복귀) 시 전체 초기화.

---

### 7-4. viz_node (Phase 5 — 시각화)

**파일:** `mansions_of_ros/viz_node.py`  
**엔트리포인트:** `viz_node`  
**구현 완료일:** 2026-06-04

#### 발행 토픽

| 토픽 | 타입 | QoS | 내용 |
|------|------|-----|------|
| `/visualization_marker_array` | MarkerArray | TRANSIENT_LOCAL depth=1 | 전체 게임 오브젝트 마커 |

> **TRANSIENT_LOCAL 이유:** RViz가 나중에 구독 연결되어도 마지막 상태를 수신하기 위함.

#### 마커 구성 (0.5Hz 갱신)

| 네임스페이스 | 타입 | 설명 | 색상 |
|-------------|------|------|------|
| `monsters` | SPHERE | 몬스터 본체 (z=0.15, 크기=0.3) | alive: 빨간색 `(1.0, 0.1, 0.1)` / vulnerable: 파란색 `(0.2, 0.2, 1.0)` |
| `monster_radius` | CYLINDER | 포획 반경 디스크 (z=0.01) | alive: 반투명 빨간색 / vulnerable: 반투명 파란색 |
| `stars` | SPHERE | 별 본체 (z=0.2, 크기=0.2) | 노란색 `(1.0, 0.9, 0.0)` |
| `star_radius` | CYLINDER | 획득 반경 디스크 (z=0.01) | 반투명 노란색 |
| `exit` | CUBE | 출구 본체 (z=0.15, 크기=0.4×0.4×0.3) | 잠김: 회색 / 활성: 초록색 `(0.0, 1.0, 0.3)` |
| `exit_radius` | CYLINDER | 도달 반경 디스크 (z=0.01) | 잠김: 반투명 회색 / 활성: 반투명 초록색 |
| `game_status` | TEXT_VIEW_FACING | 게임 상태 텍스트 (map 기준 고정 위치) | 상태별 색상 |

#### 게임 상태 텍스트 내용

```
IDLE             → "IDLE  [waiting for /game/start]"  (흰색)
NAVIGATING       → "NAVIGATING  Seeking star..."       (초록색)
POWER_MODE       → "** POWER MODE **  Eat them!"       (노란색, 크게)
EXIT_ACTIVE      → "EXIT ACTIVE  Go to exit!"          (하늘색)
MISSION_COMPLETE → "MISSION COMPLETE!"                 (밝은 초록색, 크게)
FAILED           → "GAME OVER!"                        (빨간색, 크게)
```

---

## 8. launch 파일 명세 (launch/game.launch.py)

**실행 명령:**
```bash
ros2 launch mansions_of_ros game.launch.py
ros2 launch mansions_of_ros game.launch.py open_rviz:=false
```

**실행 노드 목록:**

| 노드 이름 | 패키지 | use_sim_time |
|-----------|--------|--------------|
| `monster_manager` | mansions_of_ros | True |
| `game_manager` | mansions_of_ros | True |
| `collision_monitor` | mansions_of_ros | True |
| `viz_node` | mansions_of_ros | True |
| `rviz2` | rviz2 | True (조건부: `open_rviz:=true`) |

**RViz 설정 파일:** `share/mansions_of_ros/rviz/mansions_game.rviz`

---

## 9. 외부 수정 파일

### 9-1. burger.yaml (Nav2 파라미터)

**원본 위치:** `src/turtlebot3/turtlebot3_navigation2/param/humble/burger.yaml`  
**수정본 위치:** `src/mansions_of_ros/shared_resources/turtlebot3_navigation2/burger.yaml`

**수정 1 — virtual_scan 추가 (local_costmap.obstacle_layer):**
```yaml
obstacle_layer:
  observation_sources: scan virtual_scan
  virtual_scan:
    topic: /game/virtual_scan
    max_obstacle_height: 2.0
    clearing: True
    marking: True
    data_type: "LaserScan"
    raytrace_max_range: 5.0
    raytrace_min_range: 0.0
    obstacle_max_range: 4.5
    obstacle_min_range: 0.0
```

**수정 2 — inflation_radius 축소:**
```yaml
inflation_layer:
  inflation_radius: 0.3   # 기본값 1.0 → 0.3으로 변경
  cost_scaling_factor: 3.0
```
> **변경 이유:** 기본값 1.0이면 몬스터 반경(0.35m) + inflation(1.0m) = 1.35m 장애물 구역이 형성되어, 이 구역 안에 위치한 별로의 navigation goal이 즉시 abort됨.

### 9-2. navigation2.launch.py

**수정 내용:** RViz 기본 설정 파일을 `mansions_game.rviz`로 변경 (Nav2 실행 시 게임 전용 RViz 자동 로드)

---

## 10. 구현 상태 체크리스트

| Phase | 내용 | 구현 완료 | 동작 검증 |
|-------|------|----------|-----------|
| Phase 0 | Gazebo + Nav2 미로 환경 설정 | ✅ | ✅ |
| Phase 1 | game_msgs 커스텀 메시지 패키지 | ✅ | ✅ |
| Phase 2 | monster_manager (동적 스폰 + virtual_scan) | ✅ | ✅ |
| Phase 3 | game_manager (FSM + Nav2 자율주행) | ✅ | ⚠️ |
| Phase 4 | collision_monitor (TF 기반 거리 판정) | ✅ | ⚠️ |
| Phase 5 | viz_node (통합 MarkerArray 시각화) | ✅ | ✅ |
| Phase 6 | 몬스터 waypoint 자율 이동 | ❌ | ❌ |

> **⚠️ 검증 필요:** Gazebo + Nav2 전체 통합 환경에서 POWER_MODE → 몬스터 포획 → 출구 도달 시나리오의 end-to-end 검증이 완료되지 않음.

---

## 11. 알려진 이슈 및 조치 내역

| 이슈 | 원인 | 조치 | 날짜 |
|------|------|------|------|
| Nav2 goal 즉시 abort | inflation_radius=1.0으로 별 위치가 장애물 zone 내부 | inflation_radius=0.3으로 수정 | 2026-06-03 |
| TF timestamp 드롭 | 게임 노드가 wall clock 사용 | launch 파일에 use_sim_time:=True 추가 | 2026-06-02 |
| 토픽 구독 실패 | 이전 버전 /lee/ 네임스페이스 | 전체 제거, 루트 토픽으로 변경 | 2026-06-02 |
| RViz 창 2개 열림 | Nav2 launch + 게임 launch 둘 다 RViz 실행 | game.launch.py에 open_rviz 인자 추가 | 2026-06-04 |
| 별이 벽 안에 스폰됨 | 고정 좌표 사용 | PGM 맵 기반 동적 스폰으로 전환 | 2026-06-05 |
| 별과 몬스터 위치 겹침 | 별 스폰 시 몬스터 거리 조건 없음 | `monster_clearance` 조건 추가 | 2026-06-05 |
| BasicNavigator Publisher 경고 | BasicNavigator 내부 노드명 충돌 | 동작 영향 없음, 무시 | — |

---

## 12. 전체 실행 순서

```bash
# 터미널 #1 — Gazebo 미로 환경
source ~/Downloads/workspace/turtlebot3_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger
ros2 launch turtlebot3_gazebo turtlebot3_maze.launch.py

# 터미널 #2 — Nav2 (Gazebo 완전히 뜬 후)
source ~/Downloads/workspace/turtlebot3_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger
ros2 launch turtlebot3_navigation2 navigation2.launch.py \
  use_sim_time:=True \
  map:=/home/erdos/Downloads/workspace/turtlebot3_ws/map/maze_map.yaml

# 터미널 #3 — AMCL 초기 위치 설정 (Nav2 안정화 후 1회)
source ~/Downloads/workspace/turtlebot3_ws/install/setup.bash
ros2 topic pub --times 5 /initialpose geometry_msgs/msg/PoseWithCovarianceStamped '{
  header: {frame_id: "map"},
  pose: {
    pose: {
      position: {x: -3.5, y: -3.5, z: 0.0},
      orientation: {w: 1.0}
    },
    covariance: [0.25,0,0,0,0,0, 0,0.25,0,0,0,0, 0,0,0,0,0,0,
                 0,0,0,0,0,0, 0,0,0,0,0,0, 0,0,0,0,0,0.069]
  }
}'

# 터미널 #4 — 게임 노드 실행
source ~/Downloads/workspace/turtlebot3_ws/install/setup.bash
ros2 launch mansions_of_ros game.launch.py

# 터미널 #5 — 게임 시작 (game_manager 활성화 후)
ros2 service call /game/start std_srvs/srv/Trigger {}
```

### 모니터링 명령어

```bash
ros2 topic echo /game/state          # 게임 상태 및 점수 확인 (10Hz)
ros2 topic echo /game/event          # 별 획득 / 몬스터 포획 / 출구 도달 이벤트
ros2 topic hz /game/virtual_scan     # 가상 스캔 발행 주기 (~10Hz)
ros2 topic echo /game/monsters       # 몬스터 위치 및 상태 확인
ros2 topic echo /game/stars          # 별 위치 확인
```

---

## 13. 후속 구현 과제 (미완료)

| 우선순위 | 내용 | 비고 |
|---------|------|------|
| High | Phase 2~4 end-to-end 통합 검증 | POWER_MODE → 포획 → 출구 시나리오 |
| Medium | 몬스터 waypoint 자율 이동 (Phase 6) | 미로 내 순찰 경로 Nav2 연동 |
| Medium | global_costmap에도 virtual_scan 반영 | 현재 local_costmap만 적용됨 |
| Low | GAME_OVER 시 시각 피드백 강화 | viz_node 확장 |
| Low | 실제 TurtleBot3 하드웨어 검증 | 시뮬레이션 전용 현재 상태 |

---

## 14. 빌드 방법

```bash
cd ~/Downloads/workspace/turtlebot3_ws
source /opt/ros/humble/setup.bash

# game_msgs 먼저 빌드
colcon build --symlink-install --packages-select game_msgs
source install/setup.bash

# mansions_of_ros 빌드
colcon build --symlink-install --packages-select mansions_of_ros
source install/setup.bash
```

> **symlink-install 사용 이유:** YAML, launch 파일 수정 시 재빌드 없이 노드 재시작만으로 반영됨.  
> **단, 파이썬 파일 신규 추가 시에는 재빌드 필요.**

---

## 15. 주요 파일 경로 요약

| 항목 | 경로 |
|------|------|
| 패키지 소스 | `src/mansions_of_ros/` |
| 게임 파라미터 | `src/mansions_of_ros/config/mansions_params.yaml` |
| launch 파일 | `src/mansions_of_ros/launch/game.launch.py` |
| RViz 설정 | `src/mansions_of_ros/rviz/mansions_game.rviz` |
| 커스텀 메시지 | `src/game_msgs/msg/`, `src/game_msgs/srv/` |
| 미로 맵 | `map/maze_map.yaml`, `map/maze_map.pgm` |
| Nav2 파라미터 (수정본) | `src/mansions_of_ros/shared_resources/turtlebot3_navigation2/burger.yaml` |
| 이전 명세 (구버전) | `src/mansions_of_ros/prd(프로젝트 명세)/0602_mansions_of_ros_implementation_spec.md` |
