# Physical AI Project

TurtleBot3의 실제 센서와 시뮬레이션 환경을 게임 인터페이스로 연결한 ROS 2 기반 Physical AI 프로젝트입니다.

하나의 웹 런처에서 **실제 TurtleBot 수동 사냥 모드**와 **Gazebo/Nav2 자율주행 모드**를 선택해 실행할 수 있습니다. 자동 모드는 동일한 맵과 스폰 시드에서 Nav2 설정별 주행 결과를 기록하여, 경로 효율과 복구 성능을 비교할 수 있도록 구성했습니다.

> 개발 환경: Ubuntu 22.04, ROS 2 Humble, TurtleBot3 Burger, Gazebo 11, Nav2

## Demo

이미지를 클릭하면 압축된 시연 영상을 확인할 수 있습니다.

<table>
  <tr>
    <td align="center">
      <a href="docs/assets/auto-demo.mp4">
        <img src="docs/assets/auto-demo.jpg" alt="Auto navigation demo" width="100%">
      </a>
      <br>
      <strong>Gazebo/Nav2 자동 사냥 모드</strong>
    </td>
    <td align="center">
      <a href="docs/assets/manual-hunt-demo.mp4">
        <img src="docs/assets/manual-hunt-demo.jpg" alt="Manual hunt demo" width="100%">
      </a>
      <br>
      <strong>실제 TurtleBot 수동 사냥 모드</strong>
    </td>
  </tr>
</table>

## Project Overview

| 모드 | 실행 환경 | 핵심 경험 |
|---|---|---|
| Manual Hunt | 실제 TurtleBot3 | 카메라 영상 위 가상 몬스터 탐색, 웹 조종, 공격, 탈출 미션 |
| Auto Navigation | Gazebo + Nav2 | 별 수집, 몬스터 포획, 출구 탐색을 수행하는 자율주행 게임 |
| Web Launcher | Browser + FastAPI | 모드 선택, 프로세스 실행/종료, 실시간 상태 및 게임 화면 통합 |
| Benchmark | ROS 2 topics + TF | 주행 시간, 경로 길이, 실패 및 recovery 횟수 기록 |

## Key Features

### Unified Web Launcher

- 단일 ROS 2 launch로 웹 서버 실행 및 브라우저 자동 오픈
- 웹 화면에서 수동/자동 모드 선택 및 실행 프로세스 전환
- FastAPI 기반 REST API와 ROS 2 topic/service 연결
- 게임 종료 시 실행 중인 ROS 2, Nav2, Gazebo 프로세스 정리

### Real Robot Manual Hunt

- 실제 TurtleBot 카메라 영상에 가상 몬스터와 탈출 포털 합성
- 지도와 TF를 이용한 오브젝트 배치, 투영, 벽 뒤 가림 처리
- 웹 UI에서 `/cmd_vel` 제어, 공격, 미션 재시작
- 몬스터 처치 후 탈출 지점 생성 및 미션 완료 HUD 표시

### Autonomous Navigation Game

- Gazebo, TurtleBot3 spawn, Nav2, AMCL, RViz, 게임 노드를 하나의 launch로 통합
- 맵 중심에서 가장 가까운 안전 영역을 BFS로 탐색하여 로봇 spawn 위치 자동 계산
- 동일 seed 기반 별/몬스터 배치로 반복 실험 재현
- Nav2 경로 계획을 이용한 별 수집, 몬스터 포획, 출구 도달 상태 머신
- 미션 완료 후 로봇 위치와 게임 상태 자동 초기화

### Navigation Benchmark

- 게임 로직과 분리된 benchmark recorder 노드
- TF 기반 총 이동 거리와 게임 이벤트 기반 성능 지표 수집
- 기본, A-star, Dijkstra, Smac 2D 실험용 Nav2 파라미터 구성 제공
- 동일 `(map, seed, nav_params_hash)` 조건에서 결과 비교 가능

주요 기록 지표:

```text
total_elapsed_s, path_length_m, nav_goal_attempts, nav_goal_failures,
stuck_events, recovery_count, monsters_captured, exit_reached
```

현재 저장소에 포함된 샘플 실행 결과:

| Result | Seed | Elapsed | Path Length | Goal Attempts | Goal Failures | Recovery |
|---|---:|---:|---:|---:|---:|---:|
| success | 42 | 66.2 s | 6.386 m | 21 | 0 | 1 |
| aborted | 42 | 0.0 s | 0.0 m | 2 | 1 | 0 |

샘플 데이터 원본은 [`automode/benchmark_results/runs.csv`](automode/benchmark_results/runs.csv)에서 확인할 수 있습니다.

## System Architecture

```mermaid
flowchart LR
    Browser["Web Dashboard"] --> API["FastAPI Web Server"]
    API --> Launcher["Mode Manager"]
    API <--> Bridge["ROS 2 Web Bridge"]

    Launcher --> Manual["Manual Hunt"]
    Launcher --> Auto["Auto Navigation"]

    Robot["Physical TurtleBot3<br/>Camera / LiDAR / TF"] --> Manual
    Manual --> Bridge

    Auto --> Gazebo["Gazebo"]
    Auto --> Nav2["Nav2 + AMCL"]
    Auto --> Game["Game Nodes"]
    Gazebo --> Nav2
    Nav2 --> Game
    Game --> Bridge
    Game --> Benchmark["Benchmark Recorder"]
```

### Automatic Mode State Flow

```text
idle
  -> navigating
  -> power_mode
  -> exit_active
  -> mission_complete
  -> reset
```

## Technical Highlights

- **ROS 2 interface design:** 게임 노드 간 통신을 custom message, topic, service 계약으로 분리
- **Physical/digital integration:** 실제 카메라 영상, LiDAR, TF와 가상 게임 오브젝트 결합
- **Launch orchestration:** 여러 워크스페이스와 런타임 프로세스를 하나의 웹 진입점으로 통합
- **Reproducible evaluation:** seed와 Nav2 파라미터 해시를 사용한 반복 가능한 주행 비교
- **Observability:** 게임 상태, 이벤트, TF를 활용해 성능 데이터를 독립적으로 기록

## Implementation Scope

포트폴리오에서 강조하는 직접 구현 및 통합 범위입니다.

| 영역 | 구현 및 통합 내용 |
|---|---|
| `game_launcher` | FastAPI 기반 통합 웹 서버, ROS 2 bridge, 모드 프로세스 실행/종료, 웹 대시보드 |
| `mansions_of_ros` | 게임 상태 머신, 맵 기반 오브젝트 배치, 충돌 판정, 통합 launch, 자동 초기 위치 |
| Navigation benchmark | TF/게임 이벤트 기반 성능 측정, CSV 기록, Nav2 파라미터 식별 및 비교 구조 |
| Manual hunt integration | 실제 TurtleBot 센서·localization·카메라 overlay 파이프라인을 통합 런처와 연결 |

TurtleBot3, DynamixelSDK, ROS 2, Nav2, Gazebo는 프로젝트 기반 기술로 사용했습니다. 저장소에 포함된 외부 코드와 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)에 구분해 두었습니다.

## Repository Structure

```text
.
├── automode/           # Gazebo + Nav2 자율주행 게임 및 벤치마크
├── docs/assets/        # README용 시연 영상과 미리보기 이미지
├── escape_code_2/      # 실제 TurtleBot 수동 사냥 패키지
├── game_launcher/      # 통합 웹 런처와 ROS 2 bridge
├── guide.md            # 설치, 빌드, 전체 실행 가이드
└── README.md
```

핵심 패키지:

| 경로 | 역할 |
|---|---|
| `automode/src/mansions_of_ros` | 자율주행 게임 상태 관리, 오브젝트 생성, 충돌 판정, 벤치마크 |
| `escape_code_2/src/turtlebot_manual_hunt` | 실제 로봇 localization, 가상 오브젝트, 카메라 overlay, 수동 미션 |
| `game_launcher/src/game_launcher` | 모드 프로세스 관리, FastAPI 서버, 웹 대시보드 |

## Quick Start

### 1. Clone

```bash
git clone git@github.com:kyu-choi/Physical-Ai_project.git
cd Physical-Ai_project
export PROJECT_ROOT="$(git rev-parse --show-toplevel)"
```

### 2. Build

```bash
source /opt/ros/humble/setup.bash

cd "$PROJECT_ROOT/automode"
colcon build --symlink-install

cd "$PROJECT_ROOT/escape_code_2"
colcon build --symlink-install --packages-select turtlebot_manual_hunt

cd "$PROJECT_ROOT/game_launcher"
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"
colcon build --symlink-install
```

### 3. Run Unified Launcher

```bash
source /opt/ros/humble/setup.bash
source "$PROJECT_ROOT/automode/install/setup.bash"
source "$PROJECT_ROOT/escape_code_2/install/setup.bash"
source "$PROJECT_ROOT/game_launcher/install/setup.bash"

ros2 launch game_launcher launcher.launch.py \
  manual_workspace:="$PROJECT_ROOT/escape_code_2" \
  auto_workspace:="$PROJECT_ROOT/automode" \
  manual_map:="$PROJECT_ROOT/escape_code_2/cluster.yaml"
```

브라우저가 자동으로 열리지 않으면 `http://localhost:8080`에 접속합니다.

> 수동 모드는 실제 TurtleBot bringup과 camera, `/scan`, `/odom`, `/tf` 토픽이 먼저 준비되어야 합니다. 자동 모드는 Gazebo에서 독립적으로 실행할 수 있습니다.

자세한 의존성 설치, Nav2 파라미터별 실행, 실제 TurtleBot 준비 과정은 [guide.md](guide.md)를 참고하세요.

## Documentation

- [전체 설치 및 실행 가이드](guide.md)
- [자동 모드 README](automode/README.md)
- [자동 모드 인터페이스 계약](automode/docs/interface-contract.md)
- [벤치마크 측정 스키마](automode/docs/benchmark-metrics.md)
- [수동 모드 아키텍처](escape_code_2/docs/ARCHITECTURE.md)
- [수동 모드 실행 명령어](escape_code_2/docs/COMMANDS.md)
- [통합 웹 런처 README](game_launcher/src/game_launcher/README.md)
- [외부 코드 및 라이선스 고지](THIRD_PARTY.md)

## Current Scope

- 자동 모드는 Gazebo/Nav2 기반으로 구현되어 있습니다.
- 수동 모드는 실제 TurtleBot 센서와 localization 환경을 전제로 합니다.
- 수동 모드의 몬스터는 카메라 영상에 합성되는 가상 오브젝트이며, 실제 객체 인식 모델은 사용하지 않습니다.
- 벤치마크 결과는 동일한 맵, seed, Nav2 파라미터 조건끼리 비교해야 합니다.
- 현재 커밋된 CSV는 계측 파이프라인 확인용 샘플이며, 플래너별 정량 비교에는 동일 조건 반복 실험이 추가로 필요합니다.

## License

프로젝트 소유 코드는 [Apache License 2.0](LICENSE)으로 배포합니다. 포함된 외부 프로젝트에는 각 프로젝트의 원 라이선스가 적용됩니다.
