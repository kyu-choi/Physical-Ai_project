# 인터페이스 계약 (SSOT) — mansions_of_ros

> **이 문서가 토픽/서비스/파라미터의 단일 진실 공급원이다.** 이름·타입을 임의로 바꾸지 말 것.
> 변경이 필요하면 코드보다 **이 문서를 먼저 갱신하는 PR**을 올린다.
> 내용은 *현재 구현된 실제 인터페이스* 기준이다(초기 명세 제안과 다른 부분은 구현 쪽으로 맞춤).

---

## 1. 토픽 (Topics)

| 토픽 | 타입 | 발행자 → 구독자 | 주기/QoS | 비고 |
|---|---|---|---|---|
| `/game/monsters` | `game_msgs/MonsterArray` | monster_manager → game_manager, collision_monitor, viz_node | 10Hz | 몬스터 목록·상태 |
| `/game/stars` | `game_msgs/StarArray` | monster_manager → game_manager, collision_monitor, viz_node | 10Hz | 별 목록 |
| `/game/virtual_scan` | `sensor_msgs/LaserScan` | monster_manager → Nav2 costmap obstacle_layer | 10Hz, `frame_id=base_footprint` | **costmap 주입.** local + global 양쪽 obstacle_layer에 주입(PLAN T4 완료) |
| `/game/state` | `game_msgs/GameState` | game_manager → monster_manager, collision_monitor, viz_node | 10Hz | 모드·상태·점수·시간 |
| `/game/exit` | `game_msgs/Exit` | game_manager → viz_node | 상태 변경 시 | 출구 위치·활성·화살표 |
| `/game/event` | `std_msgs/String` | collision_monitor, game_manager → game_manager, viz_node, benchmark_recorder | 이벤트 시 | 아래 §4 이벤트 문자열. game_manager는 Nav2 goal 이벤트만 발행 (PLAN T5) |
| `/visualization_marker_array` | `visualization_msgs/MarkerArray` | viz_node → RViz2 | 0.5Hz, TRANSIENT_LOCAL depth=1 | 늦게 붙은 RViz도 마지막 상태 수신 |
| `/amcl_pose` | `geometry_msgs/PoseWithCovarianceStamped` | AMCL → game_manager | 이벤트 시 | **외부 의존.** `amcl_convergence_check=true`일 때 game_manager가 구독. 수렴 판정 후 /game/start 허용 (PLAN T7) |

---

## 2. 서비스 (Services)

| 서비스 | 타입 | 서버 | 클라이언트 | 설명 |
|---|---|---|---|---|
| `/game/kill_monster` | `game_msgs/CatchMonster` | monster_manager | game_manager | 몬스터 상태 → `dead` |
| `/game/start` | `std_srvs/Trigger` | game_manager | 외부(수동/스킬) | 게임 시작. 몬스터·별 스폰 실패 시 success=False |
| `/game/reset` | `std_srvs/Trigger` | game_manager | 외부 | 리셋 → idle 복귀 시 재스폰 |
| `/gazebo/set_entity_state` | `gazebo_msgs/SetEntityState` | Gazebo | game_manager | **외부 의존(T19).** reset 시 burger 모델 텔레포트. 서비스 없으면 경고 후 건너뜀 |

---

## 3. 상태값 (GameState.status)

```
idle | navigating | power_mode | exit_active | mission_complete | failed
```

전이 요약: `idle —start→ navigating —별 획득→ power_mode —N마리 포획→ exit_active —출구 도달→ mission_complete`.
`failed` 전이는 `/game/reset`(`aborted`) 경로로만 발생한다. (파워 만료로 인한 navigating 복귀 전이는 §5.2 결정에 따라 사용하지 않음.)

---

## 4. 이벤트 문자열 (`/game/event`)

| 문자열 | 의미 | 발행자 | 발생 조건 |
|---|---|---|---|
| `STAR_COLLECTED:{id}` | 별 획득 | collision_monitor | status∈{navigating,power_mode} & dist<star_collect_radius & 미수집 |
| `MONSTER_CAPTURED:{id}` | 몬스터 포획 | collision_monitor | status==power_mode & state≠dead & dist<capture_radius & 미포획 |
| `EXIT_REACHED` | 출구 도달 | collision_monitor | exit_active & dist<exit_reach_radius |
| `NAV_GOAL_ATTEMPT` | Nav2 goal 전송 | game_manager | goToPose() 호출 시마다 (PLAN T5) |
| `NAV_GOAL_FAILED` | Nav2 goal 실패 | game_manager | TaskResult.FAILED 수신 시 (PLAN T5) |
| `NAV_RECOVERY` | Nav2 recovery behavior 발동 | game_manager | BasicNavigator feedback의 number_of_recoveries 증가 시 (PLAN T6) |

---

## 5. 파라미터 (config/mansions_params.yaml)

> 값은 변동 가능하지만 **키 이름은 계약**이다. 신규 키 추가 시 이 표를 갱신한다.

`mansions_game`: `map_frame`, `robot_frame`, `power_mode_duration`, `capture_radius`, `star_collect_radius`, `exit_reach_radius`, `update_rate`

`monster_manager`: `map_yaml`, **`total_monsters`(SSOT — 스폰 수 = 클리어 조건, PLAN T10)**, `robot_spawn_x/y`(미지정=9999.0 시 BFS 자동 계산, T15), `actual_spawn_x/y`(BFS 결과 노출, T15), `wall_clearance`, `robot_spawn_clearance`, `monster_clearance`, `star_min_dist_from_spawn`, **`star_max_dist_from_spawn`**(기본 1.5m, T14), `star_wall_clearance`, **`monster_max_dist_from_star`**(기본 3.0m, T14 신규), **`seed`(PLAN T2)**

`exit`: `x`, `y`
`game_manager`: `score_per_kill`, **`amcl_convergence_check`(PLAN T7)**, **`amcl_xy_variance_threshold`(PLAN T7)**, **`amcl_yaw_variance_threshold`(PLAN T7)**, **`robot_spawn_x/y`**(T19 — reset 시 텔레포트에 사용, sentinel=9999.0이면 텔레포트 생략)

### 정합 주의 (PLAN 연동)
- `power_mode_duration`: 테스트 모드 기본 `0`(무제한). — §5.2 / PLAN T3
- `seed`: 고정 시드 스폰용 신규 키. — PLAN T2
- `amcl_convergence_check`: 기본 `false`. 전체 시스템(Gazebo+Nav2+AMCL) 실행 시 `true`로 설정. `false`이면 AMCL 없이도 즉시 시작 가능. — PLAN T7
- `total_monsters`: **`monster_manager.total_monsters` 단일 정의** (스폰 수 = 클리어 조건). `game_manager`·`benchmark_recorder` 모두 이 값을 읽는다. — PLAN T10
- `map_yaml`/`robot_spawn`/`exit` 좌표: 하드코딩 제거 완료. — PLAN T9
- `robot_spawn_x/y`: 미지정(sentinel=9999.0) 시 monster_manager가 BFS로 맵 기하 중앙에서 최근접 자유공간 탐색. 맵 범위 밖 또는 벽 안 지정 시 노드 기동 실패. — T15
- `monster_max_dist_from_star`: 별 기준 몬스터 최대 스폰 거리 제약. 스폰 순서 별→몬스터로 변경. — T14
- `star_max_dist_from_spawn`: 3.0m → 1.5m 하향. — T14

---

## 6. 프레임
- 전역: `map`
- 로봇: `base_footprint` (collision_monitor·virtual_scan 모두 이 프레임 기준)

---

## 7. Navigation 교체 인터페이스 (PLAN T8)

> 세부 근거와 교체 방법: `docs/nav-interface.md`

| 항목 | 값 |
|---|---|
| 교체 지점 | ROS2 action `/navigate_to_pose` |
| 액션 타입 | `nav2_msgs/action/NavigateToPose` |
| 기본 구현 | Nav2 BehaviorTree (`navigate_to_pose` 트리) |
| game_manager 호출 경로 | `BasicNavigator.goToPose()` → `/navigate_to_pose` 액션 클라이언트 |

**계약**: 사용자 `/navigate_to_pose` 구현은 goal SUCCEEDED/FAILED/CANCELED 결과와
`feedback.number_of_recoveries`(선택)를 반환해야 T5·T6 계측이 정상 동작한다.
Nav2 없이 자신의 액션 서버를 기동하면 game_manager 코드 변경 없이 교체된다.
