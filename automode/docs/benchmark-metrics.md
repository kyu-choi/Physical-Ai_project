# 벤치마크 측정·기록 스키마 — mansions_of_ros

> 근거: `docs/gap-check.md` P0-1 (TEST-11, TEST-12, SCORE-02, NFR-04).
> 목적: 자율주행 navigation의 **이동 효율 + 벽 탈출 능력**을 회차 단위로 재현 가능하게 기록한다.
> 구현: PLAN T1 `benchmark_recorder` 노드.

---

## 1. 설계 원칙

- **측정은 게임 로직과 분리한다.** 새 `benchmark_recorder` 노드가 기존 토픽(`/game/state`, `/game/event`)만 구독하고 TF/odom으로 이동거리를 적산한다. game_manager에 측정 책임을 더 얹지 않는다(결합 최소화).
- **한 회차 = 한 행.** 종료 상태(`mission_complete` 또는 `failed`) 도달 시 단 한 번 append.
- **비교 단위는 (seed, map).** 같은 seed·map 행끼리만 공정 비교한다. seed는 배치를 완전히 결정한다(PLAN T2).

---

## 2. 출력

- 누적 표: `benchmark_results/runs.csv` (append, 헤더 1회)
- (선택) 회차별 상세: `benchmark_results/run_{run_id}.json` — 이벤트 타임라인 등

### runs.csv 컬럼

```
run_id,timestamp,map_name,seed,result,total_elapsed_s,time_to_star_s,
monsters_total,monsters_captured,exit_reached,path_length_m,
nav_goal_attempts,nav_goal_failures,stuck_events,recovery_count,
notes
```

| 컬럼 | 타입 | 의미 | 측정 소스 |
|---|---|---|---|
| `run_id` | str | 회차 고유 ID(예: `{timestamp}_{seed}`) | recorder |
| `timestamp` | ISO8601 | 회차 시작 시각 | recorder |
| `map_name` | str | 맵 식별자 | 파라미터 |
| `seed` | int | 스폰 시드(배치 결정) | 파라미터 |
| `result` | enum | `success` / `failed` / `aborted` | `/game/state.status` 종료값 |
| `total_elapsed_s` | float | 시작~종료 경과 | `/game/state.elapsed_time` |
| `time_to_star_s` | float | 시작~첫 별 획득 | `STAR_COLLECTED` 시각 |
| `monsters_total` | int | 목표 몬스터 수 | 파라미터 |
| `monsters_captured` | int | 포획 수 | `MONSTER_CAPTURED` 카운트 |
| `exit_reached` | bool | 출구 도달 여부 | `EXIT_REACHED` |
| `path_length_m` | float | **이동 효율** 지표(총 이동거리) | TF/odom 위치 적산 |
| `nav_goal_attempts` | int | Nav2 goal 전송 횟수 | game_manager → 이벤트/로그 |
| `nav_goal_failures` | int | goal abort/실패 수 | Nav2 결과 |
| `stuck_events` | int | **벽 탈출 능력** 지표(끼임 횟수) | recorder 정지 감지 / recovery 발동 |
| `recovery_count` | int | recovery behavior 발동 수 | Nav2 상태 |
| `notes` | str | 자유 메모 | — |

> `path_length_m`(효율)과 `stuck_events`/`recovery_count`(탈출 능력)가 TEST-12가 요구한 두 측정 목표에 직접 대응한다.

---

## 3. 수집 방법 (recorder 동작)

```
on /game/state:
  - idle→navigating 전환 시 회차 시작: t0 기록, 카운터 초기화
  - 매 tick TF(map←base_footprint) 위치를 받아 path_length 적산
  - status가 mission_complete/failed로 바뀌면 flush() 후 1행 append

on /game/event:
  - STAR_COLLECTED  : 첫 1회 time_to_star 기록
  - MONSTER_CAPTURED: monsters_captured++
  - EXIT_REACHED    : exit_reached=True

stuck 감지:
  - 일정 창(window) 동안 이동거리<ε 이고 goal 활성 → stuck_events++
  - Nav2 recovery 진입 관측 시 recovery_count++
```

리셋(idle 복귀) 시 진행 중 회차는 `aborted`로 처리하거나 폐기(정책은 T1에서 확정).

---

## 4. 재현성 점검 (NFR-04)
- 동일 `seed`로 2회 실행 → 몬스터·별 좌표 동일해야 함(PLAN T2 수용 기준과 동일).
- 비교/집계 스크립트는 `(map_name, seed)` 그룹 안에서만 평균·분산을 낸다.
