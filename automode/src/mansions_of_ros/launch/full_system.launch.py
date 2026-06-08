#!/usr/bin/env python3
"""
mansions_of_ros 전체 시스템 통합 구동 launch 파일.

한 번의 실행으로 다음을 모두 가동합니다:
1. Gazebo 시뮬레이터 구동 (커스텀 미로 월드 로드)
2. Robot State Publisher 및 로봇 스폰 (BFS 자동 계산 또는 spawn_x/y 인자)
3. Laser Filter 구동 (본체 제거 및 speckle 노이즈 제거)
4. Nav2 Stack 구동 (AMCL 자동 초기위치 설정 및 커스텀 burger.yaml 로드)
5. Mansions of ROS 게임 노드 기동 (monster_manager, game_manager, viz_node, collision_monitor 등)
6. RViz2 시각화 도구 실행

사용법:
  ros2 launch mansions_of_ros full_system.launch.py
  ros2 launch mansions_of_ros full_system.launch.py open_rviz:=false seed:=42
  ros2 launch mansions_of_ros full_system.launch.py spawn_x:=2.065 spawn_y:=0.515
  ros2 launch mansions_of_ros full_system.launch.py nav2_params_file:=/absolute/path/to/nav2_params.yaml
"""

import math
import os
from collections import deque

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

# 환경변수 기본값 설정 (에러 방지)
os.environ['TURTLEBOT3_MODEL'] = os.environ.get('TURTLEBOT3_MODEL', 'burger')


def _compute_bfs_spawn(map_yaml_path: str, clearance_m: float = 0.35):
    """맵 YAML·PGM을 파싱해 기하 중앙 → BFS로 최근접 자유공간 좌표를 반환한다."""
    with open(map_yaml_path) as f:
        cfg = yaml.safe_load(f)
    resolution = float(cfg['resolution'])
    origin_x = float(cfg['origin'][0])
    origin_y = float(cfg['origin'][1])
    pgm_path = os.path.join(os.path.dirname(map_yaml_path), cfg['image'])

    with open(pgm_path, 'rb') as f:
        magic = f.readline().decode().strip()
        raw = f.readline()
        while raw.lstrip().startswith(b'#'):
            raw = f.readline()
        w, h = map(int, raw.split())
        int(f.readline())
        data = bytearray(f.read())

    if magic == 'P5':
        pixels = [[data[row * w + col] for col in range(w)] for row in range(h)]
    else:
        values = list(map(int, data.split()))
        pixels = [values[row * w:(row + 1) * w] for row in range(h)]

    FREE_THRESH = 210
    cell_r = int(math.ceil(clearance_m / resolution))

    def is_clear(mx, my):
        for dy in range(-cell_r, cell_r + 1):
            for dx in range(-cell_r, cell_r + 1):
                if math.hypot(dx, dy) * resolution <= clearance_m:
                    nx, ny = mx + dx, my + dy
                    if not (0 <= nx < w and 0 <= ny < h):
                        return False
                    if pixels[ny][nx] <= FREE_THRESH:
                        return False
        return True

    def to_world(mx, my):
        wx = origin_x + (mx + 0.5) * resolution
        wy = origin_y + (h - 1 - my + 0.5) * resolution
        return wx, wy

    cx, cy = w // 2, h // 2
    visited: set = set()
    queue: deque = deque([(cx, cy)])
    visited.add((cx, cy))
    while queue:
        mx, my = queue.popleft()
        if is_clear(mx, my):
            return to_world(mx, my)
        for ddx, ddy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nb = (mx + ddx, my + ddy)
            if nb not in visited and 0 <= nb[0] < w and 0 <= nb[1] < h:
                visited.add(nb)
                queue.append(nb)
    return to_world(cx, cy)

def generate_launch_description():
    # 패키지 공유 디렉토리 탐색
    pkg_mansions = get_package_share_directory('mansions_of_ros')
    pkg_gazebo_ros = get_package_share_directory('gazebo_ros')
    pkg_tb3_gazebo = get_package_share_directory('turtlebot3_gazebo')
    pkg_nav2_bringup = get_package_share_directory('nav2_bringup')

    # 인자 설정
    use_sim_time = LaunchConfiguration('use_sim_time', default='true')
    open_rviz = LaunchConfiguration('open_rviz', default='true')
    seed = LaunchConfiguration('seed', default='42')
    spawn_x_arg = LaunchConfiguration('spawn_x', default='9999.0')
    spawn_y_arg = LaunchConfiguration('spawn_y', default='9999.0')

    # 리소스 경로 정의
    map_yaml = os.path.join(pkg_mansions, 'map', 'maze_map.yaml')
    world_file = os.path.join(pkg_mansions, 'worlds', 'turtlebot3_maze.world')
    default_nav2_params = os.path.join(pkg_mansions, 'config', 'burger.yaml')
    nav2_params_file = LaunchConfiguration('nav2_params_file', default=default_nav2_params)

    # T15: launch-time BFS로 스폰 좌표 계산 (spawn_x/y 미지정 시 자동 계산)
    # LaunchConfiguration은 실행 시까지 resolve되지 않으므로 Python에서 직접 계산
    _bfs_x, _bfs_y = _compute_bfs_spawn(map_yaml)
    spawn_x_str = str(round(_bfs_x, 3))
    spawn_y_str = str(round(_bfs_y, 3))
    print(f'[full_system] BFS 스폰 좌표: ({spawn_x_str}, {spawn_y_str})')

    # 1. Gazebo Server 실행
    gzserver = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_gazebo_ros, 'launch', 'gzserver.launch.py')
        ),
        launch_arguments={'world': world_file}.items()
    )

    # 2. Gazebo Client 실행
    gzclient = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_gazebo_ros, 'launch', 'gzclient.launch.py')
        )
    )

    # 3. Robot State Publisher 실행 (로봇의 tf 프레임 관계 전송)
    robot_state_publisher = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_tb3_gazebo, 'launch', 'robot_state_publisher.launch.py')
        ),
        launch_arguments={'use_sim_time': use_sim_time}.items()
    )

    # 4. 로봇 스폰 (BFS 계산 좌표)
    spawn_turtlebot = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_tb3_gazebo, 'launch', 'spawn_turtlebot3.launch.py')
        ),
        launch_arguments={
            'x_pose': spawn_x_str,
            'y_pose': spawn_y_str,
        }.items()
    )

    # 5. Laser Filters 실행 (LiDAR 데이터 필터링)
    laser_filter = Node(
        package='laser_filters',
        executable='scan_to_scan_filter_chain',
        name='laser_filter',
        parameters=[nav2_params_file, {'use_sim_time': use_sim_time}],
        output='screen'
    )

    # 6. Nav2 Navigation Stack 가동
    nav2_bringup = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav2_bringup, 'launch', 'bringup_launch.py')
        ),
        launch_arguments={
            'map': map_yaml,
            'use_sim_time': use_sim_time,
            'params_file': nav2_params_file
        }.items()
    )

    # 7. Mansions of ROS 게임 노드 (BFS 좌표 전달)
    game_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_mansions, 'launch', 'game.launch.py')
        ),
        launch_arguments={
            'open_rviz': open_rviz,
            'seed': seed,
            'map_yaml': map_yaml,
            'spawn_x': spawn_x_str,
            'spawn_y': spawn_y_str,
        }.items()
    )

    # T17: AMCL 초기위치 자동 발행 (Nav2 안정화 후 30초 지연)
    initialpose_publisher = Node(
        package='mansions_of_ros',
        executable='initialpose_publisher',
        name='initialpose_publisher',
        parameters=[{
            'use_sim_time': use_sim_time,
            'spawn_x': float(spawn_x_str),
            'spawn_y': float(spawn_y_str),
        }],
        output='screen',
    )
    delayed_initialpose = TimerAction(
        period=30.0,
        actions=[initialpose_publisher],
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='true',
            description='Use simulation (Gazebo) clock if true'
        ),
        DeclareLaunchArgument(
            'open_rviz',
            default_value='true',
            description='Whether to start RViz'
        ),
        DeclareLaunchArgument(
            'seed',
            default_value='42',
            description='Seed for monster and star spawn'
        ),
        DeclareLaunchArgument(
            'spawn_x',
            default_value='9999.0',
            description='로봇 스폰 X 좌표 (m). 미지정 시 BFS 자동 계산'
        ),
        DeclareLaunchArgument(
            'spawn_y',
            default_value='9999.0',
            description='로봇 스폰 Y 좌표 (m). 미지정 시 BFS 자동 계산'
        ),
        DeclareLaunchArgument(
            'nav2_params_file',
            default_value=default_nav2_params,
            description='Nav2 parameter YAML. Defaults to mansions_of_ros/config/burger.yaml'
        ),
        gzserver,
        gzclient,
        robot_state_publisher,
        spawn_turtlebot,
        laser_filter,
        nav2_bringup,
        game_launch,
        delayed_initialpose,
    ])
