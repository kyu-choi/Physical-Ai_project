# mansions_of_ros — 자율주행 벤치마크

## 정체성
TurtleBot3가 Nav2로 자율주행하며 미로를 탈출하는 벤치마크.
수동 모드는 폐기됨. 테스트(자율주행) 모드가 제품 전부다.

## 빌드 / 실행
- 빌드: game_msgs 먼저 → mansions_of_ros (`colcon build --symlink-install`)
- 게임 노드 실행 시 항상 `use_sim_time:=True`
- 전체 실행 순서는 @.claude/skills/run-mansions-of-ros/SKILL.md 참조

## 확정 설계 결정 (변경 시 먼저 논의)
- 단일 클럭: 파워모드는 게임 종료까지 유지(power_mode_duration=0). 시간 초과 실패 판정 없음(game_time_limit 제거). "파워 타이머 만료→navigating" 전이 금지.
- 스폰: random.Random(seed) 전용 인스턴스 사용. 전역 random/np.random 금지.
  동일 seed=동일 배치. seed는 회차 기록에 함께 남긴다.
- 프레임: map / base_footprint 로 고정.
- costmap 주입: virtual_scan을 local + global 양쪽 obstacle_layer에.
- navigation 교체: `/navigate_to_pose` 액션 서버(nav2_msgs/action/NavigateToPose)가
  교체 지점. game_manager는 BasicNavigator로 이 액션만 호출하므로, 사용자는
  Nav2 대신 자신의 액션 서버를 올려 navigation 스택을 교체할 수 있다.
  세부 계약: docs/nav-interface.md.

## 불변 규칙 (Guardrails)
- 토픽/서비스/파라미터 이름은 @docs/interface-contract.md 가 SSOT. 임의 변경 금지.
- 맵 경로·로봇 스폰·출구 좌표를 코드에 하드코딩하지 말 것(launch 인자/맵 메타로).
- Nav2 goal은 결과(SUCCEEDED/FAILED/CANCELED)를 반드시 확인하고 복구 분기를 둘 것.

## 코드 수정 원칙 (안정성 우선)

모든 코드 수정은 **실행 안정성·재현성 유지**를 최우선으로 한다. 성능 개선은 동작이 검증된 후에만 시도한다.

- **수정 전·후 smoke.sh 통과 필수.** 수정 후 FAIL 수가 늘었으면 즉시 되돌린다.
- **runs.csv 스키마는 additive-only.** 기존 컬럼 이름·순서 변경 금지. 추가만 허용.
- **재현성 불가침.** 난수(`random.Random(seed)`) 관련 코드 수정 시, 동일 seed에서 스폰 좌표가 동일한지 반드시 검증한다.
- **타이머·콜백 블로킹 금지.** 10Hz 발행 루프(`/game/state`, `/game/monsters` 등)가 막히면 전체 시스템이 정지한다. 블로킹 I/O나 장시간 연산은 반드시 별도 스레드/executor로 분리한다.
- **TF·Nav2 연동 코드:** 실패는 `try/except`로 흡수하고 경고 로그를 남긴다. 노드 크래시는 허용하지 않는다.
- **파라미터 기본값 변경은 인터페이스 변경과 동일하게 취급한다.** 코드 수정 전 docs/interface-contract.md를 먼저 갱신한다.

## 참조
- 작업 계획: @PLAN.md
- 배경/근거: @docs/gap-check.md
- 측정 스키마: @docs/benchmark-metrics.md

## 작업 마무리

**인터페이스·설계 변경 시 (필수):**
1. 수용 기준을 통과시킨 명령·관측을 docs/implementation/<slug>.md 에 기록
2. PLAN.md 해당 항목을 [x] 로 갱신
3. 코드+문서를 한 커밋으로: `feat: <요약>` → git push
- 인터페이스 변경은 docs/interface-contract.md, 설계 결정 변경은 "확정 설계 결정"에 같은 커밋에서 반영. (구현 로그가 아니라 여기가 SSOT)

**버그픽스·소규모 수정 시:**
1. 수정 전 `bash .claude/skills/run-mansions-of-ros/smoke.sh` → PASS 확인
2. 수정 후 동일 명령으로 회귀 검증 → FAIL 수 증가 없음 확인
3. `fix: <요약>` 또는 `refactor: <요약>` 커밋 → git push

docs/implementation/* 는 역사 기록 — 이 파일에 @import 하지 않는다.