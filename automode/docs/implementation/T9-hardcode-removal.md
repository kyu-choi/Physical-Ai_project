# T9 구현 로그 — 환경 하드코딩 제거

## 수용 기준 통과 근거

### 테스트 1: 기본값 (maze_map.yaml)
```
ros2 launch mansions_of_ros game.launch.py open_rviz:=false
→ [monster_manager]: 맵 로드 완료: 209x173 px, 해상도=0.05m, 월드 범위 x=[-4.11, 6.34] y=[-3.81, 4.84]
```

### 테스트 2: 다른 맵 (test_room.yaml) + 커스텀 좌표
```
ros2 launch mansions_of_ros game.launch.py open_rviz:=false \
  map_yaml:=/home/erdos/Downloads/workspace/turtlebot3_ws/map/test_room.yaml \
  spawn_x:=-2.0 spawn_y:=-2.5 exit_x:=2.0 exit_y:=2.5

→ [monster_manager]: 맵 로드 완료: 132x142 px, 해상도=0.05m, 월드 범위 x=[-3.66, 2.94] y=[-3.34, 3.76]

ros2 param get /monster_manager map_yaml      → /home/erdos/.../map/test_room.yaml
ros2 param get /monster_manager robot_spawn_x → -2.0
ros2 param get /monster_manager robot_spawn_y → -2.5
ros2 param get /game_manager exit_x           → 2.0
ros2 param get /game_manager exit_y           → 2.5
ros2 param get /collision_monitor exit_x      → 2.0
ros2 param get /viz_node exit_y               → 2.5
```

### smoke test
PASS=15, FAIL=0 (기본 설정 실행 시)

## 변경 파일 목록

| 파일 | 변경 내용 |
|------|-----------|
| `launch/game.launch.py` | map_yaml, spawn_x/y, exit_x/y launch 인자 추가. 기본값은 workspace root의 map/maze_map.yaml |
| `mansions_of_ros/monster_manager.py` | map_yaml, robot_spawn_x/y를 ROS 파라미터 우선으로 |
| `mansions_of_ros/game_manager.py` | exit_x/y를 ROS 파라미터 우선으로 |
| `mansions_of_ros/collision_monitor.py` | exit_x/y를 ROS 파라미터 우선으로 |
| `mansions_of_ros/viz_node.py` | exit_x/y를 ROS 파라미터 우선으로 |
| `config/mansions_params.yaml` | map_yaml 절대경로 → 빈 문자열 (launch 인자로 주입) |

## 설계 결정

- **기본값 계산**: launch 파일에서 `get_package_share_directory('mansions_of_ros')` 경로에서 4단계 위(workspace root)를 계산해 `map/maze_map.yaml`을 기본값으로 사용. colcon 표준 설치 구조(`install/<pkg>/share/<pkg>`) 가정.
- **우선순위**: ROS 파라미터(launch 인자) > YAML config 값. `declare_parameter(name, yaml_default)`로 YAML 값을 기본값으로 등록하되, launch 인자가 있으면 override됨.
- **initialpose**: robot_spawn_x/y 인자를 노출해 사용자가 initialpose를 동일 좌표로 설정할 수 있게 함. 별도 파라미터로 분리하지 않음(nav2 외부 의존).

## 다른 맵 사용 방법

```bash
ros2 launch mansions_of_ros game.launch.py \
  map_yaml:=/path/to/your_map.yaml \
  spawn_x:=<로봇 초기 X> \
  spawn_y:=<로봇 초기 Y> \
  exit_x:=<출구 X> \
  exit_y:=<출구 Y>

# initialpose도 spawn 좌표에 맞게 설정
ros2 topic pub --times 5 /initialpose geometry_msgs/msg/PoseWithCovarianceStamped '{
  header: {frame_id: "map"},
  pose: {pose: {position: {x: <spawn_x>, y: <spawn_y>}, orientation: {w: 1.0}},
         covariance: [0.25,0,0,0,0,0,0,0.25,...,0.069]}}'
```
