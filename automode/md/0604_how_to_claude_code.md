# Claude Code 효과적으로 쓰기

> **작성일**: 2026-06-04  
> **대상**: TurtleBot3 / Mansions of ROS 프로젝트 작업 시 Claude Code 활용법

---

## 1. PLAN.md를 살아있는 문서로 유지

세션이 바뀌어도 Claude는 PLAN.md를 읽습니다. Phase 4 시작 전에:

```
PLAN.md에 Phase 4 구현 계획 추가해줘
```

이렇게 요청하면, 다음 세션에서 "PLAN.md 보고 이어서 해줘"만 해도 컨텍스트가 복원됩니다.

---

## 2. 에러는 해석하지 말고 그대로 붙여넣기

```
# 이렇게 하지 마세요
"빌드가 안 됩니다"

# 이렇게 하세요
colcon build --packages-select mansions_of_ros 했더니

ERROR: unknown substitution 'find-pkg-share'
  File "/home/.../setup.py", line 12
```

Claude가 원문을 봐야 정확한 원인을 찾습니다.

---

## 3. 파일 범위를 명시하기

```
# 애매한 요청
"catch_monster 서비스 고쳐줘"

# 좋은 요청
"game_manager.py의 _handle_catch_monster() 에서
 중복 포획 시 success=False 반환이 안 되는 것 같아. 고쳐줘"
```

---

## 4. 한 번에 한 가지만

Claude는 여러 작업을 한꺼번에 요청받으면 덜 중요한 것을 빠뜨리거나 과도하게 구현합니다.

```
# 피해야 할 패턴
"collision_monitor 만들고 viz_node도 만들고 launch 파일도 연결해줘"

# 좋은 패턴
"Phase 4 중 collision_monitor.py만 먼저 만들어줘"
```

---

## 5. 슬래시 커맨드 적극 활용

이미 `/verify-phase2`, `/verify-phase3`이 있습니다. Phase 4 완료 후:

```
/verify-phase4 슬래시 커맨드도 만들어줘
```

라고 요청하면 검증 절차가 자동화됩니다.

---

## 6. 방향이 틀렸을 때 빠르게 멈추기

Claude가 작업을 시작했는데 방향이 맞지 않으면, **바로 말하세요.** 길게 진행된 후 되돌리는 것보다 훨씬 낫습니다:

```
"잠깐, 이 방향 아닙니다. collision_monitor는 별도 노드가 아니라
 game_manager 안에 콜백으로 넣을 거예요"
```

---

## 7. 이 프로젝트에서 특히 중요한 것

ROS2 노드는 "빌드 성공 = 동작 성공"이 아닙니다. 구현 후 반드시:

```bash
ros2 node info /노드명   # 인터페이스 확인
ros2 topic echo /토픽명  # 실제 메시지 확인
```

Claude에게 코드를 받은 후 직접 실행 확인까지 하는 루프를 유지하는 게 중요합니다.
