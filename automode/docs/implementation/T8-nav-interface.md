# T8 구현 로그 — Navigation 교체 인터페이스 결정

> PLAN T8: 사용자 navigation 교체 인터페이스 결정 (P1-5 / Q-07)

---

## 수용 기준 달성 방법

**기준**: 결정과 인터페이스가 `docs/` 에 기록되고 CLAUDE.md 확정 결정에 반영된다.

### 결정 내용

측정 대상: **교체 가능한 사용자 navigation 스택**.
벤치마크는 특정 Nav2 설정이 아니라 "어떤 navigation 스택이든 측정할 수 있는 도구"로 설계한다.

### 교체 지점 확인

game_manager.py의 BasicNavigator 호출 경로를 분석해 교체 지점을 특정했다:

```
game_manager._send_nav_goal()
  └── BasicNavigator.goToPose(PoseStamped)      # nav2_simple_commander wrapper
        └── action client: /navigate_to_pose     ← 교체 지점
              └── [Nav2 또는 사용자 구현 서버]
```

`BasicNavigator`는 내부적으로 `nav2_msgs/action/NavigateToPose` 액션 클라이언트이며,
game_manager는 이 액션 인터페이스 너머를 알 필요가 없다.
→ **`/navigate_to_pose` 액션 서버가 유일한 교체 지점**임을 확정.

### 코드 변경 불필요

현재 game_manager 구현이 이미 BasicNavigator(= 액션 클라이언트 wrapper)만 사용하고,
Nav2 내부 서비스/토픽을 직접 참조하지 않는다.
교체 지점이 액션 인터페이스 경계에 정확히 있으므로 코드 변경 없이 결정을 확정한다.

---

## 변경된 파일

| 파일 | 변경 내용 |
|---|---|
| `docs/nav-interface.md` | 신규: 결정 근거, 교체 방법, 계측 계약 전문 |
| `docs/interface-contract.md` | §7 navigation 교체 인터페이스 추가 |
| `CLAUDE.md` | 확정 설계 결정에 navigation 교체 항목 추가 |
| `PLAN.md` | T8 [x] 완료 처리 |

---

## 관련 계측 (T5·T6 연동)

사용자 구현이 아래를 준수하면 기존 계측이 모두 유지된다:
- goal SUCCEEDED/FAILED/CANCELED 결과 반환 (NAV_GOAL_FAILED 이벤트 트리거)
- `feedback.number_of_recoveries` 발행 (선택, recovery_count 컬럼 계측용)
- `cancelTask()` 수락 (게임 reset 시 필요)
