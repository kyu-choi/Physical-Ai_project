# 웹 대시보드 ↔ ROS 인터페이스 명세

> **통신 레이어:** ROSBridge WebSocket (`ws://<ROBOT_IP>:9090`)
> **클라이언트 라이브러리:** roslib.js
> **기준:** 실제 구현 코드 기준 (game_manager.py / monster_manager.py / collision_monitor.py)
> 이 문서는 웹 개발자가 각 토픽에서 어떤 데이터를 어떻게 소비해야 하는지를 정의한다.

---

## 1. 연결 설정

```
WebSocket URL : ws://<ROBOT_IP>:9090
프로토콜     : rosbridge v2.0
```

ROSBridge 서버 기동:
```bash
ros2 launch rosbridge_server rosbridge_websocket_launch.xml
```

웹 서버 기동:
```bash
python3 -m http.server 5500   # index.html 위치에서
# 접속: http://localhost:5500  또는  http://<ROBOT_IP>:5500
```

---

## 2. ROS → Web : 게임 상태 토픽

### 2-1. `/game/state`
**타입:** `game_msgs/GameState` | **주기:** 10 Hz (100 ms) | **발행자:** game_manager

게임의 핵심 상태. 웹 UI에서 가장 먼저 구독해야 하는 토픽.

```
status       string    현재 FSM 상태 (열거형, 아래 §2-1-a 참조)
score        int32     현재 점수 (몬스터 포획 시 += score_per_kill, 기본 100)
kills        int32     포획한 몬스터 수 (0 ~ total_monsters)
elapsed_time float64   게임 시작 후 경과 시간 (초, 게임 전이면 0.0)
time_limit   float64   게임 시간 제한 (초, 기본 90.0)
exit_active  bool      출구 잠금 해제 여부 (kills == total_monsters 시 true)
power_mode   bool      파워 모드 활성 여부 (status == "power_mode"와 동일)
mode         string    항상 "" (현재 미사용)
```

#### §2-1-a. `status` 열거값 및 전이 조건

| 값 | 의미 | 전이 조건 |
|----|------|----------|
| `"idle"` | 대기 중 (초기값 / 리셋 후) | → `/game/start` 서비스 호출 시 |
| `"navigating"` | 별을 향해 자율주행 중 | `idle` → start / `power_mode` → 별 소진 |
| `"power_mode"` | 파워 모드 (몬스터 포획 가능) | `navigating` → 별 획득(STAR_COLLECTED) 시 |
| `"exit_active"` | 출구 활성 (출구로 이동 중) | 모든 몬스터 포획 완료 시 |
| `"mission_complete"` | 게임 클리어 | `exit_active` → 출구 도달(EXIT_REACHED) 시 |
| `"failed"` | 게임 오버 | `elapsed_time >= time_limit` (어떤 상태에서든) |

**상태 전이 다이어그램:**
```
idle ──[/game/start]──▶ navigating ──[STAR_COLLECTED]──▶ power_mode
                              ▲                                │
                              │          [별 소진 시]          │[MONSTER_CAPTURED × total_monsters]
                              └────────────────────────────────▶ exit_active ──[EXIT_REACHED]──▶ mission_complete
                                                                                                        │
                              任意 상태에서 elapsed_time >= time_limit ───────────────────────────▶ failed
```

#### §2-1-b. 웹 렌더링 가이드

```javascript
// 상태별 UI 색상 매핑 예시
const STATUS_COLOR = {
  idle:             '#6b7280',  // gray
  navigating:       '#2563eb',  // blue
  power_mode:       '#f59e0b',  // amber
  exit_active:      '#7c3aed',  // purple
  mission_complete: '#16a34a',  // green
  failed:           '#dc2626',  // red
};

// 남은 시간 계산
const remaining = msg.time_limit - msg.elapsed_time;  // 초

// 진행률 (프로그레스 바)
const progress = msg.elapsed_time / msg.time_limit;   // 0.0 ~ 1.0
```

---

### 2-2. `/game/monsters`
**타입:** `game_msgs/MonsterArray` | **주기:** 10 Hz | **발행자:** monster_manager

```
monsters    Monster[]    몬스터 배열 (total_monsters 개)

  Monster:
    id          int32     0-based 정수 ID (0, 1, ...)
    position
      x         float64   맵 좌표계 x (m)
      y         float64   맵 좌표계 y (m)
      z         float64   항상 0.0
    state       string    "alive" | "vulnerable" | "dead" (§2-2-a 참조)
    spawn_time  float64   항상 0.0 (현재 미사용)
    moving      bool      항상 false (현재 미사용)
```

#### §2-2-a. `state` 열거값

| 값 | 의미 | 시각화 제안 |
|----|------|------------|
| `"alive"` | 일반 상태, 접촉해도 포획 안 됨 | 빨간 원 / 적대적 표현 |
| `"vulnerable"` | 파워 모드 진입 후 — 로봇이 접근하면 포획됨 | 파란 원 / 깜빡임 효과 |
| `"dead"` | 포획 완료 — 맵에서 사라짐 | 표시 제거 또는 회색 처리 |

`state` 전이:
- `alive` → `vulnerable`: game_manager가 STAR_COLLECTED 처리 시 monster_manager에 전파
- `vulnerable` → `dead`: `/game/kill_monster` 서비스 호출 후 (collision_monitor → game_manager → kill_monster)
- `dead` → (사라짐): `/game/reset` 후 재스폰 시 새 `alive` 몬스터로 교체

```javascript
// 맵 위에 몬스터 렌더링 예시 (canvas 기준)
monsters.forEach(m => {
  if (m.state === 'dead') return;
  const [cx, cy] = worldToCanvas(m.position.x, m.position.y);
  ctx.fillStyle = m.state === 'vulnerable' ? '#2563eb' : '#dc2626';
  ctx.beginPath();
  ctx.arc(cx, cy, 10, 0, Math.PI * 2);
  ctx.fill();
});
```

---

### 2-3. `/game/stars`
**타입:** `game_msgs/StarArray` | **주기:** 10 Hz | **발행자:** monster_manager

```
stars    Star[]    별 배열 (현재 항상 1개)

  Star:
    id          int32     항상 0 (현재 1개만 스폰)
    position
      x         float64   맵 좌표계 x (m)
      y         float64   맵 좌표계 y (m)
      z         float64   항상 0.0
    collected   bool      획득 완료 여부
```

`collected` 전이: `false` → `true` (STAR_COLLECTED 이후 collision_monitor가 중복 발행 방지 처리).
`collected == true` 인 별은 맵에서 제거하거나 투명 처리한다.

---

### 2-4. `/game/event`
**타입:** `std_msgs/String` | **주기:** 이벤트 발생 시 | **발행자:** collision_monitor + game_manager

```
data    string    이벤트 문자열 (아래 열거값)
```

#### 이벤트 문자열 전체 목록

| `data` 값 | 발행자 | 발생 조건 | 웹 처리 제안 |
|-----------|--------|----------|------------|
| `STAR_COLLECTED:0` | collision_monitor | 로봇이 별에 `star_collect_radius`(0.35m) 이내 접근 | 별 제거 애니메이션, 점수 알림 |
| `MONSTER_CAPTURED:0` | collision_monitor | power_mode 중 로봇이 몬스터에 `capture_radius`(0.4m) 이내 접근 | 몬스터 제거 애니메이션, 포획 카운트 |
| `MONSTER_CAPTURED:1` | collision_monitor | (id=1인 몬스터 포획 시) | 동일 |
| `EXIT_REACHED` | collision_monitor | exit_active 중 로봇이 출구에 `exit_reach_radius`(0.3m) 이내 접근 | 클리어 연출 |
| `NAV_GOAL_ATTEMPT` | game_manager | Nav2 goToPose() 호출 시마다 | 내비게이션 목표 전송 로그 |
| `NAV_GOAL_FAILED` | game_manager | Nav2 TaskResult.FAILED 수신 시 | 경고 표시, 재시도 로그 |
| `NAV_RECOVERY` | game_manager | BasicNavigator feedback의 number_of_recoveries 증가 시 | 복구 동작 중 표시 |

이벤트 파싱 예시:
```javascript
eventTopic.subscribe(msg => {
  const ev = msg.data;
  if (ev.startsWith('STAR_COLLECTED:')) {
    const starId = parseInt(ev.split(':')[1]);
    playStarEffect(starId);
  } else if (ev.startsWith('MONSTER_CAPTURED:')) {
    const monsterId = parseInt(ev.split(':')[1]);
    playCapureEffect(monsterId);
  } else if (ev === 'EXIT_REACHED') {
    playMissionComplete();
  } else if (ev === 'NAV_GOAL_FAILED') {
    showNavWarning();
  }
});
```

---

### 2-5. `/game/exit`
**타입:** `game_msgs/Exit` | **주기:** 상태 변경 시 (이벤트성) | **발행자:** game_manager

```
position
  x         float64   출구 맵 좌표 x (m), 기본 3.3
  y         float64   출구 맵 좌표 y (m), 기본 3.0
  z         float64   항상 0.0
active      bool      true = 출구 잠금 해제 (kills == total_monsters 이후)
arrow_yaw   float64   항상 0.0 (현재 미사용)
```

`active`가 `false`인 동안 출구는 잠긴 상태. `true`로 바뀌면 출구 아이콘 강조 표시.

> **주의:** 이 토픽은 latched가 아니다. 구독 시점에 이미 `active=true`라면 메시지를 놓칠 수 있다.
> `/game/state.exit_active`를 폴링해 현재 상태를 확인하는 것이 안전하다.

---

## 3. ROS → Web : 로봇 텔레메트리 토픽

### 3-1. `/scan`
**타입:** `sensor_msgs/LaserScan` | **주기:** 5–10 Hz | **발행자:** 실제 LiDAR / Gazebo 시뮬레이터

```
header
  stamp         Time      측정 시각
  frame_id      string    "base_scan"

angle_min       float32   스캔 시작 각도 (rad), 일반적으로 0.0 또는 -π
angle_max       float32   스캔 종료 각도 (rad), 일반적으로 2π 또는 +π
angle_increment float32   빔 간 각도 간격 (rad)
time_increment  float32   빔 간 시간 간격 (s), 대부분 0.0
scan_time       float32   1회 스캔 소요 시간 (s)
range_min       float32   유효 최소 거리 (m), TurtleBot3: 0.12
range_max       float32   유효 최대 거리 (m), TurtleBot3: 3.5
ranges          float32[] 거리 배열 (360개), 유효 범위 밖은 Inf 또는 NaN
```

각도 규칙:
- 0 rad = 로봇 전방
- 양수(+) = CCW (로봇 기준 왼쪽)
- 음수(-) = CW (로봇 기준 오른쪽)
- 배열 인덱스 `i`에서 각도: `angle_min + i * angle_increment`

방향별 거리 추출:
```javascript
function getSectorMin(msg, degMin, degMax) {
  const [rMin, rMax] = [degMin * Math.PI/180, degMax * Math.PI/180];
  let min = Infinity;
  msg.ranges.forEach((r, i) => {
    if (!isFinite(r) || r < msg.range_min || r > msg.range_max) return;
    let a = msg.angle_min + i * msg.angle_increment;
    // [-π, π] 정규화
    while (a > Math.PI) a -= 2*Math.PI;
    while (a < -Math.PI) a += 2*Math.PI;
    if (a >= rMin && a <= rMax) min = Math.min(min, r);
  });
  return min;
}

const frontDist = getSectorMin(msg, -20, 20);   // 전방 ±20°
const leftDist  = getSectorMin(msg, 50, 110);   // 좌측 50°~110°
const rightDist = getSectorMin(msg, -110, -50); // 우측 -110°~-50°
```

---

### 3-2. `/imu`
**타입:** `sensor_msgs/Imu` | **주기:** ~100 Hz | **발행자:** TurtleBot3 OpenCR / Gazebo

```
header
  stamp        Time

orientation        geometry_msgs/Quaternion
  x, y, z, w      float64    현재 자세 쿼터니언

angular_velocity   geometry_msgs/Vector3
  x, y, z          float64   각속도 (rad/s)

linear_acceleration geometry_msgs/Vector3
  x, y, z           float64   선가속도 (m/s²)
                               정지 시 z ≈ +9.81 m/s² (중력)
```

Quaternion → Euler 변환:
```javascript
function quaternionToEuler(x, y, z, w) {
  const roll  = Math.atan2(2*(w*x + y*z), 1 - 2*(x*x + y*y));
  const sinp  = 2*(w*y - z*x);
  const pitch = Math.abs(sinp) >= 1 ? Math.sign(sinp)*Math.PI/2 : Math.asin(sinp);
  const yaw   = Math.atan2(2*(w*z + x*y), 1 - 2*(y*y + z*z));
  return { roll, pitch, yaw };  // 단위: rad
}
```

이동 상태 판정 기준:
```
|angular_velocity.z| > 0.15 rad/s          → 회전 중
|acc_magnitude - 9.81| > 0.60 m/s²         → 진동/진행 중
|roll_deg| > 10° 또는 |pitch_deg| > 10°    → 기울어짐
```

---

### 3-3. `/odom`
**타입:** `nav_msgs/Odometry` | **주기:** ~30 Hz | **발행자:** TurtleBot3 OpenCR / Gazebo

```
header
  frame_id      string    "odom"
child_frame_id  string    "base_footprint"

pose
  pose
    position    geometry_msgs/Point
      x         float64   오도메트리 x (m), 시작점 기준 누적
      y         float64   오도메트리 y (m)
      z         float64   항상 0.0
    orientation geometry_msgs/Quaternion
      x, y, z, w float64  yaw 추출 후 사용

twist  (현재 대시보드에서 미사용, 필요 시 활용 가능)
  twist
    linear.x    float64   실제 선속도 (m/s)
    angular.z   float64   실제 각속도 (rad/s)
```

> **주의:** `/odom`은 드리프트가 있는 상대 좌표다. 맵 위 절대 위치가 필요하면
> `/amcl_pose` 또는 TF(`map` → `base_footprint`)를 사용해야 한다.

---

### 3-4. `/map`
**타입:** `nav_msgs/OccupancyGrid` | **주기:** latched (1회 발행 후 유지) | **발행자:** Nav2 map_server

```
header
  frame_id      string    "map"

info
  resolution    float32   m/cell (maze_map: 0.05)
  width         uint32    격자 열 수 (maze_map: ~384)
  height        uint32    격자 행 수 (maze_map: ~384)
  origin
    position
      x         float64   지도 왼쪽 아래 모서리 월드 좌표 x (m)
      y         float64   지도 왼쪽 아래 모서리 월드 좌표 y (m)

data            int8[]    점유값 배열 (width × height 개)
                            -1  = 미탐색 (unknown)
                             0  = 자유공간 (free)
                          1~100 = 점유됨 (occupied, 벽)
```

좌표 변환 (월드 ↔ 캔버스):
```javascript
// 월드 좌표 → 캔버스 픽셀
function worldToCanvas(wx, wy, mapInfo, canvas) {
  const { resolution, origin, width, height } = mapInfo;
  const mx = (wx - origin.position.x) / resolution;
  const my = height - (wy - origin.position.y) / resolution;  // Y축 반전
  return [
    (mx / width) * canvas.width,
    (my / height) * canvas.height,
  ];
}
```

렌더링 예시:
```javascript
// data 인덱스: data[x + (height - y - 1) * width]  (ROS Y축 반전)
for (let r = 0; r < height; r++) {
  for (let c = 0; c < width; c++) {
    const idx = c + (height - r - 1) * width;
    const v   = data[idx];
    pixels[r][c] = v === -1 ? 190 : v === 0 ? 255 : 20;
  }
}
```

---

### 3-5. `/battery_state`
**타입:** `sensor_msgs/BatteryState` | **주기:** ~1 Hz | **발행자:** TurtleBot3 OpenCR

```
voltage     float32   배터리 전압 (V)
                      TurtleBot3 Burger: 완충 ≈ 12.6V, 방전 기준 ≈ 11.0V
percentage  float32   충전 비율 (0.0 ~ 1.0)
                      -1.0이면 해당 필드를 미지원하는 펌웨어
```

임계값 가이드:
```
percentage < 0.15  → 위험 (빨간 경고, 귀환 권장)
percentage < 0.30  → 주의 (주황 경고)
percentage ≥ 0.30  → 정상 (녹색)
```

---

### 3-6. `/amcl_pose`
**타입:** `geometry_msgs/PoseWithCovarianceStamped` | **주기:** AMCL 업데이트 시 | **발행자:** Nav2 AMCL

```
header
  frame_id      string    "map"

pose
  pose
    position.x  float64   로봇 맵 절대 위치 x (m)
    position.y  float64   로봇 맵 절대 위치 y (m)
    orientation quaternion  yaw 추출 후 사용

  covariance    float64[36]  6×6 공분산 행렬 (row-major)
                              [0]  = x 분산 (m²)
                              [7]  = y 분산 (m²)
                              [35] = yaw 분산 (rad²)
```

수렴 판정 기준 (`amcl_convergence_check: true` 시):
```
x_var  = covariance[0]   < 0.05 m²
y_var  = covariance[7]   < 0.05 m²
yaw_var= covariance[35]  < 0.10 rad²
```

> **활용:** `/amcl_pose.pose.pose`를 사용하면 `/odom`보다 정확한 맵 절대 위치로 로봇을 표시할 수 있다.

---

## 4. Web → ROS : 발행 토픽

### 4-1. `/cmd_vel`
**타입:** `geometry_msgs/Twist` | **권장 주기:** 20 Hz (50 ms) | **구독자:** TurtleBot3 OpenCR / Gazebo

```
linear
  x     float32   전진(+) / 후진(-) 속도 (m/s)
                  TurtleBot3 Burger 최대: 0.22 m/s (초과 시 클리핑됨)
  y     float32   항상 0.0 (차동 구동)
  z     float32   항상 0.0

angular
  x     float32   항상 0.0
  y     float32   항상 0.0
  z     float32   좌회전(+) / 우회전(-) 각속도 (rad/s)
                  TurtleBot3 Burger 최대: 2.84 rad/s
```

> **중요:** 퍼블리시를 중단해도 로봇이 스스로 멈추지 않는다.
> 연결 종료 / 비상정지 시 반드시 `linear.x = 0, angular.z = 0`을 명시적으로 발행해야 한다.

---

### 4-2. `/web_goal`
**타입:** `std_msgs/String` | **주기:** 버튼 클릭 시 (이벤트) | **구독자:** 별도 구현 필요

```
data    string    목적지 식별자
                  "lobby"   | "room101" | "exit" | "home"
```

> **현재 상태:** mansions_of_ros 패키지에 이 토픽의 구독자 없음.
> 자율주행 목적지 선택 기능을 추가하려면 별도 ROS2 노드가 필요하다.

---

## 5. Web → ROS : 서비스 호출

ROSBridge를 통해 roslib.js의 `ROSLIB.Service`로 서비스를 호출할 수 있다.

### 5-1. `/game/start`
**타입:** `std_srvs/Trigger` | **서버:** game_manager

```javascript
const srvStart = new ROSLIB.Service({
  ros,
  name: '/game/start',
  serviceType: 'std_srvs/Trigger'
});

srvStart.callService(new ROSLIB.ServiceRequest({}), (res) => {
  console.log(res.success, res.message);
  // 성공: { success: true,  message: "게임 시작" }
  // 실패: { success: false, message: "AMCL 미수렴: ..." }
  // 실패: { success: false, message: "게임이 이미 진행 중입니다 (status=...)" }
});
```

호출 전제 조건:
- `/game/state.status === "idle"`
- `amcl_convergence_check: true`인 경우 AMCL 수렴 완료 상태

### 5-2. `/game/reset`
**타입:** `std_srvs/Trigger` | **서버:** game_manager

게임을 `idle`로 초기화하고 몬스터·별을 재스폰한다.

```javascript
srvReset.callService(new ROSLIB.ServiceRequest({}), (res) => {
  // 항상 { success: true, message: "게임 초기화 완료" }
});
```

---

## 6. 토픽 구독 우선순위 및 업데이트 특성 요약

| 우선순위 | 토픽 | Hz | 목적 | 주의사항 |
|---------|------|----|------|---------|
| **필수** | `/game/state` | 10 | FSM, 점수, 시간 | 항상 발행됨 (idle 포함) |
| **필수** | `/game/monsters` | 10 | 몬스터 위치/상태 | 전체 배열 매 틱 발행 |
| **필수** | `/game/stars` | 10 | 별 위치/획득 여부 | 전체 배열 매 틱 발행 |
| **필수** | `/game/event` | 이벤트 | 포획/획득/목표 이벤트 | 놓치면 복구 어려움 — QoS reliable 권장 |
| 선택 | `/game/exit` | 이벤트 | 출구 위치/활성화 | 구독 시점 놓칠 수 있음, `/game/state.exit_active`로 보완 |
| 선택 | `/scan` | 5–10 | LiDAR 레이더 | 360개 float 배열, throttle 고려 |
| 선택 | `/imu` | 100 | 이동 상태 표시 | 고빈도, throttle 필요 |
| 선택 | `/odom` | 30 | 상대 위치 | 드리프트 있음 |
| 선택 | `/amcl_pose` | 이벤트 | 절대 위치 (정확) | AMCL 없으면 발행 안 됨 |
| 선택 | `/map` | latched | 지도 렌더링 | 대용량(~150KB), 1회 수신 후 캐시 |
| 선택 | `/battery_state` | 1 | 배터리 | 실물 로봇만 발행 |

---

## 7. 좌표계 참조

모든 게임 오브젝트 좌표는 **`map` 프레임** 기준 (미터, float64).

| 오브젝트 | 좌표 범위 (maze_map 기준) | 비고 |
|---------|------------------------|------|
| 로봇 초기 위치 | x=-3.5, y=-3.5 | launch 인자 `robot_spawn_x/y`로 변경 가능 |
| 출구 | x=3.3, y=3.0 | launch 인자 `exit_x/exit_y`로 변경 가능 |
| 몬스터 | 맵 자유공간 내 랜덤 | `seed`가 같으면 배치 동일 |
| 별 | 로봇 스폰 1.0~3.0m 반경 | `seed`가 같으면 배치 동일 |
| 맵 경계 | x: [-5.0, 5.0], y: [-5.0, 5.0] (약) | 맵에 따라 다름 |
