"""
게임 노드 통합 launch 파일.

monster_manager, game_manager, collision_monitor, viz_node 4개를 한 번에 실행한다.

사용법:
  ros2 launch mansions_of_ros game.launch.py
  ros2 launch mansions_of_ros game.launch.py open_rviz:=false
  ros2 launch mansions_of_ros game.launch.py map_yaml:=/path/to/map.yaml
  ros2 launch mansions_of_ros game.launch.py spawn_x:=2.065 spawn_y:=0.515
  ros2 launch mansions_of_ros game.launch.py exit_x:=3.3 exit_y:=3.0

spawn_x/y 미지정 시 monster_manager가 BFS로 맵 중앙 근처 자유공간을 자동 탐색한다.
"""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory('mansions_of_ros')
    sim_time = {'use_sim_time': True}

    default_map_yaml = os.path.join(pkg, 'map', 'maze_map.yaml')

    open_rviz = LaunchConfiguration('open_rviz', default='true')
    seed_cfg = LaunchConfiguration('seed', default='0')
    map_yaml_cfg = LaunchConfiguration('map_yaml')
    # 9999.0 = sentinel: monster_manager가 BFS로 자동 계산
    spawn_x_cfg = LaunchConfiguration('spawn_x', default='9999.0')
    spawn_y_cfg = LaunchConfiguration('spawn_y', default='9999.0')
    exit_x_cfg = LaunchConfiguration('exit_x', default='3.3')
    exit_y_cfg = LaunchConfiguration('exit_y', default='3.0')

    monster_manager = Node(
        package='mansions_of_ros',
        executable='monster_manager',
        name='monster_manager',
        parameters=[sim_time, {
            'seed': seed_cfg,
            'map_yaml': map_yaml_cfg,
            'robot_spawn_x': spawn_x_cfg,
            'robot_spawn_y': spawn_y_cfg,
        }],
        output='screen',
    )

    game_manager = Node(
        package='mansions_of_ros',
        executable='game_manager',
        name='game_manager',
        parameters=[sim_time, {
            'exit_x': exit_x_cfg,
            'exit_y': exit_y_cfg,
            'robot_spawn_x': spawn_x_cfg,
            'robot_spawn_y': spawn_y_cfg,
        }],
        output='screen',
    )

    collision_monitor = Node(
        package='mansions_of_ros',
        executable='collision_monitor',
        name='collision_monitor',
        parameters=[sim_time, {
            'exit_x': exit_x_cfg,
            'exit_y': exit_y_cfg,
        }],
        output='screen',
    )

    viz_node = Node(
        package='mansions_of_ros',
        executable='viz_node',
        name='viz_node',
        parameters=[sim_time, {
            'exit_x': exit_x_cfg,
            'exit_y': exit_y_cfg,
        }],
        output='screen',
    )

    rviz_config = os.path.join(pkg, 'rviz', 'mansions_game.rviz')
    rviz2 = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        arguments=['-d', rviz_config],
        parameters=[sim_time],
        condition=IfCondition(open_rviz),
        output='screen',
    )

    benchmark_recorder = Node(
        package='mansions_of_ros',
        executable='benchmark_recorder',
        name='benchmark_recorder',
        parameters=[sim_time, {'seed': seed_cfg}],
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'open_rviz',
            default_value='true',
            description='RViz2 자동 실행 여부'
        ),
        DeclareLaunchArgument(
            'seed',
            default_value='0',
            description='스폰 시드 (0=비고정, 양수=고정 배치 재현)'
        ),
        DeclareLaunchArgument(
            'map_yaml',
            default_value=default_map_yaml,
            description='맵 YAML 절대경로. 기본값: <pkg_share>/map/maze_map.yaml'
        ),
        DeclareLaunchArgument(
            'spawn_x',
            default_value='9999.0',
            description='로봇 스폰 X 좌표 (m). 미지정(9999.0) 시 BFS 자동 계산'
        ),
        DeclareLaunchArgument(
            'spawn_y',
            default_value='9999.0',
            description='로봇 스폰 Y 좌표 (m). 미지정(9999.0) 시 BFS 자동 계산'
        ),
        DeclareLaunchArgument(
            'exit_x',
            default_value='3.3',
            description='출구 X 좌표 (m)'
        ),
        DeclareLaunchArgument(
            'exit_y',
            default_value='3.0',
            description='출구 Y 좌표 (m)'
        ),
        monster_manager,
        game_manager,
        collision_monitor,
        viz_node,
        benchmark_recorder,
        rviz2,
    ])
