# T16 구현 로그 — Nav2 설정 교체 인터페이스 정비

## 수용 기준 달성 방법

### 1. `params_file` 인자 노출 확인

`shared_resources/turtlebot3_navigation2/navigation2.launch.py` 이미 `params_file`을 `DeclareLaunchArgument`로 노출하고 있음을 확인:

```bash
grep -n "params_file\|DeclareLaunchArgument" \
  src/mansions_of_ros/shared_resources/turtlebot3_navigation2/navigation2.launch.py
```

출력:
```
44:    param_dir = LaunchConfiguration('params_file', default=...)
72:    DeclareLaunchArgument(
73:        'params_file',
74:        default_value=param_dir,
75:        description='Full path to param file to load'),
101:            'params_file': param_dir}.items(),
```

Nav2 bringup과 laser_filter 노드 모두 `param_dir` (LaunchConfiguration 객체)를 참조하므로,
`params_file` 인자 오버라이드가 두 노드 모두에 적용된다.

### 2. 플러그인 교체 가이드 추가

`docs/nav-interface.md`에 §5 "Nav2 플러그인 교체" 섹션 신설:
- `params_file` 인자 사용법 (예시 명령)
- Planner 교체: NavfnPlanner(기본) / SmacPlanner2D / ThetaStarPlanner + yaml 예시
- Controller 교체: DWBLocalPlanner(기본) / MPPIController / RegulatedPurePursuitController + yaml 예시
- BT XML 교체: `default_bt_xml_filename` 변경 방법
- benchmark_recorder(T12) `nav_params_hash`와의 연동 설명

### 수용 기준 통과 확인

- **`params_file` 인자로 다른 yaml 교체 가능:** `navigation2.launch.py`의 `DeclareLaunchArgument('params_file', ...)` 확인 완료.
- **`docs/nav-interface.md`에 플러그인 교체 예시 명령 포함:** §5.1~5.4에 yaml 스니펫 및 bash 명령 추가 완료.
