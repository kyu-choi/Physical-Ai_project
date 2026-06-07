# mansions_of_ros 웹 대시보드 — 개발 명세서

> 대상 독자: 웹 개발자 (ROS2 지식 불필요)
> 작성일: 2026-06-06

---

## 1. 이 프로그램이 하는 일

**TurtleBot3 로봇이 미로를 자율주행으로 탈출하는 벤치마크 시스템**이다.

현재는 로봇을 제어하거나 결과를 보려면 터미널을 열고 ROS2 명령어를 직접 입력해야 한다. 웹 대시보드는 이것을 브라우저 하나로 대체한다.

```
현재 (불편):  터미널 → ROS2 명령 → 로봇 동작 → 결과를 CSV에서 확인
목표 (편리):  브라우저 → 버튼 클릭 → 로봇 동작 → 결과 테이블 확인
```

---

## 2. 전체 구조 (한눈에)

```
┌──────────────────────────────────────────────┐
│  브라우저 (HTML + JavaScript)                 │
│                                              │
│  버튼 클릭  ──── HTTP POST ─────────────▶    │
│  상태 표시  ◀─── WebSocket (실시간 push) ──  │
│  결과 테이블 ◀── HTTP GET ─────────────────  │
└──────────────────┬───────────────────────────┘
                   │
         ┌─────────▼─────────┐
         │   웹 서버 (Python) │  ← 이것을 구현해야 함
         │   FastAPI + rclpy  │
         │   localhost:8080   │
         └─────────┬──────────┘
                   │ (내부 통신, ROS2)
         ┌─────────▼──────────┐
         │  로봇 제어 프로그램  │  ← 이미 존재함 (건드리지 않음)
         │  game_manager 등    │
         └────────────────────┘
```

웹 서버는 **브라우저와 로봇 제어 프로그램 사이의 번역기** 역할을 한다.

---

## 3. 게임 진행 흐름

로봇이 실행되면 아래 순서로 진행된다. 대시보드는 이 상태를 실시간으로 보여주고 버튼으로 제어한다.

```
idle (대기 중)
  │
  ├─ [START GAME 버튼] ──▶  navigating (미로 자율주행 중)
  │                               │
  │                    별을 획득하면 ▼
  │                         power_mode (파워 모드, 몬스터 잡기)
  │                               │
  │                    몬스터를 모두 잡으면 ▼
  │                          exit_active (출구로 이동 중)
  │                               │
  │                    출구 도달하면 ▼
  │                       mission_complete (성공!)
  │
  └─ [RESET 버튼] ──▶ idle (언제든 리셋 가능)
```

---

## 4. REST API 명세

### 4-1. 게임 제어

#### `POST /api/game/start` — 게임 시작

로봇을 출발시킨다. `idle` 상태에서만 유효하다.

**요청 본문:** 없음

**응답 예시 (성공):**
```json
{
  "ok": true,
  "message": "게임 시작"
}
```

**응답 예시 (실패 — 이미 게임 중):**
```json
{
  "ok": false,
  "message": "이미 게임이 진행 중입니다"
}
```

**HTTP 상태 코드:**

| 코드 | 의미 |
|---|---|
| 200 | 정상 처리 (`ok`가 false여도 200 반환) |
| 503 | 로봇 제어 프로그램이 꺼져 있음 (ROS2 미연결) |

---

#### `POST /api/game/reset` — 게임 리셋

진행 중인 게임을 중단하고 `idle`로 되돌린다. 어느 상태에서도 호출 가능하다.

**요청 본문:** 없음

**응답 예시:**
```json
{
  "ok": true,
  "message": "리셋 완료"
}
```

---

#### `POST /api/benchmark/start_timer` — 벤치마크 타이머 수동 시작

게임이 시작된 후 로봇이 실제 알고리즘을 수행할 준비가 됐을 때 타이머를 시작한다. (게임 시작 직후 초기 위치 잡기 시간을 기록에서 분리하기 위함)

**요청 본문:** 없음

**응답 예시:**
```json
{
  "ok": true
}
```

---

### 4-2. 상태 조회

#### `GET /api/game/state` — 현재 게임 상태 (스냅샷)

현재 시점의 게임 상태를 한 번 반환한다. 실시간 업데이트는 WebSocket을 쓸 것.

**응답 예시:**
```json
{
  "status": "navigating",
  "score": 0,
  "elapsed_time": 34.2,
  "power_mode": false,
  "exit_active": false,
  "monsters_captured": 0,
  "monsters_total": 2
}
```

**`status` 가능한 값:**

| 값 | 한국어 의미 |
|---|---|
| `"idle"` | 대기 중 (시작 전) |
| `"navigating"` | 자율주행 중 |
| `"power_mode"` | 파워 모드 (몬스터 포획 가능) |
| `"exit_active"` | 출구로 이동 중 |
| `"mission_complete"` | 성공 |
| `"failed"` | 실패 |
| `"disconnected"` | 로봇 제어 프로그램 꺼짐 |

---

#### `GET /api/runs` — 전체 실행 기록

`benchmark_results/runs.csv`의 내용을 JSON 배열로 반환한다.
최신 기록이 먼저 오도록 내림차순 정렬한다.

**응답 예시:**
```json
[
  {
    "run_id": "20260606_162545_42",
    "timestamp": "2026-06-06T16:25:45",
    "map_name": "maze",
    "seed": 42,
    "result": "success",
    "total_elapsed_s": 67.3,
    "time_to_star_s": 12.1,
    "elapsed_from_star_s": 55.2,
    "monsters_total": 2,
    "monsters_captured": 2,
    "exit_reached": true,
    "path_length_m": 12.4,
    "nav_goal_attempts": 8,
    "nav_goal_failures": 1,
    "stuck_events": 0,
    "recovery_count": 0,
    "planner_plugin": "nav2_navfn_planner/NavfnPlanner",
    "controller_plugin": "dwb_core::DWBLocalPlanner",
    "nav_params_hash": "a3f8c12d",
    "failed_reason": "",
    "notes": ""
  },
  {
    "run_id": "20260605_091230_42",
    "timestamp": "2026-06-05T09:12:30",
    "seed": 42,
    "result": "failed",
    "total_elapsed_s": 90.0,
    "failed_reason": "nav_stuck",
    ...
  }
]
```

**`result` 가능한 값:**

| 값 | 의미 |
|---|---|
| `"success"` | 미로 탈출 성공 |
| `"failed"` | 실패 (`failed_reason` 참조) |
| `"aborted"` | 사용자가 RESET으로 중단 |

**`failed_reason` 가능한 값:**

| 값 | 의미 |
|---|---|
| `""` (빈 문자열) | 성공이거나 원인 미분류 |
| `"nav_stuck"` | 로봇이 막혀서 복구 실패 |
| `"nav_goal_exhausted"` | 목표 지점 도달 시도를 모두 소진 |
| `"aborted"` | 수동 리셋으로 중단 |

---

#### `GET /api/runs/{run_id}` — 특정 회차 상세

**요청 경로 예시:** `GET /api/runs/20260606_162545_42`

**응답:** 위 배열의 단일 객체. `run_id`가 없으면 HTTP 404 반환.

---

### 4-3. 헬스 체크

#### `GET /api/health`

서버와 ROS2 연결 상태를 반환한다.

**응답 예시 (정상):**
```json
{
  "server": "ok",
  "ros2": "connected"
}
```

**응답 예시 (ROS2 미연결):**
```json
{
  "server": "ok",
  "ros2": "disconnected"
}
```

---

## 5. WebSocket 명세

### 연결 주소

```
ws://localhost:8080/ws/state
```

### 동작 방식

1. 브라우저가 연결하면 서버가 즉시 현재 상태를 1회 전송한다.
2. 이후 상태가 바뀔 때마다 자동으로 push된다 (최대 10Hz).
3. 여러 탭/브라우저가 동시에 연결할 수 있다.
4. 로봇 제어 프로그램이 꺼지면 `"disconnected"` 메시지를 전송한다.

### 서버 → 브라우저 (push 메시지)

**게임 진행 중:**
```json
{
  "status": "navigating",
  "score": 0,
  "elapsed_time": 34.2,
  "power_mode": false,
  "exit_active": false,
  "monsters_captured": 0,
  "monsters_total": 2
}
```

**ROS2 미연결:**
```json
{
  "status": "disconnected"
}
```

### 브라우저 → 서버

WebSocket으로 보내는 메시지는 없다. **제어는 모두 REST API**로 한다.

---

## 6. UI 구성

단일 HTML 파일(`index.html`)로 구현한다. 외부 CDN/빌드 도구 없이 동작해야 한다.

### 레이아웃

```
┌────────────────────────────────────────────────────────┐
│  🤖 mansions_of_ros  벤치마크 대시보드                   │
├────────────────────────────────────────────────────────┤
│  ● ROS2 연결됨                                          │
│                                                        │
│  상태:  NAVIGATING              경과: 00:34             │
│  점수:  0점                     몬스터: 0 / 2           │
│                                                        │
│  [ START GAME ]   [ START TIMER ]   [ RESET ]          │
├────────────────────────────────────────────────────────┤
│  실행 기록                                  [ 새로고침 ] │
│                                                        │
│  시각          seed  결과      경과    이동거리  알고리즘 │
│  06-06 16:25   42    ✅성공    67.3s   12.4m   DWB     │
│  06-05 09:12   42    ❌실패    90.0s    8.1m   MPPI    │
│                                                        │
└────────────────────────────────────────────────────────┘
```

### 버튼 활성화 규칙

게임 상태에 따라 버튼을 활성/비활성 처리해야 한다.

| 게임 상태 | START GAME | START TIMER | RESET |
|---|---|---|---|
| `idle` | ✅ 활성 | ❌ 비활성 | ❌ 비활성 |
| `navigating` | ❌ 비활성 | ✅ 활성 | ✅ 활성 |
| `power_mode` | ❌ 비활성 | ❌ 비활성 | ✅ 활성 |
| `exit_active` | ❌ 비활성 | ❌ 비활성 | ✅ 활성 |
| `mission_complete` | ❌ 비활성 | ❌ 비활성 | ✅ 활성 |
| `failed` | ❌ 비활성 | ❌ 비활성 | ✅ 활성 |
| `disconnected` | ❌ 비활성 | ❌ 비활성 | ❌ 비활성 |

### 상태 표시 색상

| 상태 | 색상 |
|---|---|
| `idle` | 회색 |
| `navigating` | 파란색 |
| `power_mode` | 주황색 |
| `exit_active` | 보라색 |
| `mission_complete` | 초록색 |
| `failed` | 빨간색 |
| `disconnected` | 어두운 회색 |

### 결과 테이블 표시 규칙

- `result == "success"` → 초록색 배경 또는 ✅
- `result == "failed"` → 빨간색 배경 또는 ❌
- `result == "aborted"` → 회색
- `planner_plugin`은 `/` 뒤 이름만 축약 표시: `nav2_navfn_planner/NavfnPlanner` → `NavfnPlanner`
- `controller_plugin`은 `::` 뒤 이름만: `dwb_core::DWBLocalPlanner` → `DWBLocalPlanner`
- `elapsed_time`은 초 단위 소수 → `67.3s` 또는 `01:07` 형식 중 선택
- 테이블은 최신 20행만 표시 (전체 보기 버튼 옵션)

---

## 7. 파일 구조

```
src/mansions_of_ros/
└── web/
    ├── server.py          # FastAPI 앱 + uvicorn 진입점 (메인)
    ├── ros_bridge.py      # ROS2 연결 담당 (rclpy 노드)
    ├── runs_reader.py     # runs.csv 파싱
    └── index.html         # 프론트엔드 (단일 파일)
```

---

## 8. 서버 구현 가이드

### 8-1. 의존성

```bash
pip install fastapi "uvicorn[standard]"
# rclpy는 ROS2 설치 시 포함됨
```

### 8-2. 스레드 구조 (필수)

FastAPI(asyncio)와 ROS2(rclpy)는 실행 모델이 달라 **별도 스레드로 분리**해야 한다.

```python
import threading
import rclpy
import uvicorn
from fastapi import FastAPI

app = FastAPI()
bridge = None  # ROS2 브릿지 노드

@app.on_event("startup")
async def startup():
    global bridge
    rclpy.init()
    bridge = RosBridgeNode()
    # ROS2는 별도 스레드에서 실행
    t = threading.Thread(target=rclpy.spin, args=(bridge,), daemon=True)
    t.start()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
```

### 8-3. ROS2 브릿지 노드가 할 일

`ros_bridge.py`는 ROS2와 직접 통신하는 부분이다. **이 파일의 내부 구현은 ROS2를 아는 사람이 담당**한다.

웹 개발자는 아래 인터페이스(메서드와 속성)만 사용하면 된다:

```python
class RosBridgeNode:

    # 현재 게임 상태 (dict). 10Hz로 갱신됨.
    # 예: {"status": "navigating", "score": 0, "elapsed_time": 34.2, ...}
    latest_state: dict

    # 게임 시작 → {"ok": True/False, "message": "..."}
    def call_start(self) -> dict: ...

    # 게임 리셋 → {"ok": True/False, "message": "..."}
    def call_reset(self) -> dict: ...

    # 타이머 수동 시작 → {"ok": True/False}
    def call_start_timer(self) -> dict: ...

    # ROS2 연결 여부
    def is_connected(self) -> bool: ...
```

### 8-4. WebSocket 구현 예시

```python
from fastapi import WebSocket
import asyncio

connected_clients = set()

@app.websocket("/ws/state")
async def ws_state(websocket: WebSocket):
    await websocket.accept()
    connected_clients.add(websocket)
    try:
        # 연결 즉시 현재 상태 1회 전송
        await websocket.send_json(bridge.latest_state)
        # 클라이언트가 연결을 끊을 때까지 대기
        while True:
            await websocket.receive_text()  # 핑 수신용 (내용 무시)
    except Exception:
        connected_clients.discard(websocket)

# 별도 백그라운드 태스크: 상태 변경 시 모든 클라이언트에 push
async def broadcast_state():
    prev = None
    while True:
        state = bridge.latest_state
        if state != prev:
            for ws in list(connected_clients):
                try:
                    await ws.send_json(state)
                except Exception:
                    connected_clients.discard(ws)
            prev = state
        await asyncio.sleep(0.1)  # 10Hz
```

---

## 9. runs.csv 컬럼 전체 목록

서버가 `GET /api/runs`로 반환할 때 사용하는 CSV 스키마다.

| 컬럼명 | 타입 | 설명 |
|---|---|---|
| `run_id` | string | 회차 고유 ID (예: `20260606_162545_42`) |
| `timestamp` | ISO8601 string | 시작 시각 |
| `map_name` | string | 맵 이름 |
| `seed` | int | 스폰 시드 (같은 seed = 같은 배치) |
| `result` | string | `success` / `failed` / `aborted` |
| `total_elapsed_s` | float | 전체 경과 시간 (초) |
| `time_to_star_s` | float | 시작 → 첫 별 획득까지 (초) |
| `elapsed_from_star_s` | float | 첫 별 획득 → 종료 (핵심 알고리즘 성능 지표) |
| `monsters_total` | int | 목표 몬스터 수 |
| `monsters_captured` | int | 포획한 몬스터 수 |
| `exit_reached` | bool | 출구 도달 여부 |
| `path_length_m` | float | 이동 거리 합계 (미터) |
| `nav_goal_attempts` | int | 목표 지점 전송 횟수 |
| `nav_goal_failures` | int | 목표 지점 도달 실패 횟수 |
| `stuck_events` | int | 로봇이 막힌 횟수 |
| `recovery_count` | int | 자동 복구 시도 횟수 |
| `planner_plugin` | string | 경로 계획 알고리즘 이름 |
| `controller_plugin` | string | 주행 제어 알고리즘 이름 |
| `nav_params_hash` | string | 알고리즘 설정 파일 해시 (8자리) |
| `failed_reason` | string | 실패 원인 (`nav_stuck` / `nav_goal_exhausted` / `aborted` / 빈 문자열) |
| `notes` | string | 자유 메모 |

> **빈 셀 처리:** CSV에서 값이 없는 셀은 JSON에서 `null`로 반환한다.

---

## 10. 실행 방법

웹 서버는 로봇 제어 프로그램이 실행 중일 때 함께 기동한다.

```bash
# 방법 1: 직접 실행
cd /home/erdos/Downloads/workspace/turtlebot3_ws
source install/setup.bash
python3 src/mansions_of_ros/web/server.py

# 방법 2: launch 파일과 함께 (구현 후)
ros2 launch mansions_of_ros game.launch.py open_web:=true web_port:=8080
```

브라우저에서 `http://localhost:8080` 접속.

ROS2 노드 없이 서버만 단독 실행하면 모든 API가 `"ros2": "disconnected"` 상태로 응답한다 (개발/테스트 용이).

---

## 11. 구현 우선순위

아래 순서대로 구현하면 의존성 없이 진행할 수 있다.

| 단계 | 내용 | 검증 방법 |
|---|---|---|
| **1단계** | `server.py` 기본 틀 + `GET /api/health` | `curl http://localhost:8080/api/health` |
| **2단계** | `ros_bridge.py` 연결 + `GET /api/game/state` | `curl http://localhost:8080/api/game/state` |
| **3단계** | `POST /api/game/start`, `POST /api/game/reset` | 실제 로봇 시작/리셋 확인 |
| **4단계** | `ws://localhost:8080/ws/state` WebSocket | 브라우저 DevTools → Network → WS 탭 |
| **5단계** | `GET /api/runs` | `curl http://localhost:8080/api/runs` |
| **6단계** | `index.html` 프론트엔드 | 브라우저에서 전체 UI 확인 |

---

## 12. 개발 시 참고사항

- **ROS2 없이 개발하는 경우:** `ros_bridge.py`에서 `is_connected()`가 `False`를 반환하고 `latest_state`에 더미 데이터를 넣는 Mock 클래스를 만들어 프론트엔드를 먼저 개발할 수 있다.
- **CORS:** 프론트엔드를 별도 서버에서 개발할 경우 FastAPI에 `CORSMiddleware`를 추가해야 한다.
- **포트:** 기본 8080. 변경 시 서버 실행 시 `--port` 인자로 지정한다.
- **runs.csv 경로:** `benchmark_results/runs.csv` (워크스페이스 루트 기준). 서버 시작 시 경로를 파라미터로 받을 수 있게 하면 이식성이 좋다.
