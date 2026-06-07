# T11 / T12 / T13 — 측정 신뢰성 (Phase 2)

구현 파일: `src/mansions_of_ros/mansions_of_ros/benchmark_recorder.py`

---

## T11. 타이밍 시작 시점 분리

### 변경 사항
- `_star_collected: bool` 플래그 추가. `STAR_COLLECTED` 이벤트 수신 시 `True`로 전환.
- `_on_timer()`: `_star_collected=False` 이면 path/stuck 적산 건너뜀.
- `_on_event()`: `NAV_RECOVERY`도 `_star_collected` 게이팅.
- `STAR_COLLECTED` 수신 시 `_prev_pos=None`, `_pos_history=[]` 초기화(별 획득 전 이동거리 배제).
- `elapsed_from_star_s = total_elapsed_s - time_to_star_s` 계산 후 CSV에 기록.
- `/benchmark/start_timer` 서비스(`std_srvs/Trigger`) 신설.

### 수용 기준 통과 관측

```
time_to_star=15.7 + elapsed_from_star=74.3 = 90.0 (== total_elapsed) ✓
```

---

## T12. 설정 스냅샷 기록

### 변경 사항
- `_extract_nav_snapshot(nav_yaml_path)` 함수 추가.
  - `planner_server.ros__parameters.planner_plugins[0]` → `.plugin` 추출
  - `controller_server.ros__parameters.controller_plugins[0]` → `.plugin` 추출
  - 파일 바이트에 MD5 해시 → 앞 8자리
- `nav_params_yaml` ROS 파라미터로 경로 수신.
- CSV 헤더에 `planner_plugin`, `controller_plugin`, `nav_params_hash` 추가.

### 수용 기준 통과 관측

```bash
# burger.yaml 파싱 결과
planner_plugin   = 'nav2_navfn_planner/NavfnPlanner'
controller_plugin = 'dwb_core::DWBLocalPlanner'
nav_params_hash  = '2b561261'

# 파일 내용 변경 시
변경 hash = '10387bcf'  # 달라짐 ✓
```

---

## T13. 실패 원인 분류

### 변경 사항
- `_classify_failure(result)` 추가.
- `_flush()` 내에서 호출, `failed_reason` 컬럼으로 기록.

### 판정 로직

| 결과 | 조건 | `failed_reason` |
|---|---|---|
| success | — | `''` |
| aborted | — | `'aborted'` |
| failed | `stuck_events>0 and recovery_count>=3` | `'nav_stuck'` |
| failed | `nav_goal_failures>=3` | `'nav_goal_exhausted'` |
| failed | 해당 없음 | `''` |

### 수용 기준 통과 관측

```
스모크 테스트 reset → CSV: failed_reason='aborted' ✓
```

---

## 스모크 테스트 결과

```
 결과: PASS=15, FAIL=0
 모든 테스트 통과
```

새 runs.csv 헤더:
```
run_id,timestamp,map_name,seed,result,total_elapsed_s,time_to_star_s,elapsed_from_star_s,
monsters_total,monsters_captured,exit_reached,path_length_m,
nav_goal_attempts,nav_goal_failures,stuck_events,recovery_count,
planner_plugin,controller_plugin,nav_params_hash,failed_reason,notes
```
