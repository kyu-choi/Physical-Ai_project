import os
from glob import glob

from setuptools import setup


package_name = 'turtlebot_manual_hunt'


def collect_data_files(source_dir, install_subdir):
    data = []
    for dirpath, _, filenames in os.walk(source_dir):
        files = [os.path.join(dirpath, name) for name in filenames]
        if not files:
            continue
        target_dir = os.path.join('share', package_name, install_subdir, os.path.relpath(dirpath, source_dir))
        if os.path.relpath(dirpath, source_dir) == '.':
            target_dir = os.path.join('share', package_name, install_subdir)
        data.append((target_dir, files))
    return data

asset_data_files = collect_data_files('assets', 'assets')


setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml', 'README.md']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        *asset_data_files,
        (os.path.join('share', package_name, 'rviz'), glob('rviz/*.rviz')),
        (os.path.join('share', package_name, 'docs'), glob('docs/*.md')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Jaeho Lee',
    maintainer_email='leejh63@users.noreply.github.com',
    description='Manual image-based virtual target hunt bringup for TurtleBot.',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'auto_initial_pose = turtlebot_manual_hunt.auto_initial_pose_node:main',
            'image_hud = turtlebot_manual_hunt.image_hud_node:main',
            'manual_hunt_keyboard = turtlebot_manual_hunt.manual_hunt_keyboard_node:main',
            'manual_hunt_state = turtlebot_manual_hunt.manual_hunt_state_node:main',
            'shutdown_game = turtlebot_manual_hunt.shutdown_game_node:main',
            'monster_image_overlay = turtlebot_manual_hunt.monster_image_overlay_node:main',
            'virtual_dynamic_obstacles = turtlebot_manual_hunt.virtual_dynamic_obstacles:main',
        ],
    },
)
