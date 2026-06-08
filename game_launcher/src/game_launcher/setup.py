import os
from glob import glob

from setuptools import setup


package_name = 'game_launcher'


setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml', 'README.md']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'web'), glob('web/*')),
    ],
    install_requires=['setuptools', 'fastapi', 'uvicorn'],
    zip_safe=True,
    maintainer='kyu-choi',
    maintainer_email='kyu-choi@users.noreply.github.com',
    description='Unified web launcher for manual and autonomous TurtleBot game modes.',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'web_server = game_launcher.server:main',
        ],
    },
)
