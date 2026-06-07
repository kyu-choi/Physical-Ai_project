# 웹 대시보드 구현 계획 — mansions_of_ros

> 근거: `docs/improvement-brainstorm.md` §2 (2026-06-06)
> 대상 독자: 웹 대시보드를 처음 접하는 팀원
> 이 기능은 `docs/improvement-plan.md`의 C1~C3와 독립적으로 개발 가능하다.
> runs.csv 컬럼이 T12/T13에서 확장되므로, 결과 테이블은 T12/T13 완료 후 연동하는 것을 권장한다.

---

## 1. 목적과 배경

현재 mansions_of_ros를 조작하려면 터미널에서 ROS2 명령어를 직접 입력해야 한다.

```bash
# 현재: 터미널마다 환경 세팅 후 명령 입력
source install/setup.bash
ros2 service call /game/start std_srvs/srv/Trigger {}
ros2 service call /game/reset std_srvs/srv/Trigger {}
```

이 방식은 ROS2에 익숙하지 않은 연구원이나 외부 협력자가 사용하기 어렵다.
**웹 대시보드는 브라우저 하나로 게임 제어·실시간 상태 확인·결과 조회를 모두 처리한다.**

---

## 2. 기술 스택

| 역할 | 선택 | 이유 |
|---|---|---|
| 웹 서버 | **FastAPI** (Python) | rclpy와 같은 언어. 비동기 WebSocket 내장. |
| ASGI 런타임 | **uvicorn** | FastAPI 표준 런타임 |
| 프론트엔드 | **단일 HTML 파일** | 별도 빌드 도구 없음. 팀원이 파일 하나로 확인 가능. |
| ROS2 연동 | **rclpy** | 기존 노드와 동일한 인터페이스 |
| 추가 패키지 | `fastapi`, `uvicorn[standard]`, `websockets` | pip 설치 3개 |

> **rosbridge_suite를 선택하지 않은 이유:** rosbridge는 JS 라이브러리(roslibjs) 의존성이 추가되고,
> 인증·필터링 없이 모든 토픽/서비스가 외부에 노출된다. FastAPI 방식은 노출할 엔드포인트를
> 명시적으로 정의하므로 보안과 유지보수가 쉽다.

---

## 3. 아키텍처

### 전체 구조

```
┌─────────────────────────────────────────────────────┐
│  브라우저 (HTML + Vanilla JS)                        │
│                                                     │
│  버튼 클릭 → HTTP POST                               │
│  실시간 상태 ← WebSocket                             │
└──────────────┬──────────────────────────────────────┘
               │ HTTP (REST API)
               │ WebSocket
┌──────────────▼──────────────────────────────────────┐
│  FastAPI 서버  (src/mansions_of_ros/web/)            │
│                                                     │
│  Thread 1: uvicorn (HTTP/WebSocket 처리)             │
│  Thread 2: rclpy.spin(ros_bridge_node)              │
│                                                     │
│  공유 상태: ros_bridge_node.latest_state (Lock 보호) │
└──────────────┬──────────────────────────────────────┘
               │ rclpy service call
               │ topic subscribe
┌──────────────▼──────────────────────────────────────┐
│  ROS2 노드들                                         │
│  game_manager  /game/start  /game/reset             │
│  benchmark_recorder  /benchmark/start_timer         │
│  (GameState 토픽 10Hz 발행)                          │
└─────────────────────────────────────────────────────┘
```

### 스레드 모델 (핵심 주의사항)

rclpy와 FastAPI(asyncio)는 스레드 모델이 다르다. 두 루프를 동시에 돌리는 구조가 핵심이다.

```python
import threading

# Thread 1: ROS2 스핀 (별도 스레드에서 블로킹)
ros_thread = threading.Thread(target=rclpy.spin, args=(bridge_node,), daemon=True)
ros_thread.start()

# Thread 2: FastAPI 서버 (메인 스레드)
uvicorn.run(app, host="0.0.0.0", port=8080)
```

ROS2 콜백이 `latest_state`를 갱신하고, FastAPI가 WebSocket으로 내보낸다.
두 스레드가 `latest_state`를 동시에 읽고 쓰므로 `threading.Lock`으로 보호한다.

---

## 4. REST API 명세

모든 엔드포인트는 JSON을 반환한다.

### 게임 제어

| Method | Path | 설명 | 응답 예시 |
|---|---|---|---|
| `POST` | `/api/game/start` | `/game/start` 서비스 호출 | `{"ok": true, "message": "게임 시작"}` |
| `POST` | `/api/game/reset` | `/game/reset` 서비스 호출 | `{"ok": true, "message": "리셋 완료"}` |
| `POST` | `/api/benchmark/start_timer` | `/benchmark/start_timer` 호출 (T11) | `{"ok": true}` |

### 상태 조회

| Method | Path | 설명 | 응답 예시 |
|---|---|---|---|
| `GET` | `/api/game/state` | 현재 GameState 스냅샷 | `{"status": "navigating", "score": 0, "elapsed_time": 34.2, ...}` |
| `GET` | `/api/runs` | runs.csv 전체를 JSON 배열로 | `[{"run_id": "...", "result": "success", ...}, ...]` |
| `GET` | `/api/runs/{run_id}` | 특정 회차 상세 | `{"run_id": "...", "planner_plugin": "...", ...}` |

### Nav2 설정 (T16 완료 후 활성화)

| Method | Path | 설명 |
|---|---|---|
| `GET` | `/api/nav/config` | 현재 burger.yaml 주요 항목 반환 |
| `POST` | `/api/nav/config` | burger.yaml 수정 후 Nav2 재시작 트리거 |

---

## 5. WebSocket 명세

### 연결

```
ws://localhost:8080/ws/state
```

### 서버 → 브라우저 (push, 10Hz)

게임 상태가 변경될 때마다 JSON을 push한다.

```json
{
  "status": "navigating",
  "score": 0,
  "elapsed_time": 34.2,
  "time_limit": 90.0,
  "power_mode": false,
  "exit_active": false
}
```

### 연결 관리

- 클라이언트가 연결하면 즉시 현재 상태를 1회 전송한다.
- 서버가 상태를 수신하지 못하는 동안(ROS2 노드 미기동 등)에는 `{"status": "disconnected"}`를 전송한다.
- 클라이언트가 끊기면 서버 측 연결 목록에서 자동 제거한다.

---

## 6. UI 구성

단일 HTML 파일(`web/index.html`)로 구현한다. 외부 CDN 의존성을 최소화한다.

```
┌──────────────────────────────────────────────────────┐
│  mansions_of_ros  벤치마크 대시보드                    │
├──────────────────────────────────────────────────────┤
│  ● 연결됨 (ROS2)                                      │
│                                                      │
│  상태:  NAVIGATING        경과: 00:34 / 01:30        │
│  점수:  0                 파워모드: OFF               │
│                                                      │
│  [ START GAME ]  [ START TIMER ]  [ RESET ]          │
├──────────────────────────────────────────────────────┤
│  최근 실행 결과                          [ 새로고침 ] │
│                                                      │
│  run_id          seed  result   elapsed  path  algo  │
│  20260606_...    42    success   67.3s  12.4m  DWB   │
│  20260605_...    42    failed    90.0s   8.1m  MPPI  │
│                                                      │
└──────────────────────────────────────────────────────┘
```

### UI 상태별 버튼 활성화

| 게임 상태 | START GAME | START TIMER | RESET |
|---|---|---|---|
| `idle` | ✅ 활성 | ❌ 비활성 | ❌ 비활성 |
| `navigating` | ❌ 비활성 | ✅ 활성 | ✅ 활성 |
| `power_mode` | ❌ 비활성 | ❌ 비활성 | ✅ 활성 |
| `mission_complete` / `failed` | ❌ 비활성 | ❌ 비활성 | ✅ 활성 |

---

## 7. 파일 구조

```
src/mansions_of_ros/
└── web/
    ├── server.py          # FastAPI 앱 + uvicorn 진입점
    ├── ros_bridge.py      # rclpy 노드: 서비스 호출 + 토픽 구독
    ├── runs_reader.py     # runs.csv 파싱 유틸리티
    └── index.html         # 프론트엔드 단일 파일
```

패키지 설정 파일(`setup.py`, `package.xml`)에 `web/` 경로를 data_files로 등록한다.

---

## 8. 구현 단계 (T-ID)

### T-W1. FastAPI 서버 골격 + ROS 브릿지 노드

- `ros_bridge.py`: rclpy 노드 구현
  - `/game/state` 토픽 구독 → `latest_state` dict 갱신 (Lock 보호)
  - `/game/start`, `/game/reset`, `/benchmark/start_timer` 서비스 클라이언트 보유
  - `call_start()`, `call_reset()`, `call_start_timer()` 메서드 노출
- `server.py`: FastAPI 앱 초기화, uvicorn 실행, rclpy 스레드 시작
- **수용 기준:** `python3 web/server.py` 실행 후 `GET /api/game/state`가 현재 GameState JSON을 반환한다.

### T-W2. 게임 제어 REST API

- `POST /api/game/start`, `POST /api/game/reset`, `POST /api/benchmark/start_timer` 구현
- ROS2 서비스가 응답하지 않을 때(타임아웃) 적절한 HTTP 에러(503)를 반환
- **수용 기준:** `curl -X POST http://localhost:8080/api/game/start` 호출 시 게임이 시작되고 `{"ok": true}`가 반환된다.

### T-W3. WebSocket 실시간 상태 스트리밍

- `ws://localhost:8080/ws/state` 엔드포인트 구현
- 연결 즉시 현재 상태 1회 전송, 이후 10Hz로 상태 변경 push
- 다중 클라이언트 동시 연결 지원 (`Set`으로 연결 목록 관리)
- **수용 기준:** 브라우저 DevTools의 WebSocket 탭에서 10Hz로 JSON이 수신되는 것을 확인할 수 있다.

### T-W4. 결과 조회 API + 프론트엔드

- `GET /api/runs` — runs.csv를 JSON 배열로 파싱해 반환
- `index.html` 구현:
  - 상태 표시 패널 (WebSocket 연결)
  - 버튼 3개 (START GAME / START TIMER / RESET) + 상태별 활성화 로직
  - 결과 테이블 (runs.csv 내용)
- **수용 기준:** 브라우저에서 버튼 클릭만으로 게임 시작·리셋이 가능하고, 결과 테이블에 runs.csv 내용이 표시된다.

### T-W5. launch 통합

- `game.launch.py`에 웹 서버를 선택적으로 함께 실행하는 인자 추가
  ```bash
  ros2 launch mansions_of_ros game.launch.py open_web:=true
  ```
- 웹 서버 포트를 launch 인자(`web_port`, 기본 8080)로 노출
- **수용 기준:** `open_web:=true`로 실행 시 브라우저에서 `http://localhost:8080`으로 접속 가능하다.

---

## 9. 의존성 설치

```bash
pip install fastapi "uvicorn[standard]"
```

`package.xml`에 exec_depend 추가:
```xml
<exec_depend>python3-fastapi</exec_depend>
<exec_depend>python3-uvicorn</exec_depend>
```

---

## 10. 구현 순서 및 의존 관계

```
T-W1 (서버 골격 + ROS 브릿지)
  │
  ├─▶ T-W2 (REST API)
  │       │
  │       └─▶ T-W4 (프론트엔드)
  │
  └─▶ T-W3 (WebSocket)
          │
          └─▶ T-W4 (프론트엔드)

T-W4 완료 후 ─▶ T-W5 (launch 통합)
```

T-W1이 기반. T-W2와 T-W3는 병렬 개발 가능. T-W4는 둘 다 완료 후 진행.

---

## 11. 향후 확장 (미결정)

- **Nav2 설정 UI**: `burger.yaml` 플러그인 선택 드롭다운 + 저장 → Nav2 재시작 (T16 완료 후)
- **결과 차트**: `Chart.js` 추가해 elapsed_time 추이, 알고리즘별 비교 그래프
- **다크모드 / 반응형**: 필요 시 CSS 개선
