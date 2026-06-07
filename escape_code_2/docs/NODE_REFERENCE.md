# Node Reference

이 문서는 `turtlebot_manual_hunt` 패키지의 실행 노드별 역할, 주요 토픽, 서비스, 파라미터를 정리합니다.

## 실행 파일 목록

```text
turtlebot_manual_hunt auto_initial_pose
turtlebot_manual_hunt image_hud
turtlebot_manual_hunt manual_hunt_keyboard
turtlebot_manual_hunt manual_hunt_state
turtlebot_manual_hunt monster_image_overlay
turtlebot_manual_hunt shutdown_game
turtlebot_manual_hunt virtual_dynamic_obstacles
```

## `auto_initial_pose_node.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt auto_initial_pose
```

launch 노드 이름:

```text
/manual_hunt_auto_initial_pose
```

역할:

```text
AMCL의 /initialpose subscriber가 생길 때까지 대기
map 기준 초기 pose를 여러 번 발행
x/y/yaw 파라미터 변경 시 자동 재발행
/manual_hunt/republish_initial_pose 서비스로 강제 재발행
```

주요 토픽/서비스:

| 방향 | 이름 | 타입 | 의미 |
| --- | --- | --- | --- |
| publish | `/initialpose` | `geometry_msgs/PoseWithCovarianceStamped` | AMCL 초기 위치 |
| service | `/manual_hunt/republish_initial_pose` | `std_srvs/Trigger` | 현재 파라미터값으로 초기 위치 재발행 |

런타임 위치 보정:

```bash
ros2 param set /manual_hunt_auto_initial_pose x 1.20
ros2 param set /manual_hunt_auto_initial_pose y -0.35
ros2 param set /manual_hunt_auto_initial_pose yaw 1.57
ros2 service call /manual_hunt/republish_initial_pose std_srvs/srv/Trigger {}
```

## `manual_hunt_keyboard_node.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt manual_hunt_keyboard
```

launch에는 넣지 않습니다. 키 입력을 안정적으로 받기 위해 별도 터미널에서 실행합니다.

역할:

```text
w/a/s/d/x로 /cmd_vel 발행
f로 /manual_hunt/attack 호출
ESCAPED 이후 r로 /manual_hunt/reset_mission 호출
q로 /manual_hunt/shutdown_game 호출
ESCAPED 이후 이동/공격 입력 차단
```

키:

| 키 | 동작 |
| --- | --- |
| `w` | 전진 |
| `x` | 후진 |
| `a` | 좌회전 |
| `d` | 우회전 |
| `s`, `space` | 정지 |
| `f` | `/manual_hunt/attack` 호출 |
| `e` / `c` | 선속도 증가/감소 |
| `r` | 사냥 중 각속도 증가, `ESCAPED` 이후 미션 재시작 |
| `v` | 각속도 감소 |
| `q` | `/manual_hunt/shutdown_game` 호출 후 keyboard 종료 |
| `Ctrl+C` | keyboard만 강제 종료 |

토픽/서비스:

| 방향 | 이름 | 타입 | 의미 |
| --- | --- | --- | --- |
| publish | `/cmd_vel` | `geometry_msgs/Twist` | 로봇 이동 명령 |
| subscribe | `/manual_hunt/status` | `std_msgs/String` | `ESCAPED` 감지 |
| client | `/manual_hunt/attack` | `std_srvs/Trigger` | 공격 요청 |
| client | `/manual_hunt/reset_mission` | `std_srvs/Trigger` | 미션 재시작 |
| client | `/manual_hunt/shutdown_game` | `std_srvs/Trigger` | launch 종료 요청 |

중요 파라미터:

| 파라미터 | 기본값 | 의미 |
| --- | --- | --- |
| `cmd_vel_topic` | `/cmd_vel` | 이동 명령 토픽 |
| `attack_service_name` | `/manual_hunt/attack` | 공격 요청 서비스 |
| `reset_mission_service_name` | `/manual_hunt/reset_mission` | 미션 재시작 서비스 |
| `shutdown_game_service_name` | `/manual_hunt/shutdown_game` | launch 종료 요청 서비스 |
| `shutdown_game_on_q` | `true` | q 입력 시 launch 종료 요청 여부 |
| `linear_speed` | `0.18` | 기본 선속도 |
| `angular_speed` | `0.8` | 기본 각속도 |
| `disable_after_escaped` | `true` | ESCAPED 이후 이동/공격 입력 차단 |

## `manual_hunt_state_node.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt manual_hunt_state
```

launch 노드 이름:

```text
/manual_hunt_state
```

역할:

```text
/manual_hunt/attack 서비스 제공
공격 요청이 오면 /clear_nearest_virtual_obstacle 호출
성공 공격만 kill_count 증가
목표 처치 수 달성 시 탈출 위치 spawn 요청
탈출 위치 도착 여부 주기 확인
ESCAPED 상태 발행
ESCAPED 진입 시 zero /cmd_vel 반복 발행
/manual_hunt/reset_mission 서비스 제공
```

상태:

```text
HUNTING
TARGET_REACHED
ESCAPE_PENDING
ESCAPED
```

토픽/서비스:

| 방향 | 이름 | 타입 | 의미 |
| --- | --- | --- | --- |
| service | `/manual_hunt/attack` | `std_srvs/Trigger` | 카운트 포함 공격 요청 |
| service | `/manual_hunt/reset_mission` | `std_srvs/Trigger` | 미션 상태 초기화 및 몬스터/출구 리셋 |
| client | `/clear_nearest_virtual_obstacle` | `std_srvs/Trigger` | 실제 몬스터 제거 |
| client | `/spawn_escape_virtual_obstacle` | `std_srvs/Trigger` | 탈출 위치 생성 |
| client | `/reset_escape_virtual_obstacle` | `std_srvs/Trigger` | 탈출 위치 제거 |
| client | `/reset_virtual_obstacles` | `std_srvs/Trigger` | 몬스터 재스폰 |
| client | `/check_escape_reached` | `std_srvs/Trigger` | 탈출 도착 확인 |
| publish | `/manual_hunt/status` | `std_msgs/String` | 현재 상태 |
| publish | `/manual_hunt/progress` | `std_msgs/String` | JSON 진행도 |
| publish | `/manual_hunt/kill_count` | `std_msgs/Int32` | 잡은 수 |
| publish | `/manual_hunt/remaining` | `std_msgs/Int32` | 남은 수 |
| publish | `/cmd_vel` | `geometry_msgs/Twist` | ESCAPED 시 zero Twist |

## `image_hud_node.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt image_hud
```

launch 노드 이름:

```text
/manual_hunt_image_hud
```

역할:

```text
/image_monster_base를 입력으로 받음
/manual_hunt/progress를 읽어 kill/remaining/status 표시
/image_monster 발행
ESCAPED 이후에는 카메라 화면을 통과시키지 않고 MISSION CLEAR 화면만 발행
```

토픽:

| 방향 | 이름 | 타입 | 의미 |
| --- | --- | --- | --- |
| subscribe | `/image_monster_base` | `sensor_msgs/Image` | 오브젝트 overlay 결과 |
| subscribe | `/manual_hunt/progress` | `std_msgs/String` | 진행도 JSON |
| publish | `/image_monster` | `sensor_msgs/Image` | 최종 화면 |

## `virtual_dynamic_obstacles.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt virtual_dynamic_obstacles
```

launch 노드 이름:

```text
/manual_hunt_virtual_dynamic_obstacles
```

역할:

```text
binary PGM(P5) map을 읽음
free-space에서 몬스터 랜덤 스폰
몬스터 이동 목표를 free-space 안에서 갱신
몬스터 marker/state 발행
공격 판정 후 몬스터 제거
목표 달성 후 탈출 위치 랜덤 스폰
탈출 위치 도착 판정 제공
미션 재시작 시 몬스터/탈출 위치 리셋 지원
```

주요 출력:

| 방향 | 이름 | 타입 | 의미 |
| --- | --- | --- | --- |
| publish | `/virtual_monster_states` | `std_msgs/String` | 몬스터/탈출 JSON 상태 |
| publish | `/virtual_obstacle_markers` | `visualization_msgs/MarkerArray` | RViz marker |
| publish | `/virtual_scan` | `sensor_msgs/LaserScan` | 가상 scan |
| service | `/clear_nearest_virtual_obstacle` | `std_srvs/Trigger` | 공격 판정/몬스터 제거 |
| service | `/reset_virtual_obstacles` | `std_srvs/Trigger` | 몬스터 리셋 |
| service | `/spawn_escape_virtual_obstacle` | `std_srvs/Trigger` | 탈출 위치 생성 |
| service | `/reset_escape_virtual_obstacle` | `std_srvs/Trigger` | 탈출 위치 제거 |
| service | `/check_escape_reached` | `std_srvs/Trigger` | 탈출 위치 도착 확인 |

현재 기본 공격 판정:

```yaml
clear_rule:
  attack_mode: range
  attack_range: 1.50
  attack_fov_deg: 100.0
  attack_margin: 0.12
```

`range` 모드는 중심 거리 기준입니다. `contact` 모드는 `robot_radius + monster_radius + attack_margin` 수준까지 가까워져야 하므로 훨씬 가까이 붙어야 합니다.

## `monster_image_overlay_node.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt monster_image_overlay
```

launch 노드 이름:

```text
/manual_hunt_monster_image_overlay
```

역할:

```text
카메라 이미지와 camera_info를 받음
/virtual_monster_states의 몬스터/탈출 위치를 받음
TF를 통해 map 좌표를 camera frame으로 변환
camera intrinsic 또는 fallback FOV로 이미지 좌표 계산
몬스터는 assets/monster.png 또는 idle frame sequence로 합성
탈출 위치는 assets/escape_portal.png로 합성
몬스터/탈출 위치 모두 같은 projection, occlusion, 거리 기반 크기 계산 사용
맵 occlusion으로 벽 뒤 오브젝트 숨김
/image_monster_base 발행
```

토픽:

| 방향 | 이름 | 타입 | 의미 |
| --- | --- | --- | --- |
| subscribe | `/image_raw` 또는 `/image_repub/raw` | `sensor_msgs/Image` | 입력 이미지 |
| subscribe | `/camera_info` | `sensor_msgs/CameraInfo` | 카메라 intrinsic |
| subscribe | `/virtual_monster_states` | `std_msgs/String` | 몬스터/탈출 상태 |
| publish | `/image_monster_base` | `sensor_msgs/Image` | 오브젝트 합성 이미지 |

## `shutdown_game_node.py`

실행 파일:

```bash
ros2 run turtlebot_manual_hunt shutdown_game
```

launch 노드 이름:

```text
/manual_hunt_shutdown_game
```

역할:

```text
/manual_hunt/shutdown_game 서비스를 제공
키보드의 q 입력 또는 수동 service call이 들어오면 launch 부모 프로세스에 SIGINT 전송
RViz2가 켜져 있으면 RViz2도 launch와 함께 종료 요청을 받음
```

주요 파라미터:

| 파라미터 | 기본값 | 의미 |
| --- | --- | --- |
| `service_name` | `/manual_hunt/shutdown_game` | 종료 요청 서비스 이름 |
| `enabled` | `true` | false면 종료 요청 거부 |
| `shutdown_delay_sec` | `0.25` | service response 반환 후 signal 전송까지 지연 |
| `target_parent_pid` | `0` | 0이면 자동으로 부모 launch PID 사용 |
| `signal_name` | `SIGINT` | launch에 보낼 signal |

## `__init__.py`

Python 패키지 인식용 빈 파일입니다. 런타임 로직은 없습니다.
