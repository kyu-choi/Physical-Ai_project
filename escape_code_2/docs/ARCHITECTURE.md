# Architecture

## 목적

`turtlebot_manual_hunt`는 실제 TurtleBot에서 카메라 이미지 위에 가상 몬스터와 탈출 위치를 표시하고, 사용자가 키보드로 직접 주행하면서 미션을 완료하는 수동 사냥 런타임 패키지입니다.

현재 구현 범위입니다.

```text
실 TurtleBot 토픽 수신
AMCL localization 실행
/initialpose 자동 주입
지도 기반 가상 몬스터 생성
지도 기반 탈출 위치 생성
몬스터/탈출 위치 camera overlay
벽 뒤 오브젝트 occlusion 처리
키보드 수동 주행
공격 성공 횟수 카운트
이미지 HUD 표시
목표 처치 수 달성 시 탈출 위치 랜덤 생성
탈출 위치 접근 시 ESCAPED 상태 발행
ESCAPED 이후 /image_monster에 MISSION CLEAR 화면만 발행
ESCAPED 진입 시 zero /cmd_vel 반복 발행
ESCAPED 이후 r 키 미션 재시작
q 키 launch 종료 요청
```

의도적으로 제외한 범위입니다.

```text
Nav2 planner/controller 기반 자율 주행
자동 몬스터 추적/자동 사냥
자동 미션 트리
Gazebo 실행
rosbag playback
SLAM
카메라 픽셀 기반 실제 객체 인식
```

## 독립 패키지 경계

수동 사냥 플로우는 `turtlebot_manual_hunt` 패키지 안에서 닫히도록 구성했습니다. 기존 `lee_robot_description` 런타임에 의존하지 않습니다.

패키지 내부 구성:

```text
auto_initial_pose
virtual_dynamic_obstacles
monster_image_overlay
manual_hunt_state
manual_hunt_keyboard
image_hud
shutdown_game
config/*.yaml
assets/monster.png
assets/escape_portal.png
assets/monster_idle/*.png
rviz/manual_hunt.rviz
launch/real_manual_hunt_demo.launch.py
```

외부 의존성:

```text
ROS 2 Humble
nav2_bringup
tf2_ros
image_transport
cv_bridge
sensor_msgs/std_msgs/std_srvs/geometry_msgs/visualization_msgs
python3-opencv
python3-numpy
python3-yaml
실제 map yaml + binary PGM(P5) map image
```

## 실행 구조

`real_manual_hunt_demo.launch.py`가 실행하는 구성입니다.

```text
nav2_bringup/localization_launch.py
  -> map_server
  -> amcl
  -> lifecycle manager

turtlebot_manual_hunt/auto_initial_pose
  -> AMCL /initialpose subscriber 대기
  -> /initialpose 반복 자동 발행
  -> x/y/yaw 런타임 파라미터 보정 및 재발행

tf2_ros/static_transform_publisher
  -> base_scan -> camera 정적 TF
  -> publish_static_camera_tf:=true일 때만 실행

image_transport/republish
  -> compressed image를 raw image로 변환
  -> use_compressed_image:=true일 때만 실행

turtlebot_manual_hunt/virtual_dynamic_obstacles
  -> map free-space 기반 몬스터 생성
  -> 목표 달성 후 탈출 위치 생성
  -> /virtual_monster_states 발행
  -> /virtual_obstacle_markers 발행
  -> /clear_nearest_virtual_obstacle 서비스 제공
  -> /spawn_escape_virtual_obstacle 서비스 제공
  -> /check_escape_reached 서비스 제공

turtlebot_manual_hunt/monster_image_overlay
  -> 카메라 이미지에 몬스터/탈출 sprite 합성
  -> /image_monster_base 발행

turtlebot_manual_hunt/manual_hunt_state
  -> /manual_hunt/attack 서비스 제공
  -> 성공 공격만 kill_count 증가
  -> 목표 달성 시 탈출 위치 spawn 요청
  -> 탈출 위치 도착 여부 확인
  -> /manual_hunt/progress 등 상태 발행
  -> /manual_hunt/reset_mission 서비스 제공
  -> ESCAPED 시 zero /cmd_vel 반복 발행

turtlebot_manual_hunt/image_hud
  -> /image_monster_base에 HUD 추가
  -> ESCAPED 시 카메라 대신 MISSION CLEAR 화면 생성
  -> /image_monster 발행

turtlebot_manual_hunt/shutdown_game
  -> /manual_hunt/shutdown_game 서비스 제공
  -> q 입력 시 launch 부모 프로세스에 SIGINT 전송

rviz2
  -> start_rviz:=true일 때만 실행
  -> map/marker/TF 디버깅용
```

키보드 노드는 launch에 넣지 않습니다. 터미널 raw input을 안정적으로 받기 위해 별도 터미널에서 실행합니다.

```text
turtlebot_manual_hunt/manual_hunt_keyboard
  -> /cmd_vel 발행
  -> /manual_hunt/attack 호출
  -> ESCAPED 이후 r로 /manual_hunt/reset_mission 호출
  -> q로 /manual_hunt/shutdown_game 호출
```

## 데이터 흐름

```text
실 TurtleBot
  /tf, /tf_static
  /scan
  /image_raw 또는 /image_repub/compressed
  /camera_info
        |
        v
AMCL localization
  map -> odom -> base_scan 계열 TF
        |
        v
virtual_dynamic_obstacles
  /virtual_scan
  /virtual_obstacle_markers
  /virtual_monster_states
  /clear_nearest_virtual_obstacle
  /spawn_escape_virtual_obstacle
  /check_escape_reached
        |
        v
monster_image_overlay
  input: camera image, camera info, monster/escape states, TF
  output: /image_monster_base
        |
        v
image_hud
  input: /image_monster_base, /manual_hunt/progress
  output: /image_monster
        |
        v
rqt_image_view 또는 RViz2 Image display
```

## 공격 흐름

```text
keyboard f
  -> manual_hunt_keyboard
  -> /manual_hunt/attack
  -> manual_hunt_state
  -> /clear_nearest_virtual_obstacle
  -> virtual_dynamic_obstacles
  -> success면 kill_count 증가
  -> /manual_hunt/progress 갱신
  -> image_hud 화면 갱신
```

현재 기본 공격 판정은 `range` 모드입니다.

```yaml
clear_rule:
  attack_mode: range
  attack_range: 1.50
  attack_fov_deg: 100.0
```

즉 로봇 전방 FOV 안에 있고 중심 거리 `1.50m` 이내인 몬스터가 공격 후보입니다. `contact` 모드는 거의 닿아야 제거되는 모드이므로 실제 플레이에서는 기본값으로 쓰지 않습니다.

## 상태 모델

```text
HUNTING
  kill_count < target_kill_count

TARGET_REACHED
  kill_count >= target_kill_count
  escape_enabled=false

ESCAPE_PENDING
  kill_count >= target_kill_count
  escape_enabled=true
  escape goal active
  user drives manually to the goal

ESCAPED
  robot reached the active escape goal radius
  /image_monster shows MISSION CLEAR only
  zero /cmd_vel is published repeatedly
```

탈출 위치는 몬스터와 같은 map free-space 샘플링/TF/projection/occlusion/거리 스케일링 경로를 사용하되, `type: escape`와 `assets/escape_portal.png`를 사용합니다. 기본 가상 크기는 `radius=0.30`, `height=0.60`입니다.

## 화면 표시 기준

```text
/image_monster_base:
  카메라 + 몬스터/탈출 sprite

/image_monster:
  /image_monster_base + HUD
  ESCAPED 이후에는 카메라 대신 MISSION CLEAR 화면만 발행
```

플레이만 할 때는 `rqt_image_view /image_monster`로 충분합니다. RViz2는 `start_rviz:=true`로 켠 뒤 map, marker, TF를 디버깅할 때 사용합니다.
