# PLAN — mansions_of_ros 자율주행 벤치마크 구현 계획

> 근거: `docs/gap-check.md` (P0/P1/P2). 인터페이스는 `docs/interface-contract.md` 가 SSOT.
> 확정 설계 결정(단일 클럭·고정 시드)은 CLAUDE.md "확정 설계 결정" 절을 따른다.
> 각 작업은 **체크 가능한 수용 기준**을 가진다. 기준을 테스트로 먼저 떠올린 뒤 구현한다.

---

## 마일스톤 B1 — 벤치마크 골격 (P0)

이게 없으면 "자동 데모"일 뿐 벤치마크가 아니다. 최우선.

- [x] **T1. 회차 측정·기록** (P0-1 / TEST-11, TEST-12, SCORE-02)
  - `benchmark_recorder` 노드 신설. `/game/state`, `/game/event` 구독, TF/odom으로 이동거리 적산.
  - 종료 상태(mission_complete/failed) 도달 시 `docs/benchmark-metrics.md` 스키마대로 `benchmark_results/runs.csv` 에 1행 append.
  - **수용 기준:** 1회 주행 후 runs.csv에 정확히 1행이 추가되고, `seed/result/total_elapsed_s/monsters_captured/path_length_m` 가 채워진다.

- [x] **T2. 고정 시드 스폰** (P0-2 / NFR-04)
  - `_do_spawn()` 난수원을 `random.Random(seed)` 전용 인스턴스로 교체. 전역 `random`/`np.random` 사용 제거.
  - `seed` 를 launch 인자/파라미터로 노출. 리셋 재스폰도 같은 시드 사용.
  - **수용 기준:** 동일 `seed` 로 2회 주행 시 몬스터·별 좌표가 완전히 동일하다. 시드를 바꾸면 배치가 달라진다.

- [x] **T3. 단일 클럭 + 파워 무제한** (§5.2 / P1-3)
  - 테스트 모드에서 `power_mode_duration = 0`(종료까지 유지). FSM에서 "power_mode 타이머 만료 → navigating" 전이 제거.
  - 실패 판정은 `game_time_limit` 하나로 일원화.
  - **수용 기준:** 별 획득 후 게임 종료까지 power_mode가 유지된다. 미완주 시 오직 `game_time_limit` 초과로만 failed가 된다(파워 만료로 인한 진행 불가 분기 없음).

---

## 마일스톤 B2 — 자율주행 정확도·견고성 (P0/P1)

- [x] **T4. virtual_scan을 global_costmap에도 주입** (P0-3 / G2, MON-04)
  - `burger.yaml` global_costmap obstacle_layer에 `virtual_scan` observation_source 추가.
  - **수용 기준:** RViz에서 global path가 몬스터를 관통하지 않고 우회한다(전역 재계획이 시연된다).

- [x] **T5. Nav2 goal 결과/abort 처리 + executor 분리** (P1-1 / TEST-09)
  - `goToPose()` 결과(SUCCEEDED/FAILED/CANCELED) 확인. 실패 시 재시도 또는 다음 타깃 선택 분기.
  - BasicNavigator의 blocking 대기가 10Hz 타이머/서비스를 막지 않도록 콜백 그룹 또는 멀티스레드 executor 적용.
  - **수용 기준:** goal이 abort돼도 노드가 멈추지 않고 복구하며, 그동안 `/game/state` 가 10Hz로 계속 발행된다.

- [x] **T6. 끼임(stuck)·벽 충돌 감지·기록** (P1-2 / TEST-12)
  - 일정 시간 위치 변화 없음/recovery 발동을 stuck으로 판정해 카운트.
  - **수용 기준:** stuck 발생 시 이벤트가 남고, runs.csv의 `stuck_events`/`recovery_count` 에 반영된다.

---

## 마일스톤 B3 — 운영·이식성 (P1/P2)

- [x] **T7. AMCL 수렴 게이팅** (P1-4 / LAUNCH-01)
  - localization 수렴 전 `/game/start` 거부 또는 대기. (run-benchmark 스킬 절차와 연동)
  - **수용 기준:** 수렴 전 start 호출이 거부/보류되고, 수렴 후에만 게임이 시작된다.

- [x] **T8. 사용자 navigation 교체 인터페이스 결정** (P1-5 / Q-07)
  - 측정 대상이 우리 Nav2 설정인지 교체 가능한 사용자 스택인지 확정하고, 교체 지점(액션/토픽)을 문서화.
  - **수용 기준:** 결정과 인터페이스가 `docs/` 에 기록되고 CLAUDE.md 확정 결정에 반영된다.

- [x] **T9. 환경 하드코딩 제거** (P2-1 / NFR-01, G1)
  - `map_yaml` 절대경로, `robot_spawn_x/y`, `exit x/y`, initialpose 좌표를 launch 인자/맵 메타로 분리.
  - **수용 기준:** 맵 경로 인자만 바꿔 다른 맵에서 회차가 정상 실행된다.

- [x] **T10. TF 실패 처리 + `total_monsters` 단일화** (P2-2, P2-3 / Q-03)
  - TF lookup 실패 시 동작(스킵+경고, 안전한 기본값) 정의.
  - 클리어 조건 몬스터 수를 단일 출처로 통일.
  - **수용 기준:** TF 일시 끊김에도 노드가 죽지 않고, 몬스터 수 정의가 한 곳에만 존재한다.

---

## 진행 규칙

B1·B2·B3 구현 완료(2026-06). 이후 모든 작업은 **안정성 우선** 원칙을 따른다.

- 모든 수정 전·후 `bash .claude/skills/run-mansions-of-ros/smoke.sh` PASS 필수.
- 인터페이스·파라미터 기본값 변경은 `docs/interface-contract.md` 먼저 갱신.
- runs.csv 스키마 변경은 컬럼 추가만 허용. 삭제·이름 변경 금지.
- 성능 개선은 기존 동작이 smoke.sh로 검증된 후에만 시도한다.
