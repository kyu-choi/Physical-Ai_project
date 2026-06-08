import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, TimerAction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    project_root = os.environ.get(
        'GAME_PROJECT_ROOT',
        '/home/kyu-choi/workspace/4242project',
    )

    web_port = LaunchConfiguration('web_port')
    manual_workspace = LaunchConfiguration('manual_workspace')
    auto_workspace = LaunchConfiguration('auto_workspace')
    manual_map = LaunchConfiguration('manual_map')
    auto_seed = LaunchConfiguration('auto_seed')
    auto_nav2_params = LaunchConfiguration('auto_nav2_params')
    open_browser = LaunchConfiguration('open_browser')

    server = Node(
        package='game_launcher',
        executable='web_server',
        name='game_launcher_web_server',
        output='screen',
        parameters=[{
            'web_port': ParameterValue(web_port, value_type=int),
            'manual_workspace': manual_workspace,
            'auto_workspace': auto_workspace,
            'manual_map': manual_map,
            'auto_seed': ParameterValue(auto_seed, value_type=int),
            'auto_nav2_params': auto_nav2_params,
        }],
    )

    browser = TimerAction(
        period=1.5,
        actions=[
            ExecuteProcess(
                cmd=['xdg-open', ['http://localhost:', web_port]],
                condition=IfCondition(open_browser),
                output='screen',
            )
        ],
    )

    return LaunchDescription([
        DeclareLaunchArgument('web_port', default_value='8080'),
        DeclareLaunchArgument(
            'manual_workspace',
            default_value=os.path.join(project_root, 'escape_code_2'),
        ),
        DeclareLaunchArgument(
            'auto_workspace',
            default_value=os.path.join(project_root, 'automode'),
        ),
        DeclareLaunchArgument(
            'manual_map',
            default_value='',
            description='Absolute map YAML path required by manual mode.',
        ),
        DeclareLaunchArgument('auto_seed', default_value='42'),
        DeclareLaunchArgument(
            'auto_nav2_params',
            default_value='',
            description='Optional Nav2 params YAML for auto mode. Empty uses mansions_of_ros/config/burger.yaml.',
        ),
        DeclareLaunchArgument('open_browser', default_value='true'),
        server,
        browser,
    ])
