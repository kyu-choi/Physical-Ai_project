# Mansions of ROS - PacBot Escape 🎮🐢

TurtleBot3 Burger를 이용하여 가상 Gazebo 미로 환경에서 별을 수집하고 몬스터를 퇴치하며 탈출하는 **ROS 2 자율주행 팩맨 스타일 게임** 프로젝트입니다.

---

## 💻 개발 및 실행 환경
* **OS:** Ubuntu 22.04 LTS
* **ROS 2:** Humble Hawksbill
* **시뮬레이터:** Gazebo 11
* **내비게이션:** Navigation2 (Nav2)
* **대상 로봇:** TurtleBot3 Burger

---

## 🛠️ 설치 및 빌드 방법

> [!IMPORTANT]
> **캐시 삭제 및 잔재 프로세스 정리의 중요성**
> ROS 2와 Gazebo 환경 특성상 빌드 및 재실행 시 **기존 캐시 삭제(`rm -rf build/ install/ log/`)** 와 **백그라운드 프로세스 정리(`bash clean_ros.sh`)** 를 철저히 관리하는 것이 매우 중요합니다.
> 캐시가 남아있을 경우 소스코드 변경 사항이 반영되지 않는 충돌이 생기며, 종료되지 않은 이전 노드/시뮬레이터가 백그라운드에 있으면 포트가 겹치거나 토픽 통신에 노이즈가 발생해 시뮬레이션이 오동작하게 됩니다. 따라서 빌드 및 재실행 전 아래 과정을 주의 깊게 진행해 주시기 바랍니다.

프로젝트의 외부 의존 패키지(서브모듈)들이 단일 저장소로 통합되었으므로, **팀원들은 아래 깃 클론 명령어 한 줄만으로 모든 소스코드를 다운로드**할 수 있습니다.

### 1. 저장소 복제 (Clone)
```bash
# 기본 폴더명(turtlebot3_ws) 외에 원하는 다른 이름으로 폴더를 생성해 복제할 수 있습니다.
git clone git@github.com:erdoslibrary/turtlebot3_ws.git <워크스페이스_폴더명>
cd <워크스페이스_폴더명>
```

### 2. 패키지 빌드 (Build)
ROS 2 환경을 소싱한 뒤 빌드합니다.
```bash
source /opt/ros/humble/setup.bash

# 잔류 빌드 캐시 충돌 방지를 위해 폴더 정리 후 빌드 권장
rm -rf build/ install/ log/

# 전체 빌드 수행
colcon build --symlink-install
source install/setup.bash
```

#### 🧹 잔재 프로세스 정리 (Clean Up Processes)
이전 실행 시 백그라운드에 남아있던 ROS 2 노드 및 Gazebo 프로세스로 인해 빌드 오류나 시뮬레이터 오동작이 발생할 수 있습니다. 아래 스크립트를 실행하면 관련 잔재 프로세스를 깨끗하게 일괄 강제 종료할 수 있습니다.
```bash
bash clean_ros.sh
```

> [!CAUTION]
> <span style="color: red;">**[매우매우매우 중요]**</span>
> 빌드 오류가 나거나 Gazebo/Nav2가 켜지지 않는 문제의 대다수는 이전 시뮬레이션의 잔재 프로세스가 남아있기 때문입니다. 새로운 테스트나 빌드 전에는 반드시 `bash clean_ros.sh`를 먼저 실행하는 습관을 들이는 것이 좋습니다.

---

## 🚀 한 번에 실행하기 (통합 런치)

여러 개의 터미널을 열 필요 없이, 단 하나의 launch 명령어로 다음의 모든 시스템을 가동합니다.
* **Gazebo Simulator:** 커스텀 미로 월드 로드 및 로봇 스폰
* **Laser Filters:** LiDAR 본체 영역 필터링 및 노이즈 제거
* **Nav2 Stack:** AMCL(자동 초기위치 로드 및 수렴 게이팅), Map Server, Planner, Controller 등 자율주행 가동
* **Game Nodes:** 게임의 핵심 제어기(Monster Manager, Game Manager, Collision Monitor, RViz Viz Node)
* **RViz2:** 게임 전용 시각화 화면 구동

### 1단계: 통합 시스템 실행
```bash
source /opt/ros/humble/setup.bash
source install/setup.bash
export TURTLEBOT3_MODEL=burger

# 기본 실행 (무작위 배치 시드 = 42)
ros2 launch mansions_of_ros full_system.launch.py seed:=100 # seed 뒤에 숫자 변경 가능
```
- 10은 벽 뒤 2개 생성이라 탐색을 못하는 엣지 케이스. 

<img width="990" height="536" alt="image" src="https://github.com/user-attachments/assets/e947a23c-ca03-48cf-95af-fd1b01bcd2ea" />




> [!WARNING]
> <span style="color: red;">**[매우매우매우 중요 - 실행 시 필독]**</span>
> 통합 시스템 실행 명령어(`ros2 launch ...`)를 입력한 후, 바로 다음 작업을 진행하지 마시고
> **반드시 최소 30초 동안 대기**하며 터미널에 출력되는 로그 내용을 확인해야 합니다.
> - initialpose 발행 완료 — 노드 종료[5/5]가 로그로 보여져야 합니다. 
> - Gazebo 시뮬레이터와 Nav2 스택이 완전히 로드되고 초기 상태가 세팅되는 데 시간이 필요합니다.
> - 특히 **AMCL 위치 추정이 정상적으로 기동하고 수렴(Convergence)되었는지**, 로그상 에러(Error)가 없이 안정적으로 초기화가 끝났는지 터미널 창을 꼭 주시하여 점검해 주십시오. **만약 제대로 동작(로딩)하지 않거나 오류가 계속해서 발견되면, Ctrl+C로 종료한 후 다시 잔재 프로세스 정리(`bash clean_ros.sh`) -> 통합 시스템 실행 과정을 진행해 주셔야 합니다.**



---

## 🎮 게임 시작 및 조작 방법

통합 런치가 구동되고 Gazebo와 RViz2 창이 열린 뒤, **AMCL 위치 추정이 수렴**하면 아래의 서비스 명령어로 게임을 시작 및 리셋할 수 있습니다.

### 1. 게임 시작 (Start)
터미널을 하나 더 열어 아래 서비스를 호출합니다.
```bash
source /opt/ros/humble/setup.bash
source install/setup.bash

ros2 service call /game/start std_srvs/srv/Trigger {}
```
*(참고: `amcl_convergence_check` 파라미터가 `true`인 경우, AMCL이 정상적으로 수렴되지 않은 상태에서 호출하면 시작이 거부되고 터미널 로그에 수렴 대기 메시지가 뜹니다. 현재 기본값은 `false`이므로 즉시 시작됩니다.)*

### 2. 실시간 이벤트 모니터링
로봇이 별을 먹거나(`STAR_COLLECTED`), 몬스터를 잡거나(`MONSTER_CAPTURED`), 내비게이션 복구 행동(`NAV_RECOVERY`)이 동작하는 등의 실시간 게임 로그를 볼 수 있습니다.
```bash
ros2 topic echo /game/event
```

### 3. 게임 초기화 및 재스폰 (Reset)
게임이 끝났거나(시간 초과 또는 탈출 성공), 중간에 다시 시작하고 싶을 때 사용합니다.
```bash
ros2 service call /game/reset std_srvs/srv/Trigger {}
```

## 📊 벤치마크 결과 분석

게임 완주 및 실패 시 주행 품질을 분석하기 위해 자동으로 성능 통계 데이터를 축적합니다.
* **위치:** `benchmark_results/runs.csv`
* **주요 항목:** 완주 소요 시간, 주행 경로 총 길이, 장애물 충돌 횟수, 내비게이션 실패율 및 복구 동작 횟수 등.
* 어떤 플래너·컨트롤러 조합을 사용했는지 `planner_plugin`, `controller_plugin`, `nav_params_hash` 컬럼에 자동 기록됩니다. 동일한 `(seed, nav_params_hash)` 행끼리만 공정하게 비교할 수 있습니다.
* **CSV 갱신 확인:**
  ```bash
  tail -n 5 benchmark_results/runs.csv
  ```
---

## Known Limitations

- Nav2 파라미터 프로필을 변경할 때는 local/global costmap 설정이 현재 맵과 센서 토픽에 맞는지 함께 검증해야 합니다.
- 플래너 성능 비교는 동일한 `seed`, 맵, `nav_params_hash` 조건에서 성공한 반복 실행 결과를 기준으로 해야 합니다.
- 현재 `benchmark_results/runs.csv`는 계측 파이프라인 확인용 샘플을 포함하며, 통계적 비교를 위해서는 추가 반복 실행이 필요합니다.
