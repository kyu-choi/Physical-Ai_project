# Commands

실제 TurtleBot에서 수동 이미지 사냥을 실행하기 위한 복붙용 명령어입니다. 맵 경로는 사람마다 다르므로 절대경로를 직접 지정합니다.

## 0. 공통 전제

노트북에서 사용할 map을 먼저 지정합니다.

```bash
export REAL_MAP=/absolute/path/to/your_map.yaml
```

현재 커스텀 몬스터 스폰 로직은 binary PGM, 즉 `P5` map image를 기준으로 동작합니다. `map.yaml` 내부의 `image:`는 `.pgm` 파일을 가리키는 구성이 가장 안전합니다.

예:

```text
/home/user/maps/my_map.yaml
/home/user/maps/my_map.pgm
```

```yaml
image: my_map.pgm
resolution: 0.05
origin: [0.0, 0.0, 0.0]
```

## 1. TurtleBot 쪽 실행

### 1-1. TurtleBot bringup + camera

TurtleBot에서 실행합니다.

```bash
source /opt/ros/humble/setup.bash
cd ~/Workspace/ros2_ws
source install/setup.bash

ros2 launch my_robot_bringup camera_robot.launch.py
```

### 1-2. raw image를 compressed image로 republish

TurtleBot의 새 터미널에서 실행합니다.

```bash
source /opt/ros/humble/setup.bash
cd ~/Workspace/ros2_ws
source install/setup.bash

ros2 run image_transport republish raw compressed \
  --ros-args \
  -r in:=/image_raw \
  -r out/compressed:=/image_repub/compressed
```

TurtleBot에서 확인합니다.

```bash
ros2 topic list | grep image
ros2 topic echo /image_raw --once --field header.frame_id
ros2 topic echo /image_repub/compressed --once --field format
```

## 2. 노트북 워크스페이스 빌드

노트북에서 실행합니다.

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select turtlebot_manual_hunt
source install/setup.bash
```

빌드 결과 확인:

```bash
ros2 pkg prefix turtlebot_manual_hunt
ros2 pkg executables turtlebot_manual_hunt
```

정상 실행 파일 목록:

```text
turtlebot_manual_hunt auto_initial_pose
turtlebot_manual_hunt image_hud
turtlebot_manual_hunt manual_hunt_keyboard
turtlebot_manual_hunt manual_hunt_state
turtlebot_manual_hunt monster_image_overlay
turtlebot_manual_hunt shutdown_game
turtlebot_manual_hunt virtual_dynamic_obstacles
```

## 3. 노트북에서 TurtleBot 토픽 수신 확인

```bash
ros2 topic list | grep -E 'image|camera|scan|odom|tf'
ros2 topic hz /scan
ros2 topic hz /image_repub/compressed
ros2 topic echo /camera_info --once
```

## 4. 기본 플레이 실행

노트북 터미널 1에서 launch를 실행합니다. 기본값은 `start_rviz:=false`입니다.

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
source install/setup.bash
export REAL_MAP=/absolute/path/to/your_map.yaml

ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  use_compressed_image:=true \
  compressed_image_topic:=/image_repub/compressed \
  raw_image_topic:=/image_repub/raw \
  camera_info_topic:=/camera_info \
  camera_frame:=camera \
  scan_frame:=base_scan \
  initial_pose_x:=0.0 \
  initial_pose_y:=0.0 \
  initial_pose_yaw:=0.0 \
  use_sim_time:=false
```

이 launch는 다음을 실행합니다.

```text
AMCL localization
auto_initial_pose
compressed -> raw image republish
virtual_dynamic_obstacles
monster_image_overlay
manual_hunt_state
image_hud
shutdown_game
```

Nav2 planner/controller, 자동 사냥, 자동 순찰은 실행하지 않습니다. RViz2도 기본값으로는 실행하지 않습니다.

## 5. 플레이 화면 확인

기본 플레이 화면은 `/image_monster`입니다.

```bash
ros2 run rqt_image_view rqt_image_view /image_monster
```

중간 결과를 보고 싶으면 rqt에서 다음 토픽도 확인할 수 있습니다.

```text
/image_monster_base
/image_repub/raw
```

## 6. RViz2 디버깅 모드

RViz2는 map, marker, TF, robot pose를 확인할 때만 켭니다.

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  start_rviz:=true \
  initial_pose_x:=0.0 \
  initial_pose_y:=0.0 \
  initial_pose_yaw:=0.0
```

RViz2가 필요 없으면 인자를 생략하면 됩니다. 기본값이 이미 `false`입니다.

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP
```

## 7. 초기 위치 자동 주입/TF 확인

기본 launch는 `/initialpose`를 자동 발행합니다. AMCL이 아직 `/initialpose`를 subscribe하지 않은 타이밍을 피하기 위해 subscriber가 생길 때까지 기다린 뒤 여러 번 발행합니다.

```text
initial_pose_wait_for_subscriber:=true
initial_pose_repeat_count:=20
initial_pose_publish_period_sec:=0.5
initial_pose_stop_when_tf_available:=false
```

`initial_pose_x/y/yaw`는 사용하는 map의 실제 시작 위치에 맞춰 바꿔야 합니다.

런타임에서 시작 위치를 보정하려면 launch를 다시 켜지 않고 파라미터를 바꿀 수 있습니다.

```bash
ros2 param set /manual_hunt_auto_initial_pose x 1.20
ros2 param set /manual_hunt_auto_initial_pose y -0.35
ros2 param set /manual_hunt_auto_initial_pose yaw 1.57
```

위 파라미터 변경은 기본적으로 `/initialpose` 재발행을 자동 트리거합니다. 그래도 다시 강제로 넣고 싶으면 다음 서비스를 호출합니다.

```bash
ros2 service call /manual_hunt/republish_initial_pose std_srvs/srv/Trigger {}
```

확인 명령어:

```bash
ros2 topic echo /initialpose --once
ros2 topic echo /amcl_pose --once
ros2 run tf2_ros tf2_echo map base_scan
ros2 run tf2_ros tf2_echo map camera
```

자동 초기 위치 주입을 끄고 RViz에서 직접 찍으려면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  auto_initial_pose:=false \
  start_rviz:=true
```

## 8. 키보드 수동 주행 + 공격

노트북 터미널 2에서 실행합니다.

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
source install/setup.bash

ros2 run turtlebot_manual_hunt manual_hunt_keyboard
```

키:

```text
w       forward
x       backward
a       turn left
d       turn right
s/space stop
f       attack
q       request game launch shutdown
e       increase linear speed
c       decrease linear speed
r       increase angular speed while hunting / restart mission after ESCAPED
v       decrease angular speed
Ctrl+C  quit keyboard only
```

`f` 키는 `/manual_hunt/attack`을 호출합니다. 직접 `/clear_nearest_virtual_obstacle`을 호출하면 kill count가 증가하지 않습니다.

현재 기본 공격 판정:

```yaml
clear_rule:
  attack_mode: range
  attack_range: 1.50
  attack_fov_deg: 100.0
  attack_margin: 0.12
```

`range` 모드는 로봇 전방 FOV 안에 있고 중심 거리 `attack_range` 이내인 몬스터를 제거 후보로 봅니다. `contact` 모드는 거의 닿아야 하므로 현재 기본으로 사용하지 않습니다.

## 9. 처치 수/몬스터 수 변경

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  target_kill_count:=5 \
  spawned_monster_count:=3
```

의미:

```text
target_kill_count     총 몇 마리 잡으면 탈출 단계로 넘어갈지
spawned_monster_count 동시에 몇 마리 유지할지
```

예를 들어 `target_kill_count:=10 spawned_monster_count:=3`이면 동시에 3마리 정도가 유지되고, 성공 공격 10회가 될 때까지 진행합니다.

## 10. 탈출 위치 생성/도착 확인

`target_kill_count`를 채우면 `manual_hunt_state`가 `/spawn_escape_virtual_obstacle`을 호출합니다. `virtual_dynamic_obstacles`는 map free-space에서 탈출 위치를 랜덤으로 하나 생성하고, `/virtual_monster_states`에 `type: escape` 오브젝트로 함께 발행합니다.

카메라 overlay는 이 오브젝트를 몬스터와 같은 projection/occlusion/거리 스케일링 로직으로 그리되, 이미지만 `assets/escape_portal.png`를 사용합니다.

출구 기본 가상 크기:

```yaml
escape_goal:
  radius: 0.30
  height: 0.60
```

진행 상태 확인:

```bash
ros2 topic echo /manual_hunt/progress --once
ros2 topic echo /virtual_monster_states --once --field data --full-length
```

수동으로 탈출 위치를 생성하려면:

```bash
ros2 service call /spawn_escape_virtual_obstacle std_srvs/srv/Trigger {}
```

탈출 위치 도착 판정 확인:

```bash
ros2 service call /check_escape_reached std_srvs/srv/Trigger {}
```

탈출 위치를 제거하려면:

```bash
ros2 service call /reset_escape_virtual_obstacle std_srvs/srv/Trigger {}
```

상태 흐름:

```text
HUNTING
→ 목표 처치 수 달성
→ ESCAPE_PENDING + 탈출 위치 랜덤 생성
→ 로봇이 탈출 위치 반경에 들어감
→ ESCAPED
→ /image_monster는 카메라 화면 대신 MISSION CLEAR 화면만 표시
→ /cmd_vel zero Twist 반복 발행으로 로봇 정지
→ r: 미션만 재시작
→ q: launch 종료 요청
```

## 11. 미션 재시작

미션을 수동으로 재시작하려면:

```bash
ros2 service call /manual_hunt/reset_mission std_srvs/srv/Trigger {}
```

이 서비스는 다음을 수행합니다.

```text
kill_count 초기화
status를 HUNTING으로 변경
탈출 위치 제거
몬스터 랜덤 재스폰
MISSION CLEAR 화면 해제
```

키보드 노드에서는 `ESCAPED` 이후 `r` 키가 이 서비스를 호출합니다.

## 12. launch 종료

키보드 터미널에서 `q`를 누르면 `/manual_hunt/shutdown_game` 서비스를 호출합니다. 이 서비스는 launch 쪽에 떠 있는 `manual_hunt_shutdown_game` 노드가 처리하고, launch 부모 프로세스에 `SIGINT`를 보내 전체 launch 종료를 요청합니다.

수동 확인:

```bash
ros2 service call /manual_hunt/shutdown_game std_srvs/srv/Trigger {}
```

키보드만 종료하고 launch는 유지하고 싶으면 키보드 터미널에서 `Ctrl+C`를 사용합니다.

## 13. PNG frame sequence 확인/튜닝

기본 sprite animation 경로:

```text
assets/monster_idle/monster_000.png
assets/monster_idle/monster_001.png
...
```

현재는 idle frame sequence만 지원합니다. 상태별 animation인 `near`, `attackable`, `hit`, `dead`는 다음 단계로 분리합니다.

frame sequence 파라미터 확인:

```bash
ros2 param get /manual_hunt_monster_image_overlay sprite_sequence_enabled
ros2 param get /manual_hunt_monster_image_overlay sprite_sequence_dir
ros2 param get /manual_hunt_monster_image_overlay sprite_sequence_pattern
ros2 param get /manual_hunt_monster_image_overlay sprite_sequence_fps
```

FPS 변경:

```bash
ros2 param set /manual_hunt_monster_image_overlay sprite_sequence_fps 8.0
```

## 14. 상태 확인

```bash
ros2 node list
ros2 topic echo /manual_hunt/progress
ros2 topic echo /manual_hunt/status
ros2 topic echo /manual_hunt/kill_count
ros2 topic echo /manual_hunt/remaining
ros2 topic echo /virtual_monster_states --once --field data --full-length
ros2 topic hz /image_monster
```

공격 서비스 수동 호출:

```bash
ros2 service call /manual_hunt/attack std_srvs/srv/Trigger {}
```

실제 clear service 직접 호출:

```bash
ros2 service call /clear_nearest_virtual_obstacle std_srvs/srv/Trigger {}
```

주의: 직접 clear service를 호출하면 `manual_hunt_state`가 성공 횟수를 알 수 없습니다.

## 15. HUD 옵션

HUD 끄기:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  show_hud:=false
```

HUD를 끄면 최종 `/image_monster`는 발행되지 않습니다. 이 경우 `/image_monster_base`를 확인합니다.

클리어 화면 문구 변경:

```bash
ros2 param set /manual_hunt_image_hud clear_screen_title "CLEAR"
ros2 param set /manual_hunt_image_hud clear_screen_subtitle "ESCAPED"
ros2 param set /manual_hunt_image_hud clear_screen_message "Press r to restart or q to close game."
```

## 16. 카메라 TF 조정

현재 launch는 기본적으로 `base_scan -> camera` static TF를 발행합니다.

```text
x=0.08, y=0.00, z=0.10
roll=0.0, pitch=0.0, yaw=0.0
```

카메라 장착 위치를 보정하려면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  camera_tf_x:=0.08 \
  camera_tf_y:=0.00 \
  camera_tf_z:=0.10 \
  camera_tf_roll:=0.0 \
  camera_tf_pitch:=0.0 \
  camera_tf_yaw:=0.0
```

로봇이 이미 정확한 camera TF를 발행한다면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  publish_static_camera_tf:=false
```

## 17. 문제 확인 순서

```bash
ros2 topic hz /image_repub/compressed
ros2 topic hz /image_repub/raw
ros2 topic hz /image_monster_base
ros2 topic hz /image_monster
ros2 topic echo /camera_info --once
ros2 run tf2_ros tf2_echo map camera
ros2 topic echo /virtual_monster_states --once --field data --full-length
ros2 topic echo /manual_hunt/progress --once
```
