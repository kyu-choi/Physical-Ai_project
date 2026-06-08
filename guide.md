# TurtleBot Monster Hunt

ROS 2 Humble, Gazebo, Nav2와 실제 TurtleBot을 하나의 웹페이지에서 실행하는 게임 프로젝트입니다.

- `automode`: Gazebo와 Nav2를 이용한 자동주행 게임
- `escape_code_2`: 실제 TurtleBot 수동주행 게임
- `game_launcher`: 모드 선택 및 게임 제어 웹페이지

이 문서의 명령어는 저장소를 어떤 경로와 폴더명으로 clone해도 사용할 수 있도록 작성되었습니다.

## 1. 권장 환경

```text
Ubuntu 22.04
ROS 2 Humble
Gazebo 11
Navigation2
TurtleBot3 패키지
Python 3
```

## 2. 저장소 Clone

저장소 이름과 clone 위치는 자유롭게 정할 수 있습니다. `<원하는폴더명>`도 자유롭게 변경할 수 있습니다.

```bash
git clone git@github.com:kyu-choi/Physical-Ai_project.git <원하는폴더명>
cd <원하는폴더명>
```

현재 Git 저장소의 실제 루트 경로를 자동으로 설정합니다.

```bash
export PROJECT_ROOT="$(git rev-parse --show-toplevel)"
echo "$PROJECT_ROOT"
```

새 터미널을 열 때마다 저장소 폴더로 이동한 후 위 `export` 명령을 다시 실행해야 합니다.

## 3. 의존성 설치

ROS 2 환경을 불러옵니다.

```bash
source /opt/ros/humble/setup.bash
```

이 PC에서 `rosdep`을 처음 사용하는 경우에만 실행합니다.

```bash
sudo rosdep init
rosdep update
```

이미 초기화되었다는 메시지가 나오면 `rosdep update`부터 실행합니다.

ROS 의존성 설치:

```bash
cd "$PROJECT_ROOT"

rosdep install \
  --from-paths automode/src escape_code_2/src game_launcher/src \
  --ignore-src -r -y
```

웹 서버 Python 의존성 설치:

```bash
python3 -m pip install -r "$PROJECT_ROOT/game_launcher/requirements.txt"
```

## 4. 전체 빌드

빌드는 `automode`, `escape_code_2`, `game_launcher` 순서로 진행합니다.

### 4-1. 자동모드 빌드

```bash
cd "$PROJECT_ROOT/automode"
source /opt/ros/humble/setup.bash
colcon build --symlink-install
```

### 4-2. 수동모드 빌드

```bash
cd "$PROJECT_ROOT/escape_code_2"
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select turtlebot_manual_hunt
```

### 4-3. Game Launcher 빌드

```bash
cd "$PROJECT_ROOT/game_launcher"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"

colcon build --symlink-install
```

## 5. 기본 실행

새 터미널에서 저장소 루트로 이동한 후 실행합니다.

```bash
cd <CLONE된_저장소_폴더>
export PROJECT_ROOT="$(git rev-parse --show-toplevel)"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"
source "$PROJECT_ROOT/game_launcher/install/setup.bash"

ros2 launch game_launcher launcher.launch.py \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml"
```

브라우저가 자동으로 열리지 않으면 다음 주소로 접속합니다.

```text
http://localhost:8080
```

기본 실행에서 자동모드는 다음 Nav2 파라미터 파일을 사용합니다.

```text
automode/src/mansions_of_ros/config/burger.yaml
```

## 6. Nav2 파라미터별 자동주행 테스트

`auto_nav2_params`를 생략하면 기본 `burger.yaml`이 사용됩니다.

### 기본

```bash
ros2 launch game_launcher launcher.launch.py \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml"
```

### A-스타

```bash
ros2 launch game_launcher launcher.launch.py \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  auto_nav2_params:="$PROJECT_ROOT/automode/src/mansions_of_ros/config/burger_astar.yaml"
```

### 다익스트라

```bash
ros2 launch game_launcher launcher.launch.py \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  auto_nav2_params:="$PROJECT_ROOT/automode/src/mansions_of_ros/config/burger_dijkstra.yaml"
```

### Smac 2D

```bash
ros2 launch game_launcher launcher.launch.py \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  auto_nav2_params:="$PROJECT_ROOT/automode/src/mansions_of_ros/config/burger_smac2d.yaml"
```

자동모드 랭킹에는 각 기록이 `기본`, `A-스타`, `다익스트라`, `Smac 2D`로 표시됩니다.
기록은 해당 브라우저의 `localStorage`에 저장됩니다.

## 7. 다른 맵 또는 파라미터 파일 사용

파일 경로는 반드시 절대경로로 전달하는 것을 권장합니다.

수동모드 맵 변경:

```bash
manual_map:="/절대경로/custom_map.yaml"
```

자동모드 Nav2 파라미터 변경:

```bash
auto_nav2_params:="/절대경로/custom_nav2_params.yaml"
```

임의의 Nav2 파일명을 사용하면 웹페이지 기록에도 해당 파일명이 표시됩니다.

## 8. 실제 TurtleBot 수동모드 준비

수동모드는 실제 TurtleBot bringup과 카메라가 먼저 실행되어 있어야 합니다.

노트북에서 다음 항목을 확인합니다.

```bash
source /opt/ros/humble/setup.bash

ros2 topic list | grep -E 'scan|odom|tf|camera|image'
ros2 topic hz /scan
ros2 topic echo /camera_info --once
```

주요 필요 토픽:

```text
/scan
/odom
/tf
/tf_static
/camera_info
/image_repub/compressed 또는 설정한 카메라 토픽
```

실제 TurtleBot과 노트북의 `ROS_DOMAIN_ID`도 동일해야 합니다.

## 9. 프로그램 종료

자동모드 웹페이지의 `END GAME` 버튼을 누르면 다음 작업이 실행됩니다.

- 진행 중인 웹 요청 중단
- 현재 게임 모드 종료
- ROS 2, Nav2, Gazebo 프로세스 정리
- 웹서버 종료 및 사용 중인 웹 포트 해제
- 웹페이지 닫기

터미널에서 직접 정리해야 하는 경우:

```bash
cd "$PROJECT_ROOT/automode"
bash clean_ros.sh
```

## 10. 코드 업데이트 후 다시 빌드

```bash
cd "$PROJECT_ROOT"
git pull
```

웹페이지 또는 `game_launcher`만 변경된 경우:

```bash
cd "$PROJECT_ROOT/game_launcher"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"

colcon build --symlink-install
```

`automode`가 변경된 경우:

```bash
cd "$PROJECT_ROOT/automode"
source /opt/ros/humble/setup.bash
colcon build --symlink-install
```

그 다음 `game_launcher`도 다시 빌드합니다.

## 11. 실행 확인

```bash
source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"
source "$PROJECT_ROOT/game_launcher/install/setup.bash"

ros2 pkg prefix mansions_of_ros
ros2 pkg prefix turtlebot_manual_hunt
ros2 pkg prefix game_launcher
```

각 명령이 현재 clone한 저장소 아래의 설치 경로를 출력하면 정상입니다.

## 12. 자주 발생하는 문제

### 포트 8080이 이미 사용 중인 경우

사용 중인 프로세스 확인:

```bash
sudo lsof -iTCP:8080 -sTCP:LISTEN -P -n
```

기존 서버를 유지해야 한다면 다른 포트로 실행합니다.

```bash
ros2 launch game_launcher launcher.launch.py \
  web_port:=8081 \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/speech.yaml"
```

접속 주소:

```text
http://localhost:8081
```

### 웹페이지 수정사항이 보이지 않는 경우

1. 이전에 실행 중인 웹서버를 종료합니다.
2. `game_launcher`를 다시 빌드합니다.
3. 브라우저에서 `Ctrl + Shift + R`로 강력 새로고침합니다.

### 수동모드 맵 오류

```bash
test -f "$PROJECT_ROOT/escape_code_2/cluster.yaml" && echo "map YAML OK"
test -f "$PROJECT_ROOT/escape_code_2/cluster.pgm" && echo "map image OK"
```

`cluster.yaml`의 `image:` 항목이 실제 이미지 파일을 가리켜야 합니다.

```yaml
image: cluster.pgm
```
