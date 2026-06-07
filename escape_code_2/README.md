# turtlebot_manual_hunt workspace

실제 TurtleBot 카메라 이미지 위에 가상 몬스터와 탈출 위치를 표시하고, 사용자가 키보드로 직접 주행하면서 몬스터를 잡고 탈출하는 ROS 2 Humble 워크스페이스입니다.

핵심 흐름은 다음입니다.

```text
TurtleBot camera/LiDAR/TF 토픽 수신
→ 노트북에서 AMCL localization 실행
→ /initialpose 자동 주입
→ map 기준 가상 몬스터 랜덤 생성
→ 카메라 이미지 위에 monster sprite overlay
→ rqt_image_view 또는 RViz2에서 /image_monster 확인
→ keyboard로 /cmd_vel 수동 조작
→ f 키로 /manual_hunt/attack 호출
→ 성공 공격만 kill_count 증가
→ 목표 처치 수 달성 시 탈출 위치 랜덤 생성
→ 탈출 위치 접근 시 ESCAPED 상태
→ /image_monster에 MISSION CLEAR 화면만 표시
→ /cmd_vel zero Twist 반복 발행으로 로봇 정지
→ r 키로 미션 재시작 또는 q 키로 launch 종료 요청
```

## 현재 지원 범위

```text
수동 주행/수동 공격
AMCL 초기 위치 자동 주입
초기 위치 x/y/yaw 런타임 파라미터 보정 및 재발행
map free-space 기반 몬스터 랜덤 스폰
map free-space 기반 탈출 위치 랜덤 스폰
몬스터/탈출 위치 camera overlay
벽 뒤 몬스터/탈출 위치 occlusion 처리
idle PNG frame sequence
kill count HUD
ESCAPED 이후 MISSION CLEAR 화면
ESCAPED 이후 r 키 미션 재시작
q 키 launch/RViz 종료 요청
```

아직 의도적으로 제외한 범위입니다.

```text
Nav2 planner/controller 기반 자동 주행
자동 몬스터 추적/자동 사냥
실제 객체 인식
상태별 monster animation(near, attackable, hit, dead)
```

## 빠른 실행

TurtleBot 쪽 camera bringup과 compressed image republish를 먼저 실행한 뒤, 노트북에서 다음을 실행합니다.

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

기본값은 `start_rviz:=false`입니다. 실제 플레이 화면은 `rqt_image_view`로 `/image_monster`를 보면 충분합니다.

```bash
ros2 run rqt_image_view rqt_image_view /image_monster
```

키보드 조작은 별도 터미널에서 실행합니다.

```bash
cd <your_new_hunt_workspace>
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 run turtlebot_manual_hunt manual_hunt_keyboard
```

RViz2에서 map/marker/TF까지 디버깅하려면 launch 때만 켭니다.

```bash
ros2 launch turtlebot_manual_hunt real_manual_hunt_demo.launch.py \
  map_yaml:=$REAL_MAP \
  start_rviz:=true \
  initial_pose_x:=0.0 \
  initial_pose_y:=0.0 \
  initial_pose_yaw:=0.0
```

## 맵 파일 주의

현재 커스텀 몬스터 스폰 로직은 binary PGM, 즉 `P5` map image를 기준으로 동작합니다. `map.yaml`의 `image:`는 `.pgm` 파일을 가리키는 구성이 가장 안전합니다.

```yaml
image: my_map.pgm
resolution: 0.05
origin: [0.0, 0.0, 0.0]
```

Nav2 map_server가 다른 이미지 형식을 읽을 수 있더라도, 이 패키지의 커스텀 spawn/occlusion 로직까지 같이 쓰려면 PGM map을 사용해야 합니다.

## 주요 조작

```text
w/x     전진/후진
a/d     좌회전/우회전
s/space 정지
f       공격
r       사냥 중: 각속도 증가 / ESCAPED 이후: 미션 재시작
v       각속도 감소
e/c     선속도 증가/감소
q       /manual_hunt/shutdown_game 호출 후 launch 종료 요청
Ctrl+C  키보드 터미널만 강제 종료
```

## 주요 문서

- [docs/COMMANDS.md](docs/COMMANDS.md): TurtleBot/노트북 실행 명령어
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): 전체 구조와 데이터 흐름
- [docs/CONFIGURATION_REFERENCE.md](docs/CONFIGURATION_REFERENCE.md): launch/YAML 설정
- [docs/NODE_REFERENCE.md](docs/NODE_REFERENCE.md): 노드별 역할
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md): 문제 확인 순서
