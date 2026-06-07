# 4242project Clone 후 설치 및 실행 가이드

이 문서는 다른 사용자가 Git 저장소를 clone한 뒤 `TurtleBot Monster Hunt` 웹 게임을
실행하기 위해 필요한 명령어를 순서대로 정리합니다.

## 환경

권장 환경:

```text
Ubuntu 22.04
ROS 2 Humble
Gazebo 11
Navigation2
TurtleBot3 관련 패키지
```

프로젝트 구성:

```text
4242project/
├── automode/        # Gazebo + Nav2 자동모드
├── escape_code_2/   # 실제 TurtleBot 수동모드
└── game_launcher/   # 수동/자동모드 통합 웹 런처
```

---

## 1. 저장소 Clone

`<GITHUB_REPOSITORY_URL>`을 실제 저장소 주소로 변경합니다.

```bash
mkdir -p ~/workspace
cd ~/workspace

git clone <GITHUB_REPOSITORY_URL> 4242project
cd 4242project
```

이후 명령에서 사용할 프로젝트 경로를 설정합니다.

```bash
export PROJECT_ROOT="$HOME/workspace/4242project"
```

필수 파일이 정상적으로 clone되었는지 확인합니다.

```bash
test -f "$PROJECT_ROOT/automode/src/mansions_of_ros/launch/full_system.launch.py" \
  && echo "automode OK"

test -f "$PROJECT_ROOT/escape_code_2/src/turtlebot_manual_hunt/launch/real_manual_hunt_demo.launch.py" \
  && echo "manual mode OK"

test -f "$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  && echo "manual map YAML OK"

test -f "$PROJECT_ROOT/escape_code_2/cluster.pgm" \
  && echo "manual map image OK"

test -f "$PROJECT_ROOT/game_launcher/src/game_launcher/launch/launcher.launch.py" \
  && echo "game launcher OK"
```

모든 항목에 `OK`가 출력되어야 합니다.

---

## 2. ROS 환경 및 의존성 설치

ROS 2 Humble 환경을 불러옵니다.

```bash
source /opt/ros/humble/setup.bash
```

처음 `rosdep`을 사용하는 PC에서만 다음 명령을 실행합니다.

```bash
sudo rosdep init
```

이미 초기화되어 있다는 메시지가 나오면 그대로 다음 단계로 넘어갑니다.

```bash
rosdep update
```

프로젝트의 ROS 의존성을 설치합니다.

```bash
cd "$PROJECT_ROOT"

rosdep install \
  --from-paths automode/src escape_code_2/src game_launcher/src \
  --ignore-src -r -y
```

웹 서버 Python 의존성을 설치합니다.

```bash
cd "$PROJECT_ROOT/game_launcher"
python3 -m pip install -r requirements.txt
```

---

## 3. 자동모드 빌드

자동모드에는 `game_msgs`, Gazebo, Nav2 및 게임 노드가 포함되어 있습니다.

```bash
cd "$PROJECT_ROOT/automode"

source /opt/ros/humble/setup.bash
colcon build --symlink-install
```

빌드 결과를 확인합니다.

```bash
test -f "$PROJECT_ROOT/automode/install/setup.bash" \
  && echo "automode build OK"
```

---

## 4. 수동모드 빌드

```bash
cd "$PROJECT_ROOT/escape_code_2"

source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select turtlebot_manual_hunt
```

빌드 결과를 확인합니다.

```bash
test -f "$PROJECT_ROOT/escape_code_2/install/setup.bash" \
  && echo "manual mode build OK"
```

---

## 5. Game Launcher 빌드

`game_launcher`는 자동모드의 `game_msgs`를 사용하므로 반드시 자동모드와 수동모드
환경을 먼저 불러옵니다.

```bash
cd "$PROJECT_ROOT/game_launcher"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"

colcon build --symlink-install
```

빌드 결과를 확인합니다.

```bash
test -f "$PROJECT_ROOT/game_launcher/install/setup.bash" \
  && echo "game launcher build OK"
```

---

## 6. Game Launcher 실행

새 터미널을 열고 다음 명령을 실행합니다.

```bash
export PROJECT_ROOT="$HOME/workspace/4242project"

cd "$PROJECT_ROOT/game_launcher"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"
source "$PROJECT_ROOT/game_launcher/install/setup.bash"

ros2 launch game_launcher launcher.launch.py \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_workspace:="$PROJECT_ROOT/escape_code_2"
```

브라우저가 자동으로 열리지 않으면 다음 주소로 접속합니다.

```text
http://localhost:8080
```

사용되는 맵:

```text
자동모드: automode/src/mansions_of_ros/map/maze_map.yaml
수동모드: escape_code_2/cluster.yaml
```

---

## 7. 수동모드 실행 전 실제 TurtleBot 준비

수동모드는 실제 TurtleBot의 bringup과 카메라가 먼저 실행되어야 합니다.

노트북에서 다음 토픽을 받을 수 있는지 확인합니다.

```bash
source /opt/ros/humble/setup.bash

ros2 topic list | grep -E 'scan|odom|tf|camera|image'
ros2 topic hz /scan
ros2 topic echo /camera_info --once
```

필요한 주요 토픽:

```text
/scan
/odom
/tf
/tf_static
/camera_info
/image_repub/compressed 또는 설정한 카메라 토픽
```

토픽이 보이지 않으면 실제 TurtleBot bringup과 카메라 실행 상태, 네트워크,
`ROS_DOMAIN_ID`를 먼저 확인합니다.

---

## 8. 실행 확인

Game Launcher 실행 터미널을 유지한 상태에서 새 터미널을 열고 확인합니다.

```bash
export PROJECT_ROOT="$HOME/workspace/4242project"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"
source "$PROJECT_ROOT/game_launcher/install/setup.bash"

ros2 pkg prefix mansions_of_ros
ros2 pkg prefix turtlebot_manual_hunt
ros2 pkg prefix game_launcher
```

각 명령이 `PROJECT_ROOT` 아래의 패키지 경로를 출력하면 정상입니다.

---

## 9. 저장소 업데이트 후 다시 실행

최신 코드를 받습니다.

```bash
export PROJECT_ROOT="$HOME/workspace/4242project"

cd "$PROJECT_ROOT"
git pull
```

웹페이지나 `game_launcher`만 변경된 경우 다음만 다시 빌드합니다.

```bash
cd "$PROJECT_ROOT/game_launcher"

source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"

colcon build --symlink-install
```

`automode` 또는 `escape_code_2` 소스도 변경되었다면 이 문서의 3번부터 다시 빌드합니다.

---

## 10. 자주 발생하는 문제

### `game_msgs`를 찾을 수 없음

자동모드를 먼저 빌드한 뒤 환경을 불러옵니다.

```bash
source "$PROJECT_ROOT/automode/install/setup.bash"
```

그 후 `game_launcher`를 다시 빌드합니다.

### 자동모드가 시작되지 않음

```bash
test -f "$PROJECT_ROOT/automode/install/setup.bash" \
  && echo "automode install OK"
```

파일이 없다면 3번 자동모드 빌드를 다시 실행합니다.

### 수동모드가 시작되지 않음

```bash
test -f "$PROJECT_ROOT/escape_code_2/install/setup.bash" \
  && echo "manual mode install OK"

test -f "$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  && echo "manual map OK"
```

`cluster.yaml` 내부의 `image:`가 다음처럼 `cluster.pgm`을 가리켜야 합니다.

```yaml
image: cluster.pgm
```

### 웹페이지가 열리지 않음

웹 의존성을 다시 설치합니다.

```bash
cd "$PROJECT_ROOT/game_launcher"
python3 -m pip install -r requirements.txt
```

브라우저에서 직접 접속합니다.

```text
http://localhost:8080
```

### 포트 8080을 이미 사용 중임

다른 포트로 실행합니다.

```bash
ros2 launch game_launcher launcher.launch.py \
  web_port:=8081 \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_workspace:="$PROJECT_ROOT/escape_code_2"
```

브라우저 접속 주소:

```text
http://localhost:8081
```
