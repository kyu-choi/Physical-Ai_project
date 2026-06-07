# Troubleshooting

## 빌드가 안 될 때

기본 확인:

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select turtlebot_manual_hunt
source install/setup.bash
ros2 pkg executables turtlebot_manual_hunt
```

정상 실행 파일에는 `shutdown_game`도 포함되어야 합니다.

```text
auto_initial_pose
image_hud
manual_hunt_keyboard
manual_hunt_state
monster_image_overlay
shutdown_game
virtual_dynamic_obstacles
```

`nav2_bringup`, `cv_bridge`, `image_transport`, `python3-opencv`, `python3-numpy`, `python3-yaml` 같은 의존성이 없으면 launch 또는 노드 실행에서 실패합니다.

## 맵을 못 읽을 때

증상:

```text
AMCL/map_server가 실패한다
몬스터 spawn이 안 된다
overlay occlusion이 꺼지거나 경고가 난다
Only binary PGM(P5) maps are supported 경고/에러가 난다
```

확인:

```bash
ls -l $REAL_MAP
sed -n '1,20p' $REAL_MAP
```

현재 전체 패키지 기준으로는 binary PGM `P5` map을 쓰는 것이 맞습니다. `map.yaml`의 `image:`가 상대 경로라면 `.pgm` 파일은 yaml 파일 기준 상대 위치에 있어야 합니다.

```yaml
image: my_map.pgm
resolution: 0.05
origin: [0.0, 0.0, 0.0]
```

## 몬스터가 안 생길 때

가장 흔한 원인:

```text
AMCL 초기 위치가 잡히지 않음
map -> base_scan TF가 없음
맵 free space가 부족함
require_robot_tf_for_spawn=true인데 로봇 TF를 아직 못 받음
map image가 P5 PGM이 아님
```

확인:

```bash
ros2 topic echo /virtual_monster_states --once --field data --full-length
ros2 run tf2_ros tf2_echo map base_scan
ros2 topic echo /initialpose --once
ros2 topic echo /amcl_pose --once
```

초기 위치 자동 주입 상태:

```bash
ros2 node info /manual_hunt_auto_initial_pose
ros2 param get /manual_hunt_auto_initial_pose x
ros2 param get /manual_hunt_auto_initial_pose y
ros2 param get /manual_hunt_auto_initial_pose yaw
```

위치가 틀렸다면 런타임에서 바로 보정합니다.

```bash
ros2 param set /manual_hunt_auto_initial_pose x 1.20
ros2 param set /manual_hunt_auto_initial_pose y -0.35
ros2 param set /manual_hunt_auto_initial_pose yaw 1.57
ros2 service call /manual_hunt/republish_initial_pose std_srvs/srv/Trigger {}
```

그래도 안 잡히면 RViz2를 켜고 `2D Pose Estimate`로 한 번 직접 잡은 뒤, 그때의 시작 좌표를 launch 인자로 옮기는 방식이 안전합니다.

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  start_rviz:=true \
  auto_initial_pose:=false
```

## 이미지가 안 나올 때

최종 이미지 확인:

```bash
ros2 topic hz /image_monster
```

HUD 전 이미지 확인:

```bash
ros2 topic hz /image_monster_base
```

입력 이미지 확인:

```bash
ros2 topic list | grep -E 'image|camera'
ros2 topic hz /image_repub/compressed
ros2 topic hz /image_repub/raw
ros2 topic echo /camera_info --once
```

compressed mode이면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  use_compressed_image:=true \
  compressed_image_topic:=/image_repub/compressed
```

raw mode이면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  use_compressed_image:=false \
  image_topic:=/image_raw
```

## 몬스터나 출구가 이미지에 안 보일 때

확인할 것:

```text
/virtual_monster_states에 alive monster 또는 type: escape가 있는가
/camera_info가 들어오는가
map -> base_scan -> camera TF가 있는가
occlusion 때문에 숨겨지는가
오브젝트가 카메라 뒤쪽에 있지는 않은가
```

명령:

```bash
ros2 topic echo /virtual_monster_states --once --field data --full-length
ros2 topic echo /camera_info --once
ros2 run tf2_ros tf2_echo map camera
ros2 run tf2_ros tf2_echo base_scan camera
```

occlusion을 잠시 끄고 확인:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  occlusion_enabled:=false
```

debug 로그가 너무 많으면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  debug_skip_reasons:=false
```

## 공격했는데 카운트가 안 올라갈 때

중요: 반드시 `/manual_hunt/attack`을 호출해야 카운트가 올라갑니다.

정상 공격 흐름:

```text
manual_hunt_keyboard f
  -> /manual_hunt/attack
  -> manual_hunt_state
  -> /clear_nearest_virtual_obstacle
  -> success면 kill_count 증가
```

확인:

```bash
ros2 service list | grep -E 'attack|clear'
ros2 topic echo /manual_hunt/progress
```

수동 공격:

```bash
ros2 service call /manual_hunt/attack std_srvs/srv/Trigger {}
```

현재 기본 공격 판정은 다음입니다.

```yaml
clear_rule:
  attack_mode: range
  attack_range: 1.50
  attack_fov_deg: 100.0
  attack_margin: 0.12
```

실패 메시지가 `no clearable virtual obstacle`이면 보통 전방 FOV, 거리, 또는 방향 조건을 만족하지 못한 것입니다.

더 쉽게 테스트하려면 다음처럼 조정합니다.

```yaml
clear_rule:
  attack_mode: range
  attack_range: 1.80
  attack_fov_deg: 140.0
```

주의: `attack_mode: contact`로 바꾸면 `attack_range`가 커도 surface gap 조건 때문에 거의 붙어야 공격됩니다.

## ESCAPED 후 화면이 안 바뀔 때

확인:

```bash
ros2 topic echo /manual_hunt/status --once
ros2 topic echo /manual_hunt/progress --once
ros2 topic hz /image_monster
```

`manual_hunt.yaml`에서 다음 값이 맞는지 봅니다.

```yaml
manual_hunt_image_hud:
  ros__parameters:
    clear_screen_enabled: true
    clear_screen_status: ESCAPED
```

## r 키로 재시작이 안 될 때

`r` 키는 `ESCAPED` 상태 이후에만 미션 재시작으로 동작합니다. 사냥 중에는 각속도 증가입니다.

수동 호출로 먼저 확인합니다.

```bash
ros2 service call /manual_hunt/reset_mission std_srvs/srv/Trigger {}
ros2 topic echo /manual_hunt/status --once
ros2 topic echo /manual_hunt/progress --once
```

서비스가 없다면 `manual_hunt_state`가 실행 중인지 확인합니다.

```bash
ros2 node list | grep manual_hunt_state
ros2 service list | grep reset_mission
```

## q 키로 launch가 안 꺼질 때

`q` 키는 `/manual_hunt/shutdown_game` 서비스를 호출합니다. 먼저 서비스가 있는지 확인합니다.

```bash
ros2 service list | grep shutdown_game
ros2 service call /manual_hunt/shutdown_game std_srvs/srv/Trigger {}
```

`enable_keyboard_shutdown_game:=false`로 실행했거나 `shutdown_game` 노드가 없으면 키보드만 종료될 수 있습니다.

```bash
ros2 node list | grep manual_hunt_shutdown_game
ros2 param get /manual_hunt_keyboard shutdown_game_on_q
```

키보드만 끄고 launch를 유지하고 싶으면 `Ctrl+C`를 사용합니다.

## 로봇이 움직이지 않을 때

확인:

```bash
ros2 topic echo /cmd_vel
```

키보드 터미널에서 `w`, `a`, `d`, `x`를 눌렀을 때 `/cmd_vel`이 나오는지 봅니다.

TurtleBot 쪽에서 실제 속도 명령 토픽이 `/cmd_vel`이 아니라면:

```bash
ros2 run turtlebot_manual_hunt manual_hunt_keyboard --ros-args \
  -p cmd_vel_topic:=/다른/cmd_vel
```

`ESCAPED` 이후에는 이동/공격 입력이 의도적으로 막힙니다. 이때는 `r`로 재시작하거나 `q`로 종료합니다.

## RViz2가 안 뜨거나 필요 없을 때

기본값은 `start_rviz:=false`입니다. 따라서 RViz2가 안 뜨는 것이 정상입니다.

RViz2를 켜려면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  start_rviz:=true
```

플레이 화면만 필요하면 RViz2 대신 rqt로 충분합니다.

```bash
ros2 run rqt_image_view rqt_image_view /image_monster
```

## camera TF가 안 맞을 때

증상:

```text
몬스터가 엉뚱한 위치에 보임
몬스터가 화면 밖으로 튐
출구 이미지가 이상한 위치에 보임
TF lookup 경고가 남
```

확인:

```bash
ros2 run tf2_ros tf2_echo base_scan camera
ros2 run tf2_ros tf2_echo map camera
```

로봇이 camera TF를 이미 발행한다면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  publish_static_camera_tf:=false
```

임시 static TF를 조정하려면:

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  camera_tf_x:=0.08 \
  camera_tf_y:=0.00 \
  camera_tf_z:=0.10 \
  camera_tf_yaw:=0.0
```
