# turtlebot_manual_hunt

실제 TurtleBot에서 가상 몬스터와 탈출 위치를 카메라 이미지 위에 표시하고, 키보드 수동 주행으로 공격/처치/탈출을 진행하는 ROS 2 Humble 패키지입니다.

## 포함 노드

- `auto_initial_pose`: AMCL `/initialpose` 자동 발행, x/y/yaw 런타임 보정 지원
- `virtual_dynamic_obstacles`: 지도 기반 가상 몬스터/탈출 위치 생성, marker/state 발행, clear/escape 서비스 제공
- `monster_image_overlay`: 카메라 이미지 위에 몬스터/탈출 sprite 합성, idle PNG frame sequence 지원
- `manual_hunt_state`: 공격 service proxy, 성공 공격 카운트, 탈출 생성/도착 상태 발행, `ESCAPED` 시 로봇 정지, `/manual_hunt/reset_mission` 제공
- `image_hud`: `/image_monster_base` 위에 카운트 HUD를 그리고, `ESCAPED` 시 `/image_monster`에 클리어 화면만 발행
- `manual_hunt_keyboard`: 키보드 수동 주행과 공격 요청, `ESCAPED` 이후 이동 입력 차단, `r` 재시작/`q` launch 종료 요청
- `shutdown_game`: `/manual_hunt/shutdown_game` 서비스로 launch/RViz 종료 요청 처리

## 기본 실행

워크스페이스 루트에서 실행합니다.

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select turtlebot_manual_hunt
source install/setup.bash

export REAL_MAP=/absolute/path/to/your_map.yaml

ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  initial_pose_x:=0.0 \
  initial_pose_y:=0.0 \
  initial_pose_yaw:=0.0
```

기본값은 `start_rviz:=false`입니다. 플레이 화면은 다음으로 확인합니다.

```bash
ros2 run rqt_image_view rqt_image_view /image_monster
```

RViz2가 필요하면 launch에 `start_rviz:=true`를 추가합니다.

키보드 조작은 별도 터미널에서 실행합니다.

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 run turtlebot_manual_hunt manual_hunt_keyboard
```

## Sprite assets

기본 idle frame sequence:

```text
assets/monster_idle/monster_000.png
assets/monster_idle/monster_001.png
...
```

탈출 위치 sprite:

```text
assets/escape_portal.png
```

탈출 위치는 몬스터와 같은 projection/occlusion/거리 기반 크기 계산을 사용하고, 이미지만 다르게 표시합니다. 기본 가상 크기(`radius: 0.30`, `height: 0.60`)는 몬스터와 비슷한 화면 느낌이 나도록 맞춰져 있습니다.

`ESCAPED` 이후에는 `/image_monster`에 카메라 화면이 아니라 `MISSION CLEAR` 화면만 표시됩니다. 이때 키보드 터미널에서 `r`을 누르면 미션만 리셋되고 launch는 유지됩니다. `q`는 `/manual_hunt/shutdown_game`을 호출해서 launch 종료를 요청합니다.

## 공격 판정 기본값

```yaml
clear_rule:
  attack_mode: range
  attack_range: 1.50
  attack_fov_deg: 100.0
  attack_margin: 0.12
```

`range` 모드는 중심 거리 기반 공격입니다. `contact` 모드는 거의 닿아야 하므로 현재 기본값으로 쓰지 않습니다.

## 맵 주의

전체 패키지 기준으로 binary PGM `P5` map 사용을 권장합니다. `virtual_dynamic_obstacles`의 map reader가 `P5`를 요구하기 때문입니다.

상태별 monster animation(`near`, `attackable`, `hit`, `dead`)은 다음 단계에서 추가합니다.
