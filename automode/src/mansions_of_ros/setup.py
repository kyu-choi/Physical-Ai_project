from setuptools import setup
import os
from glob import glob

package_name = 'mansions_of_ros'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'rviz'), glob('rviz/*.rviz')),
        (os.path.join('share', package_name, 'map'), glob('map/*')),
        (os.path.join('share', package_name, 'worlds'), glob('worlds/*')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='kyu-choi',
    maintainer_email='kyu-choi@users.noreply.github.com',
    description='Mansions of ROS - PacBot Escape',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'game_manager = mansions_of_ros.game_manager:main',
            'monster_manager = mansions_of_ros.monster_manager:main',
            'collision_monitor = mansions_of_ros.collision_monitor:main',
            'viz_node = mansions_of_ros.viz_node:main',
            'benchmark_recorder = mansions_of_ros.benchmark_recorder:main',
            'initialpose_publisher = mansions_of_ros.initialpose_publisher:main',
        ],
    },
)
