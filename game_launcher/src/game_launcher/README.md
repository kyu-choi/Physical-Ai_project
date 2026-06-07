# game_launcher

수동 `escape_code_2`와 자동 `automode`를 하나의 웹 화면에서 선택하고 실행하는
ROS 2 Humble 패키지입니다.

## 제공 기능

- 첫 화면에서 수동/자동 모드 선택
- 선택한 워크스페이스의 launch 프로세스 실행
- 모드 전환 전 기존 launch에 SIGINT를 보내 정상 종료
- 수동모드 카메라 MJPEG, 방향 제어, 공격, 미션 재시작
- 자동모드 게임 상태, 시작, 리셋
- 자동모드 `/map` 점유격자, 로봇 TF, 몬스터, 별, 출구 웹 맵 표시

## 실행

두 대상 워크스페이스와 이 워크스페이스를 먼저 빌드한 뒤 실행합니다.

```bash
python3 -m pip install -r requirements.txt

source /opt/ros/humble/setup.bash
source install/setup.bash

ros2 launch game_launcher launcher.launch.py \
  manual_map:=/absolute/path/to/map.yaml
```

브라우저 자동 실행을 끄려면 `open_browser:=false`를 추가하고
`http://localhost:8080`으로 접속합니다.

## 주의

- 수동모드는 실제 TurtleBot bringup, 카메라, `/scan`, `/odom`, `/tf`가 먼저 필요합니다.
- 자동모드는 `automode/install/setup.bash`가 존재해야 시작할 수 있습니다.
- `game_launcher` 빌드 전 `automode/install/setup.bash`를 source해야 `game_msgs`를 사용할 수 있습니다.
- 자동 웹 맵은 `/map`, `map -> base_footprint` TF, `/game/monsters`, `/game/stars`,
  `/game/exit`가 들어오면 표시됩니다.
